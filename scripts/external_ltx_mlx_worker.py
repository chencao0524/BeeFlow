#!/usr/bin/env python3
"""Host-side worker for BeeFlow external-ltx-mlx jobs.

The worker uses only the Python standard library. It polls a shared queue,
claims one job with an exclusive lock, and starts the configured host Python
environment for the actual MLX inference. The worker must run in a host user
session with Metal access. It is safe to start from the BeeFlow repository,
but it must not be started by a GPU-blind sandbox process.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
import time
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
JOB_SCHEMA = "beeflow.external-ltx-mlx/1"
JOB_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,90}\Z")


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     prefix="." + path.name + ".", delete=False) as stream:
        temp = Path(stream.name)
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def inside(root: Path, value: str, *, must_exist: bool = False) -> Path:
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise ValueError("路径必须是项目相对路径")
    path = (root / value).resolve()
    if root not in path.parents and path != root:
        raise ValueError("路径越过项目根目录")
    raw = root / value
    if raw.is_symlink():
        raise ValueError("worker 拒绝符号链接输入")
    if must_exist and not path.is_file():
        raise ValueError("文件不存在 " + value)
    return path


def sha256_match(path: Path, expected: Any) -> None:
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("输入缺少 SHA-256")
    if digest(path) != expected:
        raise ValueError("输入 SHA-256 不匹配 " + str(path))


def python_path(value: str | None) -> Path:
    candidate = value or os.environ.get("BEEFLOW_LTX_MLX_PYTHON")
    if candidate is None:
        candidate = str(ROOT.parent / "BeeModel/var/environments/media-gen-legacy/video/ltx-2-mlx/.venv/bin/python")
    # Preserve a venv launcher symlink. Resolving it can turn a venv Python
    # into the underlying uv interpreter and lose the venv site-packages where
    # MLX is installed.
    path = Path(candidate).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.is_file() or not os.access(path, os.X_OK):
        raise ValueError("找不到可执行的 LTX MLX Python: " + str(path))
    return path


def model_path(value: str | None) -> Path:
    candidate = value or os.environ.get("BEEFLOW_LTX_MODEL")
    if candidate is None:
        candidate = "/Volumes/Model/models/ltx-2.5-mlx-q8-fixed"
    path = Path(candidate).expanduser().resolve()
    for name in ("transformer-distilled.safetensors", "tokenizer.json"):
        if not (path / name).is_file():
            raise ValueError("模型缺少 " + name + ": " + str(path))
    return path


def configured_model_id(path: Path) -> str:
    return path.name


def device_probe(python: Path) -> dict[str, Any]:
    code = (
        "import json, mlx.core as mx; "
        "print(json.dumps({'metal_available': bool(mx.metal.is_available()), "
        "'device': str(mx.default_device()), 'info': mx.device_info()}, ensure_ascii=False))"
    )
    # Do not use ``-I`` here. The selected host venv may expose MLX through
    # its site-packages, and isolated mode hides that environment. ``-B`` is
    # sufficient to avoid writing bytecode into the external runtime.
    proc = sp.run([str(python), "-B", "-c", code], capture_output=True, text=True, timeout=45)
    if proc.returncode:
        raise RuntimeError("MLX 设备探测失败: " + (proc.stderr.strip() or "unknown error"))
    try:
        result = json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError) as exc:
        raise RuntimeError("MLX 设备探测返回无效结果") from exc
    if result.get("metal_available") is not True or not str(result.get("device", "")).startswith("Device(gpu"):
        raise RuntimeError("宿主机没有可用的 Metal GPU: " + json.dumps(result, ensure_ascii=False))
    return result


def parse_request(job: Path, root: Path, configured_model: Path) -> dict[str, Any]:
    request = json.loads((job / "request.json").read_text(encoding="utf-8"))
    if not isinstance(request, dict) or request.get("schema") != JOB_SCHEMA:
        raise ValueError("job schema 不支持")
    job_id = request.get("job_id")
    if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id) or job.name != job_id:
        raise ValueError("job_id 与目录名不匹配")
    if request.get("provider") != "external-ltx-mlx":
        raise ValueError("provider 不匹配")
    requested_model_id = request.get("model_id")
    if requested_model_id is not None:
        if requested_model_id != configured_model_id(configured_model):
            raise ValueError("request 的 model_id 与 worker 配置不匹配")
    elif request.get("model") != str(configured_model):
        # Accept schema-1 jobs written by the first worker revision. New jobs
        # use model_id so BeeFlow does not need to know the host model path.
        raise ValueError("request 不得覆盖 worker 配置的模型")
    inputs = request.get("inputs")
    if not isinstance(inputs, dict) or "prompt" not in inputs:
        raise ValueError("缺少 prompt 输入")
    for role, item in inputs.items():
        if role not in {"prompt", "first", "audio"} or not isinstance(item, dict):
            raise ValueError("当前 worker 只支持 prompt、first 和 audio")
        path = inside(root, item.get("path", ""), must_exist=True)
        sha256_match(path, item.get("sha256"))
        if role == "prompt" and path.suffix.lower() != ".txt":
            raise ValueError("prompt 必须是 txt 文件")
        if role == "first" and path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            raise ValueError("first 必须是 PNG、JPEG 或 WebP")
        if role == "audio" and path.suffix.lower() not in {".wav", ".m4a", ".mp3", ".flac"}:
            raise ValueError("audio 必须是 WAV、M4A、MP3 或 FLAC")
    output_dir = inside(root, request.get("output_dir", ""))
    output_dir.mkdir(parents=True, exist_ok=True)
    if output_dir.is_symlink():
        raise ValueError("拒绝符号链接输出目录")
    params = request.get("params")
    if not isinstance(params, dict):
        raise ValueError("缺少 params")
    for key in ("width", "height", "frames", "seed"):
        if type(params.get(key)) is not int or params[key] <= 0:
            raise ValueError("参数无效 " + key)
    if type(params.get("frame_rate")) not in (int, float) or params["frame_rate"] <= 0:
        raise ValueError("参数无效 frame_rate")
    if params["width"] % 32 or params["height"] % 32 or (params["frames"] - 1) % 8:
        raise ValueError("LTX MLX 要求宽高为 32 的倍数，帧数为 8k+1")
    return request


def claim(job: Path) -> Path | None:
    lock = job / "claim.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return None
    os.close(fd)
    return lock


def run_job(job: Path, root: Path, python: Path, model: Path, runner: Path,
            probe: dict[str, Any] | None = None) -> dict[str, Any]:
    lock = claim(job)
    if lock is None:
        return {"status": "busy", "job_id": job.name}
    started = now()
    output_dir: Path | None = None
    try:
        request = parse_request(job, root, model)
        output_dir = inside(root, request["output_dir"])
        atomic_json(job / "status.json", {"status": "running", "job_id": job.name, "started": started})
        inputs = request["inputs"]
        prompt = inside(root, inputs["prompt"]["path"], must_exist=True)
        output = output_dir / "result.mp4"
        if output.exists():
            raise ValueError("输出已存在，请使用新的 job_id")
        command = [str(python), "-B", str(runner), "generate", "--distilled",
                   "--model", str(model), "--prompt", prompt.read_text(encoding="utf-8").strip(),
                   "-W", str(request["params"]["width"]), "-H", str(request["params"]["height"]),
                   "-f", str(request["params"]["frames"]), "--frame-rate",
                   str(request["params"]["frame_rate"]), "--seed", str(request["params"]["seed"]),
                   "--no-audio", "-o", str(output)]
        if "first" in inputs:
            command[command.index("--prompt"):command.index("--prompt")] = ["--image", str(inside(root, inputs["first"]["path"], must_exist=True))]
        env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1")
        if "audio" in inputs:
            env.update(LTX_A2V_AUDIO=str(inside(root, inputs["audio"]["path"], must_exist=True)),
                       LTX_A2V_START="0")
        with (job / "worker.log").open("x", encoding="utf-8") as log:
            proc = sp.run(command, cwd=root, env=env, stdout=log, stderr=sp.STDOUT)
        if proc.returncode or not output.is_file() or not output.stat().st_size:
            raise RuntimeError("LTX MLX 推理失败，见 worker.log")
        receipt = {
            "schema": JOB_SCHEMA,
            "status": "done",
            "job_id": job.name,
            "provider": "external-ltx-mlx",
            "model_id": configured_model_id(model),
            "started": started,
            "finished": now(),
            "returncode": proc.returncode,
            "output": str(output.relative_to(root)),
            "output_sha256": digest(output),
            "model_id": configured_model_id(model),
            "audio_sha256": digest(inside(root, inputs["audio"]["path"], must_exist=True)) if "audio" in inputs else None,
            "model_transformer_bytes": (model / "transformer-distilled.safetensors").stat().st_size,
            "tokenizer_sha256": digest(model / "tokenizer.json"),
            "device": probe or {},
            "command_template": [
                "<host-python>", "-B", "<worker-runner>", "generate", "--distilled",
                "--model", "<host-model>", "--prompt", "<prompt-text>", "-W", "<width>",
                "-H", "<height>", "-f", "<frames>", "--frame-rate", "<frame-rate>",
                "--seed", "<seed>", "--no-audio", "-o", "<output>"
            ],
        }
        atomic_json(job / "receipt.json", receipt)
        atomic_json(job / "status.json", {"status": "done", "job_id": job.name, "finished": receipt["finished"]})
        atomic_json(output_dir / "external-ltx-mlx-receipt.json", receipt)
        return receipt
    except Exception as exc:
        failed = {"schema": JOB_SCHEMA, "status": "failed", "job_id": job.name,
                  "started": started, "finished": now(), "error": str(exc)}
        atomic_json(job / "receipt.json", failed)
        atomic_json(job / "status.json", failed)
        return failed
    finally:
        try:
            lock.unlink()
        except FileNotFoundError:
            pass


def jobs(queue: Path) -> list[Path]:
    if not queue.exists():
        return []
    return [p for p in sorted(queue.iterdir())
            if p.is_dir() and (p / "request.json").is_file() and not (p / "receipt.json").is_file()]


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="BeeFlow host-side external LTX MLX worker")
    p.add_argument("--root", type=Path, default=ROOT, help="BeeFlow 根目录")
    p.add_argument("--queue", type=Path, default=ROOT / "workspace/.runtime/external-ltx-mlx/jobs")
    p.add_argument("--python", dest="python_path", help="宿主机 LTX MLX Python")
    p.add_argument("--model", dest="model_path", help="宿主机模型目录")
    p.add_argument("--runner", type=Path, default=ROOT / "scripts/external_ltx_mlx_cli.py")
    p.add_argument("--poll", type=float, default=2.0)
    p.add_argument("--once", action="store_true", help="处理一个可用 job 后退出")
    p.add_argument("--skip-probe", action="store_true", help="仅用于离线测试，不探测 GPU")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    root = args.root.expanduser().resolve()
    queue = args.queue.expanduser().resolve()
    runner = args.runner.expanduser().resolve()
    if root != ROOT and not (root / "scripts/external_ltx_mlx_cli.py").exists():
        raise SystemExit("指定的 BeeFlow 根目录缺少 worker 适配器")
    if not runner.is_file():
        raise SystemExit("找不到 worker runner: " + str(runner))
    python = python_path(args.python_path)
    model = model_path(args.model_path)
    queue.mkdir(parents=True, exist_ok=True)
    probe = None if args.skip_probe else device_probe(python)
    print(json.dumps({"worker": "external-ltx-mlx", "queue": str(queue), "python": str(python),
                      "model": str(model), "device": probe}, ensure_ascii=False), flush=True)
    while True:
        found = False
        for job in jobs(queue):
            found = True
            result = run_job(job, root, python, model, runner, probe)
            print(json.dumps(result, ensure_ascii=False), flush=True)
            if args.once:
                return 0 if result.get("status") == "done" else 1
            break
        if args.once:
            return 0
        if not found:
            time.sleep(max(0.2, args.poll))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc))

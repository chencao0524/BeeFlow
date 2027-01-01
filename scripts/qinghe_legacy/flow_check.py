#!/usr/bin/env python3
"""Final, file-backed gate for one Qinghe v1.2 runtime.

``contract_check`` validates planning structure.  This command closes the
second gap by resolving receipt paths, checking their hashes, and probing the
actual master file.  It is read-only and never renders or publishes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from contract_check import validate_runtime


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_json(path: Path, errors: list[str]) -> dict[str, Any] | None:
    if not path.is_file():
        errors.append(f"缺少回执: {path}")
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"JSON 无效: {path}: {exc}")
        return None
    if not isinstance(value, dict):
        errors.append(f"回执顶层必须是对象: {path}")
        return None
    return value


def resolve_ref(raw: Any, *, receipt: Path, runtime: Path, source: Path) -> Path | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    p = Path(raw).expanduser()
    if p.is_absolute():
        return p.resolve()
    for candidate in (receipt.parent / p, runtime / p, source / p):
        if candidate.exists():
            return candidate.resolve()
    return (runtime / p).resolve()


def verify_path_hash(value: Any, label: str, *, receipt: Path, runtime: Path, source: Path, errors: list[str]) -> Path | None:
    if isinstance(value, str):
        raw_path, expected = value, None
    elif isinstance(value, dict):
        raw_path = value.get("path") or value.get("file") or value.get("output")
        expected = value.get("sha256")
    else:
        errors.append(f"{label} 缺少 path")
        return None
    path = resolve_ref(raw_path, receipt=receipt, runtime=runtime, source=source)
    if path is None or not path.is_file():
        errors.append(f"{label} 文件不存在: {raw_path}")
        return None
    if expected:
        actual = sha256(path)
        if actual != expected:
            errors.append(f"{label} SHA-256 不一致: {path}")
    return path


def probe_video(path: Path, errors: list[str]) -> dict[str, Any]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        errors.append("找不到 ffprobe，无法验证成片解码")
        return {}
    cmd = [ffprobe, "-v", "error", "-show_entries",
           "stream=index,codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels:format=duration,size",
           "-of", "json", str(path)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode:
        errors.append(f"成片 ffprobe 失败: {path}: {proc.stderr.strip()}")
        return {}
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        errors.append(f"成片 ffprobe 输出无效: {path}")
        return {}
    streams = data.get("streams", [])
    video = next((x for x in streams if x.get("codec_type") == "video"), None)
    audio = next((x for x in streams if x.get("codec_type") == "audio"), None)
    if not video:
        errors.append("成片缺少视频流")
    else:
        if (video.get("width"), video.get("height")) != (1080, 1920):
            errors.append(f"成片画幅不是 1080x1920: {video.get('width')}x{video.get('height')}")
        if video.get("codec_name") != "h264":
            errors.append(f"视频编码不是 H.264: {video.get('codec_name')}")
        if video.get("r_frame_rate") not in {"24/1", "24000/1001"}:
            errors.append(f"视频帧率不符合旧法要求: {video.get('r_frame_rate')}")
    if not audio:
        errors.append("成片缺少音频流")
    else:
        if audio.get("codec_name") != "aac":
            errors.append(f"音频编码不是 AAC: {audio.get('codec_name')}")
        if audio.get("sample_rate") != "48000":
            errors.append(f"音频采样率不是 48000: {audio.get('sample_rate')}")
        if audio.get("channels") != 2:
            errors.append(f"音频不是双声道: {audio.get('channels')}")
    return data


def check(runtime: Path, story_file: Path, k: int, *, method_profile: str) -> dict[str, Any]:
    runtime = runtime.resolve()
    source = runtime / "source"
    errors: list[str] = []
    warnings: list[str] = []
    contract = validate_runtime(runtime, story_file.resolve(), k, strict=True, expected_method_profile=method_profile)
    errors.extend(contract.get("errors", []))
    decision_path = source / "agent_decision.json"
    decision = read_json(decision_path, errors)
    if decision and decision.get("method_profile") != method_profile:
        errors.append(f"agent_decision.method_profile 应为 {method_profile}")

    receipts: dict[str, dict[str, Any] | None] = {}
    for name in ("editorial", "cast_sheet", "host_scene_plan", "cover_plan", "pilot", "performance_receipt", "mix_plan", "mix_report", "first_frame_vs_cover", "render_manifest", "release_manifest"):
        receipts[name] = read_json(source / f"{name}.json", errors)

    host = receipts["host_scene_plan"]
    performance = receipts["performance_receipt"]
    if host and not bool(host.get("enabled", True)):
        if performance and performance.get("status") not in {"not_applicable", "approved", "pass"}:
            errors.append("未启用数字人时 performance_receipt 必须为 not_applicable 或 approved")
    elif host and performance:
        if performance.get("status") != "approved":
            errors.append("启用数字人时 performance_receipt 必须为 approved")
        if len(performance.get("segments", [])) < len(host.get("segments", [])):
            errors.append("performance_receipt 段数少于 host_scene_plan 段数")

    cover = receipts["cover_plan"]
    if cover:
        for ratio in ("9x16", "3x4", "4x3"):
            item = cover.get("ratios", {}).get(ratio)
            if not isinstance(item, dict):
                errors.append(f"cover_plan 缺少 {ratio}")
                continue
            verify_path_hash(item, f"cover_plan.{ratio}", receipt=source / "cover_plan.json", runtime=runtime, source=source, errors=errors)

    pilot = receipts["pilot"]
    if pilot:
        rows = pilot.get("rows", [])
        if not rows:
            errors.append("pilot.rows 不能为空")
        for i, row in enumerate(rows, 1):
            for field in ("first", "one", "two", "fifth"):
                if field in row:
                    verify_path_hash(row[field], f"pilot.rows[{i}].{field}", receipt=source / "pilot.json", runtime=runtime, source=source, errors=errors)

    relation = receipts["first_frame_vs_cover"]
    if relation:
        first = relation.get("first_frame")
        if isinstance(first, dict) and first.get("path"):
            verify_path_hash(first, "first_frame_vs_cover.first_frame", receipt=source / "first_frame_vs_cover.json", runtime=runtime, source=source, errors=errors)

    render = receipts["render_manifest"]
    if render:
        if render.get("runtime") and Path(str(render["runtime"])).resolve() != runtime:
            errors.append("render_manifest.runtime 与当前 runtime 不一致")
        if decision_path.is_file() and render.get("agent_decision_sha256") != sha256(decision_path):
            errors.append("render_manifest 与当前 agent_decision SHA-256 不一致")
        if render.get("output"):
            output = resolve_ref(render["output"], receipt=source / "render_manifest.json", runtime=runtime, source=source)
            if output and output.is_dir():
                candidates = sorted(output.glob("*.mp4"))
                if not candidates:
                    errors.append("render_manifest.output 目录没有 mp4")
                else:
                    probe_video(candidates[0], errors)
            elif output and output.is_file():
                probe_video(output, errors)
            else:
                errors.append("render_manifest.output 不存在")

    release = receipts["release_manifest"]
    release_files: list[Path] = []
    if release:
        outputs = release.get("outputs", [])
        if not outputs:
            errors.append("release_manifest.outputs 不能为空")
        for i, item in enumerate(outputs, 1):
            path = verify_path_hash(item, f"release_manifest.outputs[{i}]", receipt=source / "release_manifest.json", runtime=runtime, source=source, errors=errors)
            if path:
                release_files.append(path)
        videos = [p for p in release_files if p.suffix.lower() == ".mp4"]
        if not videos:
            errors.append("release_manifest 没有可验证的 mp4")
        for video in videos:
            probe_video(video, errors)

    result = {
        "schema": "beeflow.qinghe.legacy-final-flow-check.v1",
        "ok": not errors,
        "runtime": str(runtime),
        "story_file": str(story_file.resolve()),
        "k": k,
        "method_profile": method_profile,
        "stages": {
            "contract": contract.get("ok", False),
            "receipts": not any(receipts[name] is None for name in receipts),
            "receipt_files_and_hashes": not errors,
            "master_decode": not errors,
        },
        "errors": errors,
        "warnings": warnings,
    }
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runtime", required=True)
    ap.add_argument("--story-file", required=True)
    ap.add_argument("--k", type=int, required=True)
    ap.add_argument("--method-profile", default="qinghe-legacy-direct-v1.2")
    args = ap.parse_args()
    result = check(Path(args.runtime), Path(args.story_file), args.k, method_profile=args.method_profile)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Project-owned entrypoint for the original Qinghe frame-render chain.

The renderer itself lives in scripts/qinghe_legacy/engine. A batch supplies a
runtime directory and an Agent-authored topic module in runtime/source. No
BeeMedia checkout or historical batch is imported by this entrypoint.
"""
from __future__ import annotations

import argparse
import importlib
import json
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENGINE = Path(__file__).resolve().parent / "engine"
CONTRACT = Path(__file__).resolve().parent / "contract_check.py"


def configure(args: argparse.Namespace) -> tuple[Path, Path, Path]:
    runtime = Path(args.runtime).expanduser().resolve()
    if not runtime.is_dir():
        raise SystemExit(f"运行目录不存在: {runtime}")
    source = Path(args.source).expanduser().resolve() if args.source else runtime / "source"
    if not source.is_dir():
        raise SystemExit(f"运行目录缺少 source: {source}")
    story = Path(args.story_file).expanduser().resolve() if args.story_file else source / "scripts.json"
    if not story.is_file():
        raise SystemExit(f"缺少故事配置 scripts.json，请通过 --story-file 指定: {story}")
    os.environ.update({
        "BEEFLOW_ROOT": str(ROOT),
        "QINGHE_RUNTIME": str(runtime),
        "QINGHE_SOURCE": str(source),
        "QINGHE_STORY_FILE": str(story),
        "QINGHE_PORTRAIT_DIR": str(Path(args.portrait_dir).expanduser().resolve()) if args.portrait_dir else str(source),
        "K": str(args.k),
        "PALETTE": str(args.k),
        "FULL": "1",
        "QINGHE_METHOD_PROFILE": args.method_profile,
    })
    if args.audio_library:
        os.environ["QINGHE_AUDIO_LIBRARY"] = str(Path(args.audio_library).expanduser().resolve())
    sys.path.insert(0, str(ENGINE))
    sys.path.insert(1, str(source))
    os.chdir(runtime)
    return runtime, source, story


def check_runtime(runtime: Path, source: Path, story: Path, k: int, topic_module: str, *, strict: bool = False) -> dict:
    data = json.loads(story.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise SystemExit("故事配置必须是非空数组")
    if not 1 <= k <= len(data):
        raise SystemExit(f"k={k} 超出故事配置范围 1..{len(data)}")
    key = str(data[k - 1].get("key", ""))
    module_name = topic_module or f"{key}look"
    required = [
        source / "plan.json",
        runtime / "work" / "live" / f"timeline{k}.json",
        source / f"en{k}.json",
        source / f"{module_name}.py",
    ]
    missing = [str(p) for p in required if not p.is_file()]
    if missing:
        raise SystemExit("运行合同缺少文件:\n" + "\n".join(missing))
    module_path = source / (module_name + ".py")
    if os.getenv("QINGHE_PROBE_IMPORT") == "1":
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            raise SystemExit(f"原生渲染依赖未满足，无法导入 {module_name}: {exc.name}。请在旧版绘制环境或宿主机执行") from exc
        if not hasattr(module, "Film"):
            raise SystemExit(f"主题模块 {module_name} 缺少 Film 类")
    report = {
        "ok": True,
        "method_profile": os.getenv("QINGHE_METHOD_PROFILE", "qinghe-legacy-direct-v1.2"),
        "runtime": str(runtime),
        "source": str(source),
        "story_file": str(story),
        "k": k,
        "story_key": key,
        "topic_module": module_name,
        "topic_module_path": str(module_path),
        "import_probe": os.getenv("QINGHE_PROBE_IMPORT") == "1",
        "engine": str(ENGINE.relative_to(ROOT)),
        "historical_batch_import": False,
    }
    if strict:
        sys.path.insert(0, str(CONTRACT.parent))
        from contract_check import validate_runtime
        contract = validate_runtime(runtime, story, k, strict=True)
        report["contract"] = contract
        if not contract["ok"]:
            raise SystemExit("严格运行合同未通过:\n" + "\n".join(contract["errors"]))
    return report


def write_render_manifest(runtime: Path, source: Path, report: dict, *, status: str, output: Path | None) -> Path:
    decision = source / "agent_decision.json"
    if not decision.is_file():
        raise SystemExit("渲染回执无法绑定 agent_decision.json")
    manifest = {
        "schema": "beeflow.qinghe.legacy-render-manifest.v1",
        "status": status,
        "method_profile": report.get("method_profile", os.getenv("QINGHE_METHOD_PROFILE", "qinghe-legacy-direct-v1.2")),
        "method_runtime_bound": True,
        "runtime": str(runtime),
        "k": report["k"],
        "topic_module": report["topic_module"],
        "edition": report.get("edition"),
        "agent_decision": str(decision),
        "agent_decision_sha256": hashlib.sha256(decision.read_bytes()).hexdigest(),
        "output": str(output) if output else None,
    }
    target = source / "render_manifest.json"
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def main() -> int:
    ap = argparse.ArgumentParser(prog="qinghe_legacy.native_render")
    ap.add_argument("--runtime", required=True, help="单次运行目录，包含 source/ 和 work/")
    ap.add_argument("--source", help="运行目录中的 source 目录")
    ap.add_argument("--story-file", help="故事配置 JSON，默认 source/scripts.json")
    ap.add_argument("--portrait-dir", help="人物原图目录，默认 source/")
    ap.add_argument("--audio-library", help="可选的已登记配乐/音效库目录")
    ap.add_argument("--k", type=int, required=True, help="故事编号")
    ap.add_argument("--topic-module", help="主题 Film 模块名，默认 <story.key>look")
    ap.add_argument("--mode", choices=("check", "review", "render", "final-check"), default="check")
    ap.add_argument("--strict", action="store_true", help="同时校验 Agent 决定、shot_plan、TTS、出镜和混音合同")
    ap.add_argument("--edition", default="pilot", help="review 输出目录名")
    ap.add_argument("--method-profile", default=os.getenv("QINGHE_METHOD_PROFILE", "qinghe-legacy-direct-v1.2"), help="方法包版本")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int)
    args = ap.parse_args()
    runtime, source, story = configure(args)
    if args.mode == "final-check":
        # The final check is deliberately separate from rendering.  It reads
        # every receipt, resolves file references and probes the actual output.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from flow_check import check as final_check
        result = final_check(runtime, story, args.k, method_profile=args.method_profile)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1
    report = check_runtime(runtime, source, story, args.k, args.topic_module,
                           strict=args.strict or args.mode in {"review", "render"})
    if args.mode == "check":
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    try:
        theater = importlib.import_module("theater")
    except ModuleNotFoundError as exc:
        raise SystemExit(f"原生渲染依赖未满足，无法启动旧法引擎: {exc.name}。请在宿主机旧版绘制环境执行") from exc
    if args.mode == "review":
        out = theater.review(args.k, args.edition)
        report["output"] = str(out)
        report["edition"] = args.edition
        report["render_manifest"] = str(write_render_manifest(runtime, source, report, status="pilot", output=Path(out)))
    else:
        theater.render(args.k, args.edition, args.start, args.end)
        report["output"] = str(runtime / "work" / args.edition)
        report["edition"] = args.edition
        report["render_manifest"] = str(write_render_manifest(runtime, source, report, status="rendered", output=Path(report["output"])))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

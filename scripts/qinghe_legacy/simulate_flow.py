#!/usr/bin/env python3
"""Read-only simulation of the project-owned Qinghe legacy flow.

This command walks the same contracts used by the v1.1 entrypoint. It never
renders, invokes a worker, changes a runtime, or treats an archived batch as a
new run.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / "scripts/qinghe_legacy/engine"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from contract_check import validate_runtime  # noqa: E402
from flow_check import check as final_flow_check  # noqa: E402


def stage(name: str, old: list[str], current: list[str], missing: list[str], *, status: str, note: str = "") -> dict:
    return {"name": name, "status": status, "old_evidence": old, "current_entry": current, "missing": missing, "note": note}


def _status(missing: list[str]) -> str:
    return "pass" if not missing else "blocked"


def simulate(runtime: Path, story_file: Path, k: int) -> dict:
    value = json.loads(story_file.read_text(encoding="utf-8"))
    story = value if isinstance(value, list) else []
    key = story[k - 1].get("key") if len(story) >= k and isinstance(story[k - 1], dict) else None
    source = runtime / "source"
    contract = validate_runtime(runtime, story_file, k, strict=True)
    errors = contract["errors"]

    def has(fragment: str) -> bool:
        return not any(fragment in item for item in errors)

    decision_missing = [str(source / name) for name in ("agent_decision.json", "shot_plan.json") if not (source / name).is_file()]
    stages = [stage(
        "选题与 Agent 决策",
        ["docs/选题与热点证据.md", "docs/category02/scripts.json"],
        ["source/agent_decision.json", "source/shot_plan.json"],
        decision_missing,
        status=_status(decision_missing),
        note="必须以 approved、runtime_bound=true 的 Agent 决定绑定当前运行目录",
    )]

    voice_missing = [str(source / "voice_receipt.json"), str(runtime / "work/live" / f"s{k}.wav")]
    if source.joinpath("voice_receipt.json").is_file():
        voice_missing.remove(str(source / "voice_receipt.json"))
    if runtime.joinpath("work/live", f"s{k}.wav").is_file():
        voice_missing.remove(str(runtime / "work/live" / f"s{k}.wav"))
    stages.append(stage(
        "完整旁白与 TTS",
        ["external-tts-mlx", "work/live/segments_v2.json", f"work/live/s{k}.wav"],
        ["external TTS worker", "scripts/qinghe_legacy/voice_receipt.py", "source/voice_receipt.json"],
        voice_missing,
        status=_status(voice_missing),
        note="模型在外部执行，voice_receipt 把模型、音色、音频哈希和分段结果绑定回批次",
    ))

    timeline_missing = []
    timeline_path = runtime / "work/live" / f"timeline{k}.json"
    if not timeline_path.is_file():
        timeline_missing.append(str(timeline_path))
    elif not has(f"timeline{k}.json"):
        timeline_missing.append(f"{timeline_path} 的 fps/n/groups/cues/sampleRate/audio_sha256 结构")
    stages.append(stage(
        "逐句时间线",
        [str(timeline_path.relative_to(runtime)) if timeline_path.is_file() else f"work/live/timeline{k}.json"],
        ["source/plan.json", f"work/live/timeline{k}.json", f"source/en{k}.json"],
        timeline_missing,
        status=_status(timeline_missing),
        note="时间线必须是 24fps、逐句 cues、groups 和 24kHz 旁白的同一份事实源",
    ))

    host_missing = [] if (source / "host_scene_plan.json").is_file() else [str(source / "host_scene_plan.json")]
    stages.append(stage(
        "数字人出镜计划",
        ["source/positions.json", "source/approved.json", "host-board.json"],
        ["source/host_scene_plan.json", "source/performance_receipt.json"],
        host_missing,
        status=_status(host_missing),
        note="不出镜也要写 enabled=false 和 reason，出镜必须有帧区间、目的、下一镜和避让几何",
    ))

    render_missing = [str(p) for p in (ENGINE / "studio.py", ENGINE / "live.py", ENGINE / "theater.py", ENGINE / "paths.py") if not p.is_file()]
    topic = source / f"{key}look.py" if key else source / "<topic>look.py"
    if not topic.is_file():
        render_missing.append(str(topic))
    stages.append(stage(
        "逐帧信息图渲染",
        ["source/theater.py", "source/studio.py", "source/live.py", f"source/{key or '<topic>'}look.py"],
        ["scripts/qinghe_legacy/native_render.py", "scripts/qinghe_legacy/engine/", "runtime/source/<topic>look.py"],
        render_missing,
        status=_status(render_missing),
        note="沙箱只做合同模拟，cv2 等原生依赖仍需宿主机探测后才能 review/render",
    ))

    stem_dir = runtime / "work/sound1" / str(k)
    mix_missing = [str(source / "mix_plan.json")]
    if (source / "mix_plan.json").is_file():
        mix_missing.clear()
    for name in ("voice.wav", "music.wav", "foley.wav", "mix.wav", "report.json"):
        if stem_dir.exists() and not (stem_dir / name).is_file():
            mix_missing.append(str(stem_dir / name))
    stages.append(stage(
        "配乐、拟音与混音",
        [f"work/sound1/{k}/voice.wav", f"work/sound1/{k}/music.wav", f"work/sound1/{k}/foley.wav", "source/mix_bell.py"],
        ["source/mix_plan.json", "scripts/qinghe_legacy/engine/mix_new.py", "scripts/qinghe_mix_report.py"],
        mix_missing,
        status=_status(mix_missing),
        note="新入口拒绝按 k 号偷偷套旧拟音表，必须把 cue、拟音事件和选择理由写入 mix_plan",
    ))

    output = runtime / "output/master1"
    master_missing = [] if any(output.glob("*.mp4")) else [str(output / "<master>.mp4")]
    stages.append(stage(
        "母版封装与解码",
        ["source/master.py", "qa/final.ffprobe.json", "qa/final.loudnorm.txt"],
        ["scripts/qinghe_legacy/engine/master.py", "ffprobe", "ffmpeg -xerror"],
        master_missing,
        status=_status(master_missing),
        note="成片存在不等于门禁通过，还要把 ffprobe、响度和 xerror 结果写入回执",
    ))

    cover_missing = [str(source / "cover_plan.json")]
    if (source / "cover_plan.json").is_file():
        cover_missing.clear()
    for ratio in ("9x16", "3x4", "4x3"):
        if not any((runtime / "work/art02").glob(f"*{ratio}*.jpg")) and not any((runtime / "work/art02").glob(f"*{ratio}*.png")):
            cover_missing.append(f"work/art02/*{ratio}*.jpg/png")
    stages.append(stage(
        "独立封面",
        ["source/jacket.py", "source/jacket02.py", "work/art02/c1-*.jpg"],
        ["scripts/qinghe_cover_manifest.py", "source/cover_plan.json"],
        cover_missing,
        status=_status(cover_missing),
        note="排版器仍由 Agent 选择并生成，BeeFlow 负责三比例、hero_rect 和哈希回执",
    ))

    pilot_missing = []
    for path in (source / "pilot.json", source / "first_frame_vs_cover.json"):
        if not path.is_file():
            pilot_missing.append(str(path))
    if not (runtime / "qa/final-contact.jpg").is_file():
        pilot_missing.append(str(runtime / "qa/final-contact.jpg"))
    stages.append(stage(
        "pilot、首帧与封面关系",
        ["source/first_take.py", "qa/pilot", "qa/final-contact.jpg"],
        ["scripts/qinghe_pilot_manifest.py", "source/pilot.json", "source/first_frame_vs_cover.json"],
        pilot_missing,
        status=_status(pilot_missing),
        note="pilot 必须来自最终正片，独立封面另行留证，不能把封面文件冒充首帧",
    ))

    release_missing = []
    for name in ("release_manifest.json", "来源与署名.md", "封面与发布.md"):
        if not (source / name).is_file() and not (runtime / "output").joinpath(name).is_file():
            release_missing.append(name)
    stages.append(stage(
        "交付包与发布材料",
        ["source/release_bell.py", "source/release.py", "SRT", "发布稿", "SHA256SUMS.txt"],
        ["scripts/qinghe_release_manifest.py", "source/release_manifest.json", "来源与署名清单", "封面与发布表"],
        release_missing,
        status=_status(release_missing),
        note="manifest 还要能回读正片、三种封面、字幕、发布稿、来源与 AI 声明状态",
    ))

    final_check = final_flow_check(runtime, story_file, k, method_profile="qinghe-legacy-direct-v1.2")
    final_missing = list(final_check.get("errors", []))
    stages.append(stage(
        "最终文件、哈希与解码门禁",
        ["source/*.json 回执", "ffprobe", "交付文件 SHA-256"],
        ["scripts/qinghe_legacy/flow_check.py", "./beeflow qinghe --mode final-check"],
        final_missing,
        status=_status(final_missing),
        note="综合门禁必须在正式交付前实际运行，不能用回执字段或已有制品存在替代文件、哈希和解码验证",
    ))

    blocked = [item["name"] for item in stages if item["status"] == "blocked"]
    return {
        "schema": "beeflow.qinghe.legacy-flow-simulation.v2",
        "runtime": str(runtime),
        "story_file": str(story_file),
        "k": k,
        "story_key": key,
        "contract": contract,
        "stages": stages,
        "blocked_stages": blocked,
        "ok": not blocked and contract["ok"],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runtime", required=True)
    ap.add_argument("--story-file", required=True)
    ap.add_argument("--k", type=int, required=True)
    ap.add_argument("--output")
    args = ap.parse_args()
    report = simulate(Path(args.runtime).resolve(), Path(args.story_file).resolve(), args.k)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

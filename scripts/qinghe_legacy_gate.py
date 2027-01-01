#!/usr/bin/env python3
"""Hard gate for the three old-style Qinghe deterministic receipts."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def load(path: Path):
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host-plan", required=True)
    ap.add_argument("--cover-plan", required=True)
    ap.add_argument("--performance-receipt", required=True)
    ap.add_argument("--editorial", required=True)
    ap.add_argument("--cast-sheet", required=True)
    ap.add_argument("--pilot", required=True)
    ap.add_argument("--mix-report", required=True)
    ap.add_argument("--release-manifest", required=True)
    ap.add_argument("--render-manifest", required=False)
    ap.add_argument("--agent-decision", required=False)
    ap.add_argument("--strict", action="store_true", help="启用 v1.1 逐镜、TTS、时间线、混音和首帧关系硬门禁")
    ap.add_argument("--shot-plan", required=False)
    ap.add_argument("--voice-receipt", required=False)
    ap.add_argument("--timeline", required=False)
    ap.add_argument("--mix-plan", required=False)
    ap.add_argument("--first-frame-vs-cover", required=False)
    args = ap.parse_args()
    errors = []

    host = load(Path(args.host_plan))
    host_enabled = True
    if not host:
        errors.append("缺少 host_scene_plan.json")
    else:
        host_enabled = bool(host.get("enabled", True))
        if not host_enabled:
            if not host.get("reason"):
                errors.append("host_scene_plan.enabled=false 时缺少 reason")
            if host.get("segments", []) not in ([], None):
                errors.append("host_scene_plan.enabled=false 时 segments 应为空")
        else:
            for i, segment in enumerate(host.get("segments", []), 1):
                for field in ("shot", "start_frame", "end_frame", "job", "placement", "purpose", "next_shot"):
                    if field not in segment:
                        errors.append(f"host segment {i} 缺少 {field}")
                placement = segment.get("placement", {})
                for field in ("center", "width", "height", "radius", "crop_anchor"):
                    if field not in placement:
                        errors.append(f"host segment {i} placement 缺少 {field}")

    cover = load(Path(args.cover_plan))
    if not cover:
        errors.append("缺少 cover_plan.json")
    else:
        if cover.get("status") != "ready":
            errors.append(f"cover_plan status={cover.get('status')}")
        for ratio in ("9x16", "3x4", "4x3"):
            item = cover.get("ratios", {}).get(ratio, {})
            for field in ("path", "sha256", "hero_rect"):
                if not item.get(field):
                    errors.append(f"cover {ratio} 缺少 {field}")

    performance = load(Path(args.performance_receipt))
    if not performance:
        errors.append("缺少 performance_receipt.json")
    elif not host_enabled:
        if performance.get("status") not in {"not_applicable", "approved"}:
            errors.append(f"数字人未启用时 performance_receipt 应为 not_applicable，当前={performance.get('status')}")
    else:
        if performance.get("status") != "approved":
            errors.append(f"performance_receipt status={performance.get('status')}")
        required = ("spoken", "audio_sha256", "portrait_sha256", "raw_sha256", "trim_sha256",
                    "frame_shift", "clause_offsets", "selected_moments", "jaw_lip",
                    "confidence", "visual_note")
        for i, segment in enumerate(performance.get("segments", []), 1):
            if segment.get("status") != "approved":
                errors.append(f"performance segment {i} status={segment.get('status')}")
            for field in required:
                if segment.get(field) is None or segment.get(field) == "":
                    errors.append(f"performance segment {i} 缺少 {field}")

    editorial = load(Path(args.editorial))
    if not editorial:
        errors.append("缺少 editorial.json")
    else:
        for field in ("public", "value", "cause", "bias", "closing"):
            if field not in editorial and not any(field in row for row in editorial.get("rows", []) if isinstance(row, dict)):
                errors.append(f"editorial 缺少 {field}")

    cast = load(Path(args.cast_sheet))
    if not cast:
        errors.append("缺少 cast_sheet.json")
    else:
        rows = cast.get("rows", cast if isinstance(cast, list) else [])
        if not rows:
            errors.append("cast_sheet 没有 rows")
        for i, row in enumerate(rows, 1):
            for field in ("outfit", "hair", "props", "forbidden"):
                if field not in row:
                    errors.append(f"cast_sheet row {i} 缺少 {field}")

    pilot = load(Path(args.pilot))
    if not pilot:
        errors.append("缺少 pilot.json")
    else:
        for field in ("rows", "by"):
            if field not in pilot:
                errors.append(f"pilot 缺少 {field}")
        for i, row in enumerate(pilot.get("rows", []), 1):
            for field in ("first", "one", "two", "fifth", "audio", "first_clue_s"):
                if field not in row:
                    errors.append(f"pilot row {i} 缺少 {field}")

    mix = load(Path(args.mix_report))
    if not mix:
        errors.append("缺少 mix_report.json")
    else:
        for field in ("tracks", "voice_sha256", "music_sha256", "foley_sha256", "level_diff_db", "final_mix_sha256"):
            if field not in mix:
                errors.append(f"mix_report 缺少 {field}")

    release = load(Path(args.release_manifest))
    if not release:
        errors.append("缺少 release_manifest.json")
    else:
        outputs = release.get("outputs", [])
        if not outputs:
            errors.append("release_manifest 没有 outputs")
        for i, item in enumerate(outputs, 1):
            for field in ("path", "sha256", "kind"):
                if field not in item:
                    errors.append(f"release output {i} 缺少 {field}")

    if args.render_manifest or args.agent_decision:
        if not args.render_manifest or not args.agent_decision:
            errors.append("render-manifest 与 agent-decision 必须同时提供")
        else:
            render = load(Path(args.render_manifest))
            decision_path = Path(args.agent_decision)
            if not render:
                errors.append("缺少 render_manifest")
            elif not decision_path.is_file():
                errors.append("缺少 agent_decision")
            else:
                actual = hashlib.sha256(decision_path.read_bytes()).hexdigest()
                if render.get("agent_decision_sha256") != actual:
                    errors.append("render_manifest 与 agent_decision SHA-256 不一致")

    if args.strict:
        required_paths = {
            "shot_plan": args.shot_plan,
            "voice_receipt": args.voice_receipt,
            "timeline": args.timeline,
            "mix_plan": args.mix_plan,
            "first_frame_vs_cover": args.first_frame_vs_cover,
        }
        for name, raw in required_paths.items():
            if not raw:
                errors.append(f"严格门禁缺少 --{name.replace('_', '-')}")
        if args.shot_plan:
            shot = load(Path(args.shot_plan))
            rows = shot.get("shots", shot.get("shot_bindings", [])) if isinstance(shot, dict) else shot
            required = ("shot", "spoken", "onscreen", "visual", "layout", "animation", "transition", "host", "music", "sfx", "start", "end")
            if not isinstance(rows, list) or not rows:
                errors.append("shot_plan 没有非空 shots")
            else:
                for i, row in enumerate(rows, 1):
                    for field in required:
                        if field not in row:
                            errors.append(f"shot_plan 第 {i} 镜缺少 {field}")
        if args.voice_receipt:
            voice = load(Path(args.voice_receipt))
            for field in ("audio", "audio_sha256", "voice_label", "provider", "segments"):
                if not voice or not voice.get(field):
                    errors.append(f"voice_receipt 缺少 {field}")
        if args.timeline:
            timeline = load(Path(args.timeline))
            for field in ("fps", "n", "groups", "cues", "sampleRate", "audio_sha256"):
                if not timeline or field not in timeline:
                    errors.append(f"timeline 缺少 {field}")
            if timeline and timeline.get("fps") != 24:
                errors.append("timeline fps 必须为 24")
            if timeline and timeline.get("sampleRate") != 24000:
                errors.append("timeline sampleRate 必须为 24000")
        if args.mix_plan:
            mix_plan = load(Path(args.mix_plan))
            if not mix_plan or mix_plan.get("status") not in {"ready", "approved", "pass"}:
                errors.append("mix_plan 未完成")
            if not mix_plan or not isinstance(mix_plan.get("foley_events"), list) or not mix_plan.get("foley_events"):
                errors.append("mix_plan 缺少非空 foley_events")
            if not mix_plan or not mix_plan.get("reason"):
                errors.append("mix_plan 缺少选择理由")
        if args.first_frame_vs_cover:
            relation = load(Path(args.first_frame_vs_cover))
            for field in ("same_file", "first_frame", "cover_plan", "reason"):
                if not relation or field not in relation:
                    errors.append(f"first_frame_vs_cover 缺少 {field}")
            if relation and relation.get("same_file") is True and not relation.get("reason"):
                errors.append("same_file=true 必须有理由")

    result = {"ok": not errors, "errors": errors}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())

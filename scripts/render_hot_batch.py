#!/usr/bin/env python3
"""Render hot-batch videos from the v2 production contract.

The renderer consumes the exact ``shots`` list that passed the script gate,
renders one frame per narration segment, and writes a manifest containing the
spoken/visual/on-screen binding for every frame. A generic title card, a pilot
clip or a TTS file alone cannot masquerade as a finished production.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "workspace"
sys.path.insert(0, str(ROOT / "scripts"))
from production_pipeline import (  # noqa: E402
    production_contract_version,
    sha256,
    validate_production_plan,
    validate_shot_bindings,
)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def next_run_dir(root: Path, prefix: str) -> Path:
    existing = []
    for path in root.glob(prefix + "*"):
        if path.is_dir():
            try:
                existing.append(int(path.name.rsplit("-", 1)[-1]))
            except ValueError:
                continue
    return root / f"{prefix}{max(existing, default=0) + 1:02d}"


def ensure_helper(source: Path, target: Path) -> bool:
    if target.is_file() and target.stat().st_mtime >= source.stat().st_mtime:
        return True
    target.parent.mkdir(parents=True, exist_ok=True)
    built = subprocess.run(
        ["clang", "-framework", "Cocoa", str(source), "-o", str(target)],
        cwd=ROOT, capture_output=True, text=True,
    )
    if built.returncode != 0:
        print("FAIL 无法编译文字帧生成器 " + built.stderr[-500:])
        return False
    return target.is_file()


def render(batch_name: str, video: str | None) -> int:
    batch = SPACE / "batches" / batch_name
    if not batch.is_dir():
        print("FAIL 批次不存在", batch_name)
        return 1
    ids = [video] if video else [row["id"] for row in load(batch / "docs/热点选题池.json")["candidates"]]
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    if not Path(ffmpeg).is_file():
        print("FAIL 找不到 ffmpeg")
        return 1
    helper_source = ROOT / "scripts/pilot_text_frame.m"
    helper = ROOT / "workspace/.runtime/pilot-text-frame"
    if not ensure_helper(helper_source, helper):
        return 1
    scripts = {row["id"]: row for row in load(batch / "docs/film/scripts.json")}
    strict = production_contract_version(batch) >= 2
    failed = False

    for vid in ids:
        try:
            plan = {}
            shots = []
            if strict:
                _plan_path, plan = validate_production_plan(batch, vid, require_selection=True)
                _script_path, script_row, shots = validate_shot_bindings(batch, vid)
            else:
                script_row = scripts.get(vid, {})
                shots = script_row.get("shots") or []

            run = batch / "artifacts/runs" / vid
            manifests = sorted(
                list(run.glob("tts-output-v*/manifest.json"))
                + list(run.glob("tts-output-pipeline-v*/manifest.json")),
                key=lambda p: p.stat().st_mtime, reverse=True,
            )
            if not manifests:
                raise ValueError("缺 TTS manifest")
            manifest_path = manifests[0]
            manifest = load(manifest_path)
            audio = manifest_path.parent / "course.wav"
            rows = manifest.get("segments", [])
            if not audio.is_file() or not rows:
                raise ValueError("缺音频或分段")
            if strict and len(rows) != len(shots):
                raise ValueError(f"TTS 分段 {len(rows)} 与脚本镜头 {len(shots)} 不一致")
            if not strict:
                shots = [{"shot": i + 1, "spoken": row.get("text", ""), "visual": "", "onscreen": ""}
                         for i, row in enumerate(rows)]
            if len(shots) != len(rows):
                raise ValueError("渲染缺逐镜脚本")

            title = script_row.get("title", vid)
            canvas = plan.get("canvas") or {"width": 1920, "height": 1080}
            width = int(canvas.get("width") or 1920)
            height = int(canvas.get("height") or 1080)
            template_id = str(plan.get("selected_template_id") or "legacy")
            template_workdir = str(plan.get("template_workdir") or "")
            if strict and not template_workdir:
                selection = load(batch / "docs/videos" / vid / "resource_selection.json")
                template_workdir = str(selection.get("template_workdir") or "")

            out_dir = next_run_dir(run, "render-v2-") if strict else next_run_dir(run, "render-")
            out_dir.mkdir(parents=True, exist_ok=True)
            frames = []
            bindings = []
            phases = ([1, 2, 3] + [3] * max(0, len(rows) - 3))[:len(rows)]
            for index, (segment, shot, phase) in enumerate(zip(rows, shots, phases), 1):
                frame = out_dir / f"frame-{index:02d}.png"
                command = [
                    str(helper), str(frame), str(title), str(phase), str(width), str(height),
                    str(shot.get("onscreen", "")), str(shot.get("visual", "")), template_id,
                    f"镜头 {index}/{len(shots)}",
                ]
                made = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
                if made.returncode != 0 or not frame.is_file():
                    raise ValueError(f"第{index}镜文字帧生成失败 {made.stderr[-300:]}")
                frames.append(frame)
                bindings.append({
                    "shot": shot.get("shot", index),
                    "spoken": shot.get("spoken", ""),
                    "visual": shot.get("visual", ""),
                    "onscreen": shot.get("onscreen", ""),
                    "transition": shot.get("transition", ""),
                    "duration": float(segment.get("seconds", 0)) + float(segment.get("pause_after", 0)),
                    "frame": str(frame.relative_to(ROOT)),
                    "frame_sha256": sha256(frame),
                })

            durations = [max(float(row.get("seconds", 0)) + float(row.get("pause_after", 0)), 0.1) for row in rows]
            total = float(manifest.get("duration", sum(durations)))
            if durations:
                durations[-1] += total - sum(durations)
            inputs, filters = [], []
            for index, (frame, duration) in enumerate(zip(frames, durations)):
                inputs += ["-loop", "1", "-t", f"{duration:.3f}", "-i", str(frame)]
                filters.append(f"[{index}:v]fps=30,trim=duration={duration:.3f},setpts=PTS-STARTPTS[v{index}]")
            filters.append("".join(f"[v{index}]" for index in range(len(frames))) +
                           f"concat=n={len(frames)}:v=1:a=0,format=yuv420p[v]")
            output = out_dir / "正式成片.mp4"
            command = [
                ffmpeg, "-v", "error", "-y", *inputs, "-i", str(audio),
                "-filter_complex", ";".join(filters), "-map", "[v]", "-map", f"{len(frames)}:a",
                "-t", f"{total:.3f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(output),
            ]
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            if result.returncode:
                raise ValueError("FFmpeg 合成失败 " + result.stderr[-500:])
            render_manifest = {
                "schema": "beeflow.render-manifest/2",
                "status": "pass",
                "batch_id": batch_name,
                "video_id": vid,
                "selected_template_id": template_id,
                "template_workdir": template_workdir,
                "canvas": {"width": width, "height": height, "fps": 30},
                "script": str((batch / "docs/film/scripts.json").relative_to(ROOT)),
                "tts_manifest": str(manifest_path.relative_to(ROOT)),
                "shot_count": len(shots),
                "bindings": bindings,
                "output": str(output.relative_to(ROOT)),
                "output_sha256": sha256(output),
                "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            }
            (out_dir / "render_manifest.json").write_text(
                json.dumps(render_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            print("BUILD", vid, output.relative_to(ROOT), f"template={template_id} shots={len(shots)} canvas={width}x{height}")
        except (ValueError, KeyError, TypeError) as exc:
            failed = True
            print("FAIL", vid, str(exc))
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("batch")
    parser.add_argument("--video")
    args = parser.parse_args()
    raise SystemExit(render(args.batch, args.video))

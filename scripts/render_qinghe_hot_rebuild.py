#!/usr/bin/env python3
"""Render the Qinghe-style vertical hot-topic rebuild.

This renderer keeps the narration as the only final audio track.  Qinghe
host clips are silent A2V picture layers driven by the matching narration
segment, then placed at semantic hand-off points in the upper-right safe area.
"""
from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FONT = "/System/Library/Fonts/STHeiti Medium.ttc"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def esc(value: str) -> str:
    return value.replace("'", "\\'")


def write_text(path: Path, text: str) -> str:
    path.write_text(text, encoding="utf-8")
    return str(path)


def wrap(text: str, width: int = 15) -> str:
    out = []
    line = ""
    for ch in text:
        line += ch
        if len(line) >= width and ch in "，。？！：；、｜=+→·":
            out.append(line)
            line = ""
    if line:
        out.append(line)
    return "\n".join(out)


def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-1200:] or "ffmpeg failed")


def ensure_frame_helper() -> Path:
    target = ROOT / "workspace/.runtime/qinghe-frame"
    source = ROOT / "scripts/qinghe_frame.m"
    if not target.is_file() or target.stat().st_mtime < source.stat().st_mtime:
        target.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(["clang", "-framework", "Cocoa", str(source), "-o", str(target)], cwd=ROOT, capture_output=True, text=True)
        if proc.returncode:
            raise RuntimeError(proc.stderr[-1200:] or "qinghe frame helper compile failed")
    return target


def render_video(batch_name: str, video_id: str) -> Path:
    batch = ROOT / "workspace/batches" / batch_name
    script_rows = {row["id"]: row for row in load(batch / "docs/film/scripts.json")}
    row = script_rows[video_id]
    root_run = batch / "artifacts/runs/qinghe-rebuild-01" / video_id
    tts_dir = root_run / "tts-output-qinghe-v1"
    manifest = load(tts_dir / "manifest.json")
    shots = list(row["shots"])
    segments = manifest["segments"]
    # The source hot-batch script kept the final sharing sentence in the
    # narration groups while the original visual plan folded it into the
    # conclusion shot.  Make that binding explicit for this rebuild instead
    # of dropping the sentence or silently shortening the audio.
    if len(segments) == len(shots) + 1:
        last = dict(shots[-1])
        last["shot"] = len(shots) + 1
        last["spoken"] = segments[-1].get("text", "")
        last["onscreen"] = "先查清楚，再下单"
        last["visual"] = "把核验清单转给准备买大件的家人。"
        last["transition"] = "来源标注停留后淡出。"
        shots.append(last)
    if len(shots) != len(segments):
        raise ValueError(f"{video_id}: shot/TTS count mismatch {len(shots)} != {len(segments)}")
    out_dir = root_run / "final"
    shot_dir = out_dir / "shots"
    shot_dir.mkdir(parents=True, exist_ok=True)
    text_dir = out_dir / "text"
    text_dir.mkdir(parents=True, exist_ok=True)
    frame_helper = ensure_frame_helper()
    host_map = {1: root_run / "digital-human/host-01-v1/result.mp4"}
    if video_id == "video-01":
        host_map[7] = root_run / "digital-human/host-07-v1/result.mp4"
    else:
        host_map[6] = root_run / "digital-human/host-06-v1/result.mp4"

    durations = [float(s["seconds"]) + float(s.get("pause_after", 0)) for s in segments]
    starts = []
    cursor = 0.0
    for duration in durations:
        starts.append(cursor)
        cursor += duration

    shots_out: list[Path] = []
    for idx, (shot, duration) in enumerate(zip(shots, durations), 1):
        bg = "0b123b" if idx % 2 else "121b4b"
        onscreen = wrap(shot.get("onscreen", ""), 14)
        visual = shot.get("visual", "")
        frame = root_run / "frames" / f"qinghe-{idx:02d}.png"
        frame.parent.mkdir(parents=True, exist_ok=True)
        helper_proc = subprocess.run([str(frame_helper), str(frame), row["title"], onscreen, visual, f"镜头 {idx}/{len(shots)}"], cwd=ROOT, capture_output=True, text=True)
        if helper_proc.returncode or not frame.is_file():
            raise RuntimeError(helper_proc.stderr[-1200:] or "qinghe frame generation failed")
        shot_file = shot_dir / f"shot-{idx:02d}.mp4"
        cmd = [
            "ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(frame), "-t", f"{duration:.3f}",
        ]
        host = host_map.get(idx)
        if host and host.is_file():
            filter_graph = (
                "[0:v]format=yuv420p[bg];"
                "[1:v]tpad=stop_mode=clone:stop_duration=5,scale=300:368,"
                "pad=310:381:(ow-iw)/2:(oh-ih)/2:color=101735,"
                "setsar=1[host];"
                "[bg][host]overlay=x=700:y=270:eof_action=pass:eval=frame,"
                "drawbox=x=695:y=265:w=320:h=391:color=ccff22@0.95:t=5[out]"
            )
            cmd += ["-i", str(host), "-filter_complex", filter_graph, "-map", "[out]"]
        else:
            cmd += ["-map", "0:v"]
        # Keep the duration as a final output option as well.  This matters
        # when a silent A2V host clip is shorter than the still-frame input.
        cmd += ["-r", "24", "-shortest", "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(shot_file)]
        run(cmd)
        shots_out.append(shot_file)

    concat = out_dir / "concat.txt"
    concat.write_text("".join(f"file {shlex.quote(str(path))}\n" for path in shots_out), encoding="utf-8")
    silent = out_dir / "picture.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-c", "copy", str(silent)])
    output = out_dir / "正式成片-青禾声线.mp4"
    audio = tts_dir / "course.wav"
    run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0", "-t", f"{sum(durations):.3f}", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", str(output)])
    meta = {
        "schema": "beeflow.qinghe-hot-rebuild/1",
        "video_id": video_id,
        "canvas": {"width": 1080, "height": 1920, "fps": 24},
        "voice": "qinghe-K",
        "voice_reference": "workspace/batches/20261231-douyin-hot-topic-03/artifacts/source/qinghe-k-reference.wav",
        "tts_manifest": str((tts_dir / "manifest.json").relative_to(ROOT)),
        "host_method": "LTX A2V driven by the exact matching narration segment, silent overlay in final mix",
        "host_segments": [{"shot": k, "start": starts[k - 1], "end": starts[k - 1] + durations[k - 1], "source": str(v.relative_to(ROOT))} for k, v in host_map.items() if v.is_file()],
        "output": str(output.relative_to(ROOT)),
    }
    (out_dir / "render_manifest.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("batch")
    parser.add_argument("--video", required=True)
    args = parser.parse_args()
    print(render_video(args.batch, args.video))

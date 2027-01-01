#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, subprocess
from pathlib import Path
from qinghe.receipts import sha256, write_json


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    video, audio = Path(args.video), Path(args.audio)
    if not video.is_file() or not audio.is_file():
        raise SystemExit("video/audio 不存在")
    row = {"video": str(video), "result": "pending_review", "first_clue_s": None}
    for key, sec in (("first", 0), ("one", 1), ("two", 2), ("fifth", 5)):
        target = Path(args.output).parent / "pilot" / f"{key}.jpg"
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(sec), "-i", str(video), "-frames:v", "1", str(target)], check=True)
        row[key] = {"file": str(target), "sha256": sha256(target)}
    row["audio"] = {"file": str(audio), "sha256": sha256(audio)}
    write_json(Path(args.output), {"schema": "beeflow.qinghe.pilot.v1", "by": "Agent", "rows": [row], "status": "pending_review"})
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

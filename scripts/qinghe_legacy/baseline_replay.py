#!/usr/bin/env python3
"""Read-only verification of one representative historical Qinghe runtime."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def probe(path: Path) -> dict:
    cmd = ["ffprobe", "-v", "error", "-show_entries",
           "format=filename,duration,size:stream=index,codec_type,codec_name,width,height,sample_rate,channels",
           "-of", "json", str(path)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        return {"ok": False, "error": p.stderr.strip(), "path": str(path)}
    try:
        return {"ok": True, **json.loads(p.stdout)}
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": str(exc), "path": str(path)}


def image_size(path: Path) -> dict:
    """Read common PNG/JPEG dimensions without requiring a rendering package."""
    data = path.read_bytes()[:32]
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
        return {"width": width, "height": height, "format": "png"}
    p = subprocess.run(["file", str(path)], capture_output=True, text=True)
    return {"file": p.stdout.strip()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--category", default="category-02")
    ap.add_argument("--k", type=int, default=1)
    args = ap.parse_args()
    root = Path(args.baseline).expanduser().resolve()
    out = Path(args.output).expanduser().resolve()
    runtime = root / "artifacts" / "runs" / args.category
    source = runtime / "source"
    docs = root / "docs" / ("category02" if args.category == "category-02" else "category03")
    story = docs / "scripts.json"
    stories = json.loads(story.read_text(encoding="utf-8"))
    story_row = next((x for x in stories if int(x.get("k", 0)) == args.k), stories[args.k - 1])
    key = story_row.get("key", "")
    checks = {
        "studio": source / "studio.py",
        "live": source / "live.py",
        "master": source / "master.py",
        "story_plan": source / "plan.json",
        "spoken_plan": source / f"en{args.k}.json",
        "host_positions": source / "positions.json",
        "host_performances": source / "performances.json",
        "timeline": runtime / "work" / "live" / f"timeline{args.k}.json",
        "narration_audio": runtime / "work" / "live" / f"s{args.k}.wav",
        "master_video": runtime / "output" / "master1" / f"{key}.mp4",
        "cover": root / "artifacts" / "source" / args.category / f"cover{args.k}.png",
        "host_board": docs / "host-board.json",
        "pilot": docs / "pilot.json",
        "release_manifest": root / "docs" / "release09" / "manifest.csv",
    }
    evidence = {}
    missing = []
    for label, path in checks.items():
        row = {"path": str(path), "exists": path.is_file()}
        if path.is_file():
            row.update({"bytes": path.stat().st_size, "sha256": digest(path)})
        else:
            missing.append(label)
        evidence[label] = row

    timeline = {}
    if checks["timeline"].is_file():
        try:
            timeline = json.loads(checks["timeline"].read_text(encoding="utf-8"))
        except Exception as exc:  # evidence remains useful even if a legacy file is malformed
            timeline = {"parse_error": str(exc)}
    covers = image_size(checks["cover"]) if checks["cover"].is_file() else {"error": "missing"}

    ffprobe = probe(checks["master_video"]) if checks["master_video"].is_file() else {"ok": False, "error": "missing"}
    project_engine = Path(__file__).resolve().parent / "engine"
    comparison = []
    for name in ("studio.py", "live.py", "master.py", "theater.py", "eva.py", "spectrum.py", "house.py", "screen.py", "tools9.py", "before.py", "continuity.py", "mix_new.py"):
        old = source / name
        new = project_engine / name
        row = {"module": name, "old_path": str(old), "new_path": str(new), "old_exists": old.is_file(), "new_exists": new.is_file()}
        if old.is_file(): row["old_sha256"] = digest(old)
        if new.is_file(): row["new_sha256"] = digest(new)
        if old.is_file() and new.is_file():
            row["relation"] = "byte_identical" if row["old_sha256"] == row["new_sha256"] else "project_copy_with_adaptation"
        else:
            row["relation"] = "missing_in_one_side"
        comparison.append(row)

    report = {
        "schema": "beeflow.qinghe-legacy-baseline-replay.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "baseline_root": str(root),
        "historical_batch_unchanged": True,
        "representative": {"category": args.category, "k": args.k, "key": key, "label": story_row.get("label"), "title": story_row.get("title")},
        "required_evidence": evidence,
        "missing_evidence": missing,
        "timeline_snapshot": timeline,
        "cover_snapshot": covers,
        "master_ffprobe": ffprobe,
        "engine_comparison": comparison,
        "replay_status": "evidence_complete" if not missing and ffprobe.get("ok") else "evidence_incomplete",
        "render_status": "not_rendered_in_sandbox",
        "render_note": "This report validates the historical artifacts and project entry contract. It does not claim a new render reproduces the old film.",
    }
    out.mkdir(parents=True, exist_ok=True)
    target = out / "baseline-replay-category-02-k1.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(target), "replay_status": report["replay_status"], "missing_evidence": missing, "master_probe_ok": ffprobe.get("ok"), "cover": covers}, ensure_ascii=False, indent=2))
    return 0 if report["replay_status"] == "evidence_complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())

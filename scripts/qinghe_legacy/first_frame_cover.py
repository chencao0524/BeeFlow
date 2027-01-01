#!/usr/bin/env python3
"""Record the relationship between the final first frame and poster files."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--first-frame", required=True)
    ap.add_argument("--cover-plan", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--same-file", action="store_true")
    ap.add_argument("--reason", required=True)
    args = ap.parse_args()
    first = Path(args.first_frame).expanduser().resolve()
    plan_path = Path(args.cover_plan).expanduser().resolve()
    if not first.is_file() or not plan_path.is_file():
        raise SystemExit("首帧或 cover_plan 不存在")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan.get("status") != "ready":
        raise SystemExit("cover_plan 必须先为 ready")
    data = {
        "schema": "beeflow.qinghe.first-frame-vs-cover.v1",
        "same_file": bool(args.same_file),
        "first_frame": {"path": str(first), "sha256": sha256(first), "time_s": 0, "frame": 0},
        "cover_plan": {"path": str(plan_path), "sha256": sha256(plan_path)},
        "cover_files": [item for item in plan.get("ratios", {}).values()],
        "reason": args.reason,
    }
    if data["same_file"] and not args.reason.strip():
        raise SystemExit("same_file=true 必须说明理由")
    target = Path(args.output).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


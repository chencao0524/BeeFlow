#!/usr/bin/env python3
"""Validate and write the per-video Qinghe mix plan.

The actual DSP remains in ``engine/mix_new.py``.  This file records the
Agent's selected cue and every foley event so the old audio design is not
silently replaced by a hard-coded topic number.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def validate(plan: dict) -> list[str]:
    errors: list[str] = []
    if plan.get("status") not in {"ready", "approved", "pass"}:
        errors.append("status 必须是 ready/approved/pass")
    music = plan.get("music")
    if not isinstance(music, dict) or not isinstance(music.get("cue"), int):
        errors.append("music.cue 必须是整数")
    events = plan.get("foley_events")
    if not isinstance(events, list) or not events:
        errors.append("foley_events 必须是非空数组")
    else:
        for i, event in enumerate(events, 1):
            if not isinstance(event, dict):
                errors.append(f"foley_events[{i}] 必须是对象")
                continue
            for key in ("source", "start", "end", "at", "level"):
                if key not in event:
                    errors.append(f"foley_events[{i}] 缺少 {key}")
    if not plan.get("reason"):
        errors.append("必须记录配乐和拟音选择理由")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    path = Path(args.plan).expanduser().resolve()
    if not path.is_file():
        raise SystemExit(f"混音方案不存在: {path}")
    plan = json.loads(path.read_text(encoding="utf-8"))
    errors = validate(plan)
    print(json.dumps({"ok": not errors, "path": str(path), "errors": errors}, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())


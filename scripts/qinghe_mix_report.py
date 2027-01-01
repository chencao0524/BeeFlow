#!/usr/bin/env python3
from __future__ import annotations
import argparse
from pathlib import Path
from qinghe.receipts import sha256, write_json


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--music", required=True)
    ap.add_argument("--foley", required=True)
    ap.add_argument("--final", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    paths = {k: Path(v) for k, v in vars(args).items() if k in {"voice", "music", "foley", "final"}}
    if any(not p.is_file() for p in paths.values()):
        raise SystemExit("混音输入不存在")
    write_json(Path(args.output), {
        "schema": "beeflow.qinghe.mix-report.v1",
        "status": "pending_review",
        "tracks": [{"kind": k, "path": str(p), "sha256": sha256(p)} for k, p in paths.items()],
        "voice_sha256": sha256(paths["voice"]),
        "music_sha256": sha256(paths["music"]),
        "foley_sha256": sha256(paths["foley"]),
        "level_diff_db": None,
        "final_mix_sha256": sha256(paths["final"]),
        "review_required": "独听、原速合听和尾音复核后填写电平差"
    })
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

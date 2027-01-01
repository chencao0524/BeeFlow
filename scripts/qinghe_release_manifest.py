#!/usr/bin/env python3
from __future__ import annotations
import argparse
from pathlib import Path
from qinghe.receipts import sha256, write_json


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    root = Path(args.root)
    if not root.is_dir():
        raise SystemExit("交付目录不存在")
    outputs = []
    for p in sorted(x for x in root.rglob("*") if x.is_file() and x.name != Path(args.output).name):
        suffix = p.suffix.lower()
        kind = "video" if suffix == ".mp4" else "cover" if suffix in {".jpg", ".jpeg", ".png"} else "document"
        outputs.append({"kind": kind, "path": str(p), "sha256": sha256(p), "bytes": p.stat().st_size})
    write_json(Path(args.output), {"schema": "beeflow.qinghe.release-manifest.v1", "status": "ready", "outputs": outputs, "source_and_attribution": [], "ai_declaration": "pending_platform_review"})
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

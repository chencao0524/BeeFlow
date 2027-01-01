#!/usr/bin/env python3
"""Build a deterministic cover_plan.json for the Qinghe legacy method.

The image compositor remains responsible for art direction. This tool records
the actual source and outputs so a jpg cannot be treated as a complete cover
without its poster recipe and hashes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


RATIOS = ("9x16", "3x4", "4x3")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_rect(items: list[str]) -> dict[str, list[int]]:
    result: dict[str, list[int]] = {}
    for item in items:
        ratio, raw = item.split("=", 1)
        values = [int(v) for v in raw.split(",")]
        if ratio not in RATIOS or len(values) != 4:
            raise SystemExit(f"hero rect 格式应为 ratio=x,y,w,h: {item}")
        result[ratio] = values
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="无字 1:1 主视觉底片")
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--title", action="append", required=True, help="可重复，按标题层级传入")
    ap.add_argument("--palette", required=True)
    ap.add_argument("--brand-layer", action="append", default=[])
    ap.add_argument("--hero-rect", action="append", default=[])
    ap.add_argument("--output", default="cover_plan.json")
    args = ap.parse_args()

    source = Path(args.source)
    out_dir = Path(args.output_dir)
    if not source.is_file():
        raise SystemExit(f"主视觉不存在: {source}")
    if not out_dir.is_dir():
        raise SystemExit(f"封面目录不存在: {out_dir}")
    rects = parse_rect(args.hero_rect)
    outputs = {}
    for ratio in RATIOS:
        candidates = sorted(out_dir.glob(f"*{ratio}*.jpg")) + sorted(out_dir.glob(f"*{ratio}*.png"))
        if not candidates:
            raise SystemExit(f"缺少 {ratio} 封面输出: {out_dir}")
        path = candidates[-1]
        outputs[ratio] = {
            "path": str(path),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
            "hero_rect": rects.get(ratio),
        }
    plan = {
        "schema": "beeflow.qinghe.cover-plan.v1",
        "status": "ready" if all(v["hero_rect"] for v in outputs.values()) else "pending_geometry",
        "source_path": str(source),
        "source_sha256": sha256(source),
        "title": args.title,
        "palette": args.palette,
        "brand_layers": args.brand_layer,
        "ratios": outputs,
    }
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

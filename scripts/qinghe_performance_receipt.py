#!/usr/bin/env python3
"""Create and validate per-segment Qinghe performance receipts.

The external worker supplies model/output hashes. Agent review supplies the
timing, lip/jaw score and visual note. The generated receipt stays pending
until both layers exist.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


REQUIRED = (
    "spoken", "audio_sha256", "portrait_sha256", "raw_sha256", "trim_sha256",
    "frame_shift", "clause_offsets", "selected_moments", "jaw_lip",
    "confidence", "visual_note",
)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True, help="host_scene_plan.json")
    ap.add_argument("--worker-root", required=True, help="包含 <job>/external-ltx-mlx-receipt.json 的目录")
    ap.add_argument("--portrait", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    plan_path = Path(args.plan)
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    segments = plan.get("segments", [])
    portrait = Path(args.portrait)
    if not portrait.is_file():
        raise SystemExit(f"portrait 不存在: {portrait}")
    portrait_sha = sha256(portrait)
    if plan.get("enabled") is False:
        result = {
            "schema": "beeflow.qinghe.performance-receipt.v1",
            "status": "not_applicable",
            "plan": str(plan_path),
            "segments": [],
            "required_fields": list(REQUIRED),
            "reason": plan.get("reason", "数字人未启用"),
        }
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(target)
        return 0
    records = []
    for segment in segments:
        job = segment["job"]
        receipt_path = Path(args.worker_root) / job / "external-ltx-mlx-receipt.json"
        worker = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.is_file() else {}
        raw_sha = worker.get("output_sha256")
        audio_sha = worker.get("audio_sha256")
        records.append({
            "segment": segment.get("id", job),
            "job": job,
            "spoken": segment.get("spoken", ""),
            "audio_sha256": audio_sha,
            "portrait_sha256": portrait_sha,
            "raw_sha256": raw_sha,
            "trim_sha256": None,
            "frame_shift": None,
            "clause_offsets": None,
            "selected_moments": None,
            "jaw_lip": None,
            "confidence": None,
            "visual_note": None,
            "worker_receipt": str(receipt_path),
            "status": "pending_agent_review",
        })
    result = {
        "schema": "beeflow.qinghe.performance-receipt.v1",
        "status": "pending_agent_review",
        "plan": str(plan_path),
        "segments": records,
        "required_fields": list(REQUIRED),
    }
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

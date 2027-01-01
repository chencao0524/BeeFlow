#!/usr/bin/env python3
"""Bind an external TTS result to a Qinghe runtime.

The worker remains outside BeeFlow.  This small tool makes the handoff
auditable without copying a model environment into the project.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import wave
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_rows(path: Path) -> list[dict]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(value, list):
        return [row for row in value if isinstance(row, dict)]
    if isinstance(value, dict):
        for key in ("segments", "rows", "groups"):
            rows = value.get(key)
            if isinstance(rows, list):
                return [row if isinstance(row, dict) else {"text": str(row)} for row in rows]
    raise SystemExit(f"分段文件必须是数组或含 segments/rows/groups 的对象: {path}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True, help="当前 runtime/work/live/s<k>.wav")
    ap.add_argument("--segments", required=True, help="segments_v2.json 或分段数组")
    ap.add_argument("--output", required=True, help="runtime/source/voice_receipt.json")
    ap.add_argument("--voice-label", required=True)
    ap.add_argument("--provider", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--worker-receipt")
    args = ap.parse_args()

    audio = Path(args.audio).expanduser().resolve()
    segments_path = Path(args.segments).expanduser().resolve()
    if not audio.is_file():
        raise SystemExit(f"旁白音频不存在: {audio}")
    if not segments_path.is_file():
        raise SystemExit(f"分段文件不存在: {segments_path}")
    rows = load_rows(segments_path)
    if not rows:
        raise SystemExit("分段文件不能为空")
    try:
        with wave.open(str(audio), "rb") as wav:
            sample_rate = wav.getframerate()
            channels = wav.getnchannels()
            frames = wav.getnframes()
    except (wave.Error, EOFError) as exc:
        raise SystemExit(f"旁白必须是可读取的 WAV: {audio}: {exc}") from exc
    receipt = {
        "schema": "beeflow.qinghe.voice-receipt.v1",
        "status": "ready",
        "provider": args.provider,
        "model": args.model,
        "voice_label": args.voice_label,
        "audio": str(audio),
        "audio_sha256": sha256(audio),
        "sample_rate": sample_rate,
        "channels": channels,
        "frames": frames,
        "duration_s": round(frames / sample_rate, 6) if sample_rate else None,
        "segments_source": str(segments_path),
        "segments": rows,
    }
    if args.worker_receipt:
        worker = Path(args.worker_receipt).expanduser().resolve()
        if not worker.is_file():
            raise SystemExit(f"worker 回执不存在: {worker}")
        receipt["worker_receipt"] = str(worker)
        receipt["worker_receipt_sha256"] = sha256(worker)
    target = Path(args.output).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


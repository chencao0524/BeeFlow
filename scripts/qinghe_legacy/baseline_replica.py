#!/usr/bin/env python3
"""Build a read-only, hash-addressed replica of the historical Qinghe baseline.

The historical batch is evidence only.  This tool never writes into the baseline.
Small source and evidence files are copied into a new run directory.  Generated
media, caches and deliveries are represented by absolute source paths and SHA256
so the replica stays portable without silently duplicating several gigabytes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


COPY_SUFFIXES = {
    ".py", ".json", ".md", ".csv", ".txt", ".html", ".in", ".cc", ".c",
    ".h", ".hpp", ".js", ".css", ".plist", ".xml", ".yaml", ".yml",
}
SOURCE_ROOTS = ("docs", "artifacts/source", "artifacts/film-reviews", "artifacts/preflight")


def sha256(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            data = fh.read(chunk)
            if not data:
                return h.hexdigest()
            h.update(data)


def is_source_tree(rel: Path) -> bool:
    parts = rel.parts
    return "source" in parts and "artifacts" in parts and "runs" in parts


def copy_by_policy(rel: Path, path: Path) -> tuple[bool, str]:
    """Return (copy, role). Generated outputs are references by design."""
    if rel.name == "handoff.md":
        return True, "batch_handoff"
    s = rel.as_posix()
    if any(s == root or s.startswith(root + "/") for root in SOURCE_ROOTS):
        return True, "evidence_or_source"
    if is_source_tree(rel):
        if "__pycache__" in rel.parts:
            return False, "runtime_cache"
        return True, "runtime_source"
    if rel.parts and rel.parts[0] == "artifacts" and rel.parts[1:2] == ("runs",):
        return False, "generated_runtime_output"
    if rel.parts and rel.parts[0] == "artifacts" and rel.parts[1:2] == ("delivery",):
        return False, "delivery_artifact"
    if path.suffix.lower() in COPY_SUFFIXES:
        return True, "text_or_config"
    return False, "binary_or_unclassified"


def iter_files(root: Path) -> Iterable[Path]:
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            yield path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline", required=True, help="historical batch, never modified")
    ap.add_argument("--output", required=True, help="new replica run directory")
    ap.add_argument("--copy-media", action="store_true", help="copy referenced binaries too")
    args = ap.parse_args()

    baseline = Path(args.baseline).expanduser().resolve()
    output = Path(args.output).expanduser().resolve()
    if not baseline.is_dir():
        raise SystemExit(f"baseline 不存在: {baseline}")
    if output.exists() and any(output.iterdir()):
        raise SystemExit(f"输出目录非空，为避免覆盖请换新目录: {output}")
    output.mkdir(parents=True, exist_ok=True)
    copy_root = output / "baseline_copy"
    copy_root.mkdir()
    records: list[dict] = []
    copied = referenced = 0
    copied_bytes = referenced_bytes = 0
    for source in iter_files(baseline):
        rel = source.relative_to(baseline)
        digest = sha256(source)
        do_copy, role = copy_by_policy(rel, source)
        if args.copy_media and role in {"generated_runtime_output", "delivery_artifact", "binary_or_unclassified", "runtime_cache"}:
            do_copy = True
            role = role + "_copied"
        dest = None
        if do_copy:
            dest = copy_root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
            if sha256(dest) != digest:
                raise SystemExit(f"复制校验失败: {source}")
            copied += 1
            copied_bytes += source.stat().st_size
            mode = "copied"
        else:
            referenced += 1
            referenced_bytes += source.stat().st_size
            mode = "referenced"
        records.append({
            "source_path": str(source),
            "relative_path": rel.as_posix(),
            "destination_path": str(dest) if dest else None,
            "mode": mode,
            "role": role,
            "bytes": source.stat().st_size,
            "sha256": digest,
        })

    manifest = {
        "schema": "beeflow.qinghe-legacy-baseline-replica.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "baseline_root": str(baseline),
        "baseline_is_read_only": True,
        "output_root": str(output),
        "copy_policy": {
            "copied": "docs, source modules, source assets, QA and release evidence",
            "referenced": "generated media, audio, video, caches and delivery binaries",
            "sha256": "every baseline file is hashed, copied files are re-hashed after copy",
            "copy_media": bool(args.copy_media),
        },
        "counts": {
            "total": len(records), "copied": copied, "referenced": referenced,
            "copied_bytes": copied_bytes, "referenced_bytes": referenced_bytes,
        },
        "files": records,
    }
    (output / "file-inventory.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "baseline-root.txt").write_text(str(baseline) + "\n", encoding="utf-8")
    summary = {
        "baseline": str(baseline), "output": str(output), "files": len(records),
        "copied": copied, "referenced": referenced,
        "copied_bytes": copied_bytes, "referenced_bytes": referenced_bytes,
        "copy_media": bool(args.copy_media),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

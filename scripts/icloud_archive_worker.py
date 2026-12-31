#!/usr/bin/env python3
"""Host-side BeeFlow worker that moves staged artifacts into iCloud Drive.

The Codex sandbox cannot write ``~/Library/Mobile Documents``.  A host user
starts this worker in a normal terminal.  BeeFlow then places a second copy of
an artifact under ``workspace/.runtime/icloud-outbox``.  The worker waits for
the file to become stable, copies it to the matching path below
``BeeFlow归档``, verifies SHA-256, and only then removes the staged copy.

The original artifact in ``workspace/batches`` is never touched by this
worker.  A different-volume copy is used instead of ``shutil.move`` so a
failed iCloud write cannot delete the source.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INBOX = ROOT / "workspace/.runtime/icloud-outbox"
DEFAULT_ICLOUD = Path.home() / "Library/Mobile Documents/com~apple~CloudDocs"
DEFAULT_DESTINATION = "BeeFlow归档"
SKIP_SUFFIXES = {".part", ".partial", ".tmp", ".icloud-partial"}


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def relative_file(path: Path, inbox: Path) -> Path | None:
    """Return a safe relative file path, or None for files not ready to move."""
    try:
        relative = path.relative_to(inbox)
    except ValueError:
        return None
    if not relative.parts or any(part in {".", ".."} for part in relative.parts):
        return None
    if any(part.startswith(".") for part in relative.parts):
        return None
    if path.is_symlink() or not path.is_file():
        return None
    if path.suffix.lower() in SKIP_SUFFIXES:
        return None
    return relative


def staged_files(inbox: Path) -> list[Path]:
    if not inbox.exists():
        return []
    return sorted(
        path for path in inbox.rglob("*")
        if relative_file(path, inbox) is not None
    )


def copy_and_verify(source: Path, target: Path, *, remove_source: bool = True) -> dict[str, Any]:
    """Copy source to target, verify local bytes, then remove source if asked."""
    if source.is_symlink() or not source.is_file():
        raise ValueError("投递项不是普通文件: " + str(source))
    source_sha = digest(source)
    source_bytes = source.stat().st_size
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        raise ValueError("拒绝覆盖 iCloud 符号链接: " + str(target))
    if target.exists():
        if not target.is_file():
            raise ValueError("iCloud 目标不是普通文件: " + str(target))
        target_sha = digest(target)
        if target_sha != source_sha:
            raise FileExistsError("目标已存在且 SHA-256 不同，保留投递文件: " + str(target))
        if remove_source:
            source.unlink()
        return {
            "status": "already_present",
            "source": str(source),
            "target": str(target),
            "sha256": source_sha,
            "bytes": source_bytes,
            "source_removed": remove_source,
        }

    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=target.parent, prefix="." + target.name + ".", suffix=".part", delete=False
        ) as stream:
            temporary = Path(stream.name)
            with source.open("rb") as input_stream:
                shutil.copyfileobj(input_stream, stream, length=1024 * 1024)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        temporary = None
        target_sha = digest(target)
        if target_sha != source_sha:
            raise IOError("复制后 SHA-256 不匹配，保留投递文件: " + str(target))
        if remove_source:
            source.unlink()
        return {
            "status": "moved" if remove_source else "copied",
            "source": str(source),
            "target": str(target),
            "sha256": source_sha,
            "bytes": target.stat().st_size,
            "source_removed": remove_source,
        }
    finally:
        if temporary is not None:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass


class ArchiveWorker:
    def __init__(
        self,
        inbox: Path,
        icloud: Path,
        destination: str = DEFAULT_DESTINATION,
        *,
        settle_seconds: float = 2.0,
        remove_source: bool = True,
    ) -> None:
        self.inbox = inbox.expanduser().resolve()
        self.icloud = icloud.expanduser().resolve()
        self.destination = destination.strip("/")
        if not self.destination or Path(self.destination).is_absolute() or ".." in Path(self.destination).parts:
            raise ValueError("destination 必须是 iCloud 根目录下的相对目录")
        self.settle_seconds = max(0.0, settle_seconds)
        self.remove_source = remove_source
        self.observed: dict[Path, tuple[int, int, float]] = {}
        self.reported_errors: set[tuple[Path, int, int, str]] = set()
        self.state = self.inbox.parent / "icloud-archive-worker"
        self.log_path = self.state / "worker.log"

    @property
    def target_root(self) -> Path:
        return self.icloud / self.destination

    def prepare(self) -> None:
        if not self.icloud.is_dir():
            raise RuntimeError("iCloud Drive 目录不存在: " + str(self.icloud))
        self.inbox.mkdir(parents=True, exist_ok=True)
        self.state.mkdir(parents=True, exist_ok=True)
        self.target_root.mkdir(parents=True, exist_ok=True)
        if not os.access(self.target_root, os.W_OK):
            raise RuntimeError("iCloud 目标目录不可写: " + str(self.target_root))

    def log(self, event: dict[str, Any]) -> None:
        event = {"time": now(), **event}
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")

    def stable_candidates(self) -> list[Path]:
        current = time.monotonic()
        candidates: list[Path] = []
        seen: set[Path] = set()
        for path in staged_files(self.inbox):
            seen.add(path)
            stat = path.stat()
            signature = (stat.st_size, stat.st_mtime_ns)
            previous = self.observed.get(path)
            if previous is None or previous[:2] != signature:
                self.observed[path] = (*signature, current)
                continue
            if current - previous[2] >= self.settle_seconds:
                candidates.append(path)
        for path in set(self.observed) - seen:
            self.observed.pop(path, None)
        return candidates

    def process_once(self) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for source in self.stable_candidates():
            relative = relative_file(source, self.inbox)
            if relative is None:
                continue
            target = self.target_root / relative
            try:
                result = copy_and_verify(source, target, remove_source=self.remove_source)
            except Exception as exc:
                result = {
                    "status": "failed",
                    "source": str(source),
                    "target": str(target),
                    "error": str(exc),
                }
                stat = source.stat() if source.exists() else None
                key = (source, stat.st_size if stat else -1, stat.st_mtime_ns if stat else -1, str(exc))
                if key not in self.reported_errors:
                    self.reported_errors.add(key)
                    self.log(result)
            else:
                self.reported_errors = {item for item in self.reported_errors if item[0] != source}
                self.log(result)
            results.append(result)
        return results


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description="BeeFlow 宿主机 iCloud 归档 worker")
    value.add_argument("--root", type=Path, default=ROOT, help="BeeFlow 根目录")
    value.add_argument("--inbox", type=Path, help="投递目录，默认 workspace/.runtime/icloud-outbox")
    value.add_argument("--icloud", type=Path, default=DEFAULT_ICLOUD, help="iCloud Drive 根目录")
    value.add_argument("--destination", default=DEFAULT_DESTINATION, help="iCloud 根目录下的归档目录")
    value.add_argument("--poll", type=float, default=2.0, help="轮询秒数")
    value.add_argument("--settle-seconds", type=float, default=2.0, help="文件保持不变多久才处理")
    value.add_argument("--once", action="store_true", help="处理当前已稳定文件后退出")
    value.add_argument("--keep-source", action="store_true", help="复制并保留投递副本，不执行删除")
    return value


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    root = args.root.expanduser().resolve()
    inbox = (args.inbox or root / "workspace/.runtime/icloud-outbox").expanduser()
    if not inbox.is_absolute():
        inbox = root / inbox
    worker = ArchiveWorker(
        inbox,
        args.icloud,
        args.destination,
        settle_seconds=args.settle_seconds,
        remove_source=not args.keep_source,
    )
    worker.prepare()
    print(json.dumps({
        "worker": "icloud-archive",
        "inbox": str(worker.inbox),
        "icloud": str(worker.icloud),
        "destination": str(worker.target_root),
        "poll": args.poll,
        "settle_seconds": worker.settle_seconds,
        "move_after_sha256": worker.remove_source,
    }, ensure_ascii=False), flush=True)
    if args.once:
        # In one-shot mode, wait for a currently staged file to settle instead
        # of exiting after the first observation pass.
        while True:
            results = worker.process_once()
            for result in results:
                print(json.dumps(result, ensure_ascii=False), flush=True)
            if results:
                return 0 if all(item.get("status") != "failed" for item in results) else 1
            if not staged_files(worker.inbox):
                return 0
            time.sleep(max(0.2, min(args.poll, max(0.2, worker.settle_seconds))))
    while True:
        results = worker.process_once()
        for result in results:
            print(json.dumps(result, ensure_ascii=False), flush=True)
        time.sleep(max(0.2, args.poll))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError) as exc:
        raise SystemExit(str(exc))

#!/usr/bin/env python3
"""Optional, append-only execution log for BeeFlow CLI workflows."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "workspace"
RUNTIME = SPACE / ".runtime"
CONFIG = RUNTIME / "execution-log.json"
GLOBAL_LOG = RUNTIME / "execution.jsonl"
SAFE_KEY_RE = re.compile(r"(token|cookie|secret|password|authorization|credential|api[_-]?key|signature)", re.I)


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def _load_config() -> dict:
    if not CONFIG.is_file():
        # Debug mode is the project default.  Once the workflow is stable the
        # operator can explicitly run `execution-log off`.
        return {"enabled": True}
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"enabled": True}
    return data if isinstance(data, dict) else {"enabled": True}


def _write_config(data: dict) -> None:
    RUNTIME.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def enabled(batch_id: str | None = None) -> bool:
    raw = os.environ.get("BEEFLOW_EXECUTION_LOG")
    if raw is not None:
        return raw.casefold() in {"1", "true", "yes", "on", "开启", "开"}
    cfg = _load_config()
    if not cfg.get("enabled", False):
        return False
    configured_batch = cfg.get("batch_id")
    return not configured_batch or configured_batch == batch_id


def _safe(value):
    if isinstance(value, dict):
        return {str(k): _safe(v) for k, v in value.items() if not SAFE_KEY_RE.search(str(k))}
    if isinstance(value, (list, tuple)):
        return [_safe(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, str) and SAFE_KEY_RE.search(value[:80]):
        return "[REDACTED]"
    return value


def batch_id_from_path(path: str | Path | None) -> str | None:
    if path is None:
        return None
    try:
        value = str(path)
    except Exception:
        return None
    marker = "/workspace/batches/"
    if marker in value:
        tail = value.split(marker, 1)[1]
        return tail.split("/", 1)[0] or None
    if value.startswith("workspace/batches/"):
        return value.split("/", 2)[2].split("/", 1)[0] or None
    return None


def _target(batch_id: str | None) -> Path:
    if batch_id:
        path = SPACE / "batches" / batch_id / "logs" / "execution.jsonl"
    else:
        path = GLOBAL_LOG
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def log_event(*, action: str, status: str, message: str = "", batch_id: str | None = None,
              stage: str | None = None, command: str | None = None,
              details: dict | None = None, force: bool = False) -> Path | None:
    if not force and not enabled(batch_id):
        return None
    event = {
        "schema": "beeflow.execution-event/1",
        "event_id": str(uuid.uuid4()),
        "at": _now(),
        "batch_id": batch_id,
        "stage": stage,
        "action": action,
        "status": status,
        "message": message,
    }
    if command:
        event["command"] = command
    if details:
        event["details"] = _safe(details)
    path = _target(batch_id)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")
    label = f"[{stage}] " if stage else ""
    print(f"[BeeFlow执行日志] {event['at']} {label}{action} -> {status} {message}".rstrip(), file=sys.stderr)
    return path


def configure(on: bool, batch_id: str | None = None) -> dict:
    data = _load_config()
    data.update({"enabled": bool(on), "updated_at": _now()})
    if batch_id:
        data["batch_id"] = batch_id
    else:
        data.pop("batch_id", None)
    _write_config(data)
    return data


def read_events(batch_id: str | None = None, last: int | None = None) -> list[dict]:
    path = _target(batch_id)
    if not path.is_file():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            events.append(item)
    return events[-last:] if last and last > 0 else events


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="./beeflow execution-log")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("on", "off"):
        p = sub.add_parser(name)
        p.add_argument("--batch", help="只记录指定批次，省略则记录所有批次")
    p = sub.add_parser("status")
    p = sub.add_parser("show")
    p.add_argument("--batch")
    p.add_argument("--last", type=int, default=100)
    p.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.cmd == "on":
        data = configure(True, args.batch)
        print(json.dumps({"enabled": True, "batch_id": data.get("batch_id"), "config": str(CONFIG)}, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "off":
        data = configure(False)
        print(json.dumps({"enabled": False, "config": str(CONFIG)}, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "status":
        data = _load_config()
        print(json.dumps({"enabled": bool(data.get("enabled")), "batch_id": data.get("batch_id"), "config": str(CONFIG)}, ensure_ascii=False, indent=2))
        return 0
    events = read_events(args.batch, args.last)
    if args.json:
        print(json.dumps(events, ensure_ascii=False, indent=2))
    else:
        for event in events:
            stage = f"[{event.get('stage')}] " if event.get("stage") else ""
            print(f"{event.get('at','')} {stage}{event.get('action','')} -> {event.get('status','')} {event.get('message','')}".rstrip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Read-only method registry and batch method lock for BeeFlow.

The registry deliberately contains no model credentials or host-specific paths.
It freezes the selected method/profile references and their hashes in a batch so
that a later method revision cannot silently change an existing run.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
METHODS = ROOT / "workspace" / "docs" / "methods"
CATALOG = METHODS / "catalog.json"


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise SystemExit(f"文件不存在: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"JSON 无效: {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise SystemExit(f"JSON 顶层必须是对象: {path}")
    return value


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def catalog() -> dict[str, Any]:
    return load_json(CATALOG)


def method_rows() -> list[dict[str, Any]]:
    rows = catalog().get("methods", [])
    if not isinstance(rows, list):
        raise SystemExit("catalog.json 的 methods 必须是数组")
    return [x for x in rows if isinstance(x, dict)]


def profile_rows() -> list[dict[str, Any]]:
    rows = catalog().get("profiles", [])
    if not isinstance(rows, list):
        raise SystemExit("catalog.json 的 profiles 必须是数组")
    return [x for x in rows if isinstance(x, dict)]


def find_method(method_id: str) -> tuple[dict[str, Any], Path]:
    for row in method_rows():
        if row.get("method_id") == method_id:
            path = METHODS / str(row.get("path", ""))
            return load_json(path), path
    raise SystemExit(f"未登记方法: {method_id}")


def find_profile(profile_id: str) -> tuple[dict[str, Any], Path]:
    for row in profile_rows():
        if row.get("profile_id") == profile_id:
            path = METHODS / str(row.get("path", ""))
            return load_json(path), path
    raise SystemExit(f"未登记配置: {profile_id}")


def check_method(method_id: str) -> list[str]:
    errors: list[str] = []
    try:
        data, path = find_method(method_id)
    except SystemExit as exc:
        return [str(exc)]
    required = ("schema", "method_id", "version", "status", "title", "workflow", "hard_gates")
    for key in required:
        if not data.get(key):
            errors.append(f"{path}: 缺少 {key}")
    if data.get("method_id") != method_id:
        errors.append(f"{path}: method_id 与目录不一致")
    for key in ("workflow", "hard_gates"):
        ref = path.parent / str(data.get(key, ""))
        if not ref.is_file():
            errors.append(f"{path}: 引用文件不存在 {ref}")
    implementation = data.get("implementation")
    if implementation:
        ref = path.parent / str(implementation)
        if not ref.is_file():
            errors.append(f"{path}: implementation 不存在 {ref}")
    entrypoint = data.get("entrypoint")
    if entrypoint:
        ref = ROOT / str(entrypoint)
        if not ref.is_file():
            errors.append(f"{path}: entrypoint 不存在 {ref}")
    engine_dir = data.get("engine_dir")
    if engine_dir:
        ref = ROOT / str(engine_dir)
        if not ref.is_dir():
            errors.append(f"{path}: engine_dir 不存在 {ref}")
    for source in data.get("source_method", []):
        ref = ROOT / str(source)
        if not ref.is_file():
            errors.append(f"{path}: source_method 不存在 {ref}")
    for tool in data.get("project_tools", []):
        ref = ROOT / str(tool)
        if not ref.is_file():
            errors.append(f"{path}: project_tools 不存在 {ref}")
    row = next((x for x in method_rows() if x.get("method_id") == method_id), {})
    if row.get("version") != data.get("version"):
        errors.append(f"{path}: catalog 版本 {row.get('version')} != method 版本 {data.get('version')}")
    return errors


def check_profile(profile_id: str) -> list[str]:
    errors: list[str] = []
    try:
        data, path = find_profile(profile_id)
    except SystemExit as exc:
        return [str(exc)]
    for key in ("schema", "profile_id", "status", "method_ids"):
        if not data.get(key):
            errors.append(f"{path}: 缺少 {key}")
    if data.get("profile_id") != profile_id:
        errors.append(f"{path}: profile_id 与目录不一致")
    ids = data.get("method_ids")
    if not isinstance(ids, list) or not ids:
        errors.append(f"{path}: method_ids 必须是非空数组")
    else:
        for method_id in ids:
            errors.extend(check_method(str(method_id)))
    return errors


def cmd_list(_: argparse.Namespace) -> int:
    out = {"methods": method_rows(), "profiles": profile_rows()}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    if args.kind == "method":
        data, _ = find_method(args.id)
    else:
        data, _ = find_profile(args.id)
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    errors = check_method(args.id) if args.kind == "method" else check_profile(args.id)
    if errors:
        print(json.dumps({"ok": False, "id": args.id, "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({"ok": True, "id": args.id}, ensure_ascii=False, indent=2))
    return 0


def cmd_lock(args: argparse.Namespace) -> int:
    profile, profile_path = find_profile(args.profile)
    errors = check_profile(args.profile)
    if errors:
        raise SystemExit("配置校验失败:\n" + "\n".join(errors))
    batch = (ROOT / "workspace" / "batches" / args.batch).resolve()
    if not batch.is_dir() or batch.parent != (ROOT / "workspace" / "batches").resolve():
        raise SystemExit(f"批次不存在或路径不在 workspace/batches 下: {args.batch}")
    method_entries = []
    for method_id in profile["method_ids"]:
        method, path = find_method(str(method_id))
        method_entries.append({
            "method_id": method["method_id"],
            "version": method["version"],
            "status": method["status"],
            "path": str(path.relative_to(ROOT)),
            "sha256": sha256(path),
        })
    lock = {
        "schema": "beeflow.method-lock.v1",
        "locked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "batch_id": args.batch,
        "profile_id": profile["profile_id"],
        "profile_version": profile.get("version", "1.0.0"),
        "profile_path": str(profile_path.relative_to(ROOT)),
        "profile_sha256": sha256(profile_path),
        "catalog_path": str(CATALOG.relative_to(ROOT)),
        "catalog_sha256": sha256(CATALOG),
        "method_ids": profile["method_ids"],
        "methods": method_entries,
        "selection_reason": args.reason or profile.get("purpose", ""),
    }
    target = batch / "docs" / "method-lock.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="method-lock.", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(lock, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(temp_name, target)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
    print(json.dumps({"ok": True, "lock": display_path(target), "profile_id": args.profile}, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="./beeflow method")
    sub = p.add_subparsers(dest="command", required=True)
    q = sub.add_parser("list", help="列出方法和 profile")
    q.set_defaults(func=cmd_list)
    for command, func in (("show", cmd_show), ("check", cmd_check)):
        q = sub.add_parser(command)
        q.add_argument("kind", choices=("method", "profile"))
        q.add_argument("id")
        q.set_defaults(func=func)
    q = sub.add_parser("lock", help="将 profile 和方法版本锁入批次")
    q.add_argument("--profile", required=True)
    q.add_argument("--batch", required=True)
    q.add_argument("--reason", default="")
    q.set_defaults(func=cmd_lock)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

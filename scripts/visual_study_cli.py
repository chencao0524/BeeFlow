#!/usr/bin/env python3
"""Record and check the v2 visual-reference study contract."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from execution_log import log_event

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "workspace"
CHECKER = SPACE / "docs/film-library/visual-reference-study/scripts/check.py"


def batch_path(name: str) -> Path:
    path = SPACE / "batches" / name
    if not path.is_dir():
        raise SystemExit("批次不存在 " + name)
    return path


def study_path(batch: Path) -> Path:
    path = batch / "docs/视觉研究.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def load(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit("缺视觉研究记录，请先执行 init")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit("视觉研究记录必须是 JSON 对象")
    return data


def save(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def init(args: argparse.Namespace) -> int:
    batch = batch_path(args.batch)
    path = study_path(batch)
    if path.exists():
        data = load(path)
    else:
        data = {
            "reference_contract": 2,
            "platform": args.platform or "",
            "time": now(),
            "scope": args.scope or "",
            "requested_references": [],
            "searches": [],
            "materials": [],
            "types": [],
            "rows": [],
            "tested": False,
        }
    for url in args.reference_url:
        if url not in data.setdefault("requested_references", []):
            data["requested_references"].append(url)
    if args.platform:
        data["platform"] = args.platform
    if args.scope:
        data["scope"] = args.scope
    data["reference_contract"] = 2
    save(path, data)
    print(path)
    return 0


def add_search(args: argparse.Namespace) -> int:
    batch = batch_path(args.batch)
    path = study_path(batch)
    data = load(path)
    searches = data.setdefault("searches", [])
    if any(row.get("id") == args.id for row in searches if isinstance(row, dict)):
        raise SystemExit("search id 已存在 " + args.id)
    searches.append({
        "id": args.id,
        "platform": args.platform,
        "query": args.query,
        "url": args.url,
        "captured_at": args.captured_at or now(),
        "status": "observed",
        "results": [{"url": url} for url in args.result],
        "note": args.note or "",
    })
    save(path, data)
    print(path)
    return 0


def add_material(args: argparse.Namespace) -> int:
    batch = batch_path(args.batch)
    path = study_path(batch)
    data = load(path)
    materials = data.setdefault("materials", [])
    if any(row.get("id") == args.id for row in materials if isinstance(row, dict)):
        raise SystemExit("material id 已存在 " + args.id)
    materials.append({
        "id": args.id,
        "kind": args.kind,
        "path_or_url": args.path_or_url,
        "license_status": args.license_status,
        "usage": args.usage,
        "status": args.status,
        "note": args.note or "",
    })
    save(path, data)
    print(path)
    return 0


def add_row(args: argparse.Namespace) -> int:
    batch = batch_path(args.batch)
    path = study_path(batch)
    data = load(path)
    row = json.loads(Path(args.row_json).expanduser().read_text(encoding="utf-8"))
    if not isinstance(row, dict):
        raise SystemExit("--row-json 必须是 JSON 对象")
    row["video_id"] = args.video
    data.setdefault("rows", []).append(row)
    if row.get("type") and row["type"] not in data.setdefault("types", []):
        data["types"].append(row["type"])
    save(path, data)
    print(path)
    return 0


def check(args: argparse.Namespace) -> int:
    path = study_path(batch_path(args.batch))
    result = subprocess.run([sys.executable, str(CHECKER), str(path), "--tested"], cwd=ROOT, text=True, capture_output=True)
    print((result.stdout or result.stderr).strip())
    return result.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="./beeflow visual-study")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init", help="建立 v2 研究记录并登记用户提供的参考链接")
    p.add_argument("batch"); p.add_argument("--platform", default=""); p.add_argument("--scope", default="")
    p.add_argument("--reference-url", action="append", default=[])
    p.set_defaults(func=init)
    p = sub.add_parser("add-search", help="登记一次实际平台检索和候选作品")
    p.add_argument("batch"); p.add_argument("--id", required=True); p.add_argument("--platform", required=True)
    p.add_argument("--query", required=True); p.add_argument("--url", required=True); p.add_argument("--result", action="append", required=True)
    p.add_argument("--captured-at"); p.add_argument("--note"); p.set_defaults(func=add_search)
    p = sub.add_parser("add-material", help="登记外部或自制素材、许可和用途")
    p.add_argument("batch"); p.add_argument("--id", required=True); p.add_argument("--kind", required=True)
    p.add_argument("--path-or-url", required=True); p.add_argument("--license-status", required=True)
    p.add_argument("--usage", required=True); p.add_argument("--status", choices=("candidate", "adopted", "rejected"), default="candidate"); p.add_argument("--note")
    p.set_defaults(func=add_material)
    p = sub.add_parser("add-row", help="登记一类视觉体验与本片镜头绑定")
    p.add_argument("batch"); p.add_argument("--video", required=True); p.add_argument("--row-json", required=True); p.set_defaults(func=add_row)
    p = sub.add_parser("check", help="按 v2 硬门禁检查")
    p.add_argument("batch"); p.set_defaults(func=check)
    args = parser.parse_args(argv)
    result = args.func(args)
    log_event(
        batch_id=getattr(args, "batch", None),
        stage="visual_study",
        action=f"visual_study_{args.cmd}",
        status="pass" if result == 0 else "fail",
        message=f"视觉研究命令 {args.cmd} 完成",
    )
    return result


if __name__ == "__main__":
    raise SystemExit(main())

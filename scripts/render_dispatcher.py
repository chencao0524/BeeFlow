#!/usr/bin/env python3
"""Single render entrypoint for Agent-approved production decisions."""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "workspace"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def batch_path(name: str) -> Path:
    if not name or "/" in name or "\\" in name or ".." in name:
        raise ValueError("批次名必须是单层目录")
    path = SPACE / "batches" / name
    if not path.is_dir():
        raise ValueError("批次不存在 " + name)
    return path


def decision_for(batch: Path, video: str) -> tuple[dict, Path]:
    path = batch / "docs/videos" / video / "agent_decision.json"
    if not path.is_file():
        raise ValueError(f"{video} 缺 agent_decision.json，不能渲染")
    data = load(path)
    if data.get("status") not in ("approved", "adopted", "pass"):
        raise ValueError(f"{video} Agent 决定尚未批准")
    if data.get("runtime_bound") is not True:
        raise ValueError(f"{video} Agent 决定未 runtime-bound")
    for key in ("method_profile", "shot_bindings"):
        if not data.get(key):
            raise ValueError(f"{video} agent_decision 缺少 {key}")
    return data, path


def render(batch_name: str, video: str) -> int:
    batch = batch_path(batch_name)
    plan_path = batch / "docs/videos" / video / "production_plan.json"
    if not plan_path.is_file():
        raise ValueError(f"{video} 缺 production_plan.json")
    plan = load(plan_path)
    contract = int(load(batch / "docs/film/pipeline.json").get("production_contract", 1)) if (batch / "docs/film/pipeline.json").is_file() else 1
    # New production contracts always require Agent runtime binding. Legacy
    # batches remain readable until they are explicitly migrated.
    if contract >= 3 or plan.get("method_profile"):
        decision, _ = decision_for(batch, video)
        profile = str(decision.get("method_profile") or plan.get("method_profile") or "")
        if profile.startswith("qinghe-"):
            renderer = ROOT / "scripts/render_qinghe_hot_rebuild_v3.py"
        else:
            raise ValueError(f"没有为方法 profile 注册渲染器 {profile}")
    else:
        renderer = ROOT / "scripts/render_hot_batch.py"
    command = [sys.executable, str(renderer), batch_name, "--video", video]
    print("RUN  " + " ".join(command))
    return subprocess.call(command, cwd=ROOT)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="./beeflow render-dispatch")
    p.add_argument("batch")
    p.add_argument("--video", required=True)
    args = p.parse_args(argv)
    try:
        return render(args.batch, args.video)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("FAIL  " + str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

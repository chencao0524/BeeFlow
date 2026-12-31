#!/usr/bin/env python3
"""Agent-facing control protocol for BeeFlow.

This module does not call a model.  The active Codex, agy or Claude session is
 the Agent and uses these commands to read state, register decisions/reviews,
and request deterministic program work.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "workspace"
sys.path.insert(0, str(ROOT / "scripts"))

from execution_dashboard import snapshot  # noqa: E402
from execution_log import log_event  # noqa: E402
from production_pipeline import (  # noqa: E402
    get_batch,
    get_ids,
    latest_failure,
    latest_pass,
    write_retry_context,
)

AGENT_STAGES = {
    "topic_evidence": "Agent 研究热榜并登记证据",
    "creative": "Agent 形成创意卡和 Five-S",
    "visual_study": "Agent 完成参考片研究和素材试验",
    "script": "Agent 生成逐镜脚本",
    "preflight": "Agent 完成制作前整体检查",
    "audio_review": "Agent 独听旁白并登记复核",
    "pilot": "Agent 看试拍、独听并登记试拍结论",
    "technical_qa": "Agent 使用视频和音频理解完成技术审片",
    "creative_qa": "Agent 完成技术返修后的创意回归",
}


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def safe_video(value: str) -> str:
    if not value or "/" in value or "\\" in value or ".." in value:
        raise ValueError("video 必须是单层 ID")
    return value


def relative_or_absolute(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def first_action(batch_name: str, video: str | None) -> dict:
    data = snapshot(batch_name)
    videos = data.get("videos", [])
    if video:
        videos = [item for item in videos if item.get("id") == safe_video(video)]
    actions = []
    for item in videos:
        vid = item["id"]
        stage_rows = item.get("stages", [])
        first = next((row for row in stage_rows if row.get("status") not in ("pass", "通过", "accept")), None)
        if not first:
            actions.append({"video_id": vid, "stage": "done", "owner": "program", "action": "全部阶段已通过"})
            continue
        stage = first["stage"]
        rec = first.get("receipt") or {}
        if stage in AGENT_STAGES:
            owner = "agent"
            action = AGENT_STAGES[stage]
            artifact = f"workspace/batches/{batch_name}/docs/videos/{vid}/agent_reviews/{stage}.json"
            if stage == "script":
                artifact = f"workspace/batches/{batch_name}/docs/film/scripts.json"
            elif stage == "creative":
                artifact = f"workspace/batches/{batch_name}/docs/videos/{vid}/creative.json"
            elif stage == "visual_study":
                artifact = f"workspace/batches/{batch_name}/docs/视觉研究.json"
            elif stage == "preflight":
                artifact = f"workspace/batches/{batch_name}/docs/film/preflight.json"
            elif stage == "pilot":
                artifact = f"workspace/batches/{batch_name}/docs/film/pilot.json"
            if stage in {"script", "creative", "visual_study", "preflight"}:
                next_cli = f"./beeflow pipeline check {batch_name} {stage} --video {vid}"
            else:
                next_cli = f"./beeflow agent-run review {batch_name} --video {vid} --stage {stage} --file <Agent证据文件>"
        else:
            owner = "program"
            action = "调用确定性 CLI 完成该阶段"
            artifact = rec.get("receipt") or ""
            next_cli = f"./beeflow pipeline check {batch_name} {stage} --video {vid}"
        actions.append({
            "video_id": vid,
            "stage": stage,
            "owner": owner,
            "action": action,
            "required_artifact": artifact,
            "next_cli": next_cli,
            "blocked_by": first.get("blocked_by"),
            "raw_status": first.get("raw_status", first.get("status")),
        })
    return {"schema": "beeflow.agent-action/1", "batch_id": batch_name, "generated_at": now(), "actions": actions}


def cmd_next(batch_name: str, video: str | None) -> int:
    print(json.dumps(first_action(batch_name, video), ensure_ascii=False, indent=2))
    return 0


def copy_agent_artifact(batch_name: str, video: str, stage: str, source: str) -> Path:
    batch = get_batch(batch_name)
    video = safe_video(video)
    src = Path(source).expanduser()
    if not src.is_absolute():
        src = (Path.cwd() / src).resolve()
    if not src.is_file():
        raise ValueError("Agent 证据文件不存在 " + str(src))
    if stage == "decision":
        dest = batch / "docs/videos" / video / "agent_decision.json"
        data = json.loads(src.read_text(encoding="utf-8"))
        if data.get("status") not in ("approved", "adopted", "pass"):
            raise ValueError("agent_decision.status 必须是 approved")
        if data.get("runtime_bound") is not True:
            raise ValueError("agent_decision.runtime_bound 必须是 true")
        for key in ("method_profile", "shot_bindings", "host_segments"):
            if key not in data or (key != "host_segments" and not data.get(key)):
                raise ValueError("agent_decision 缺少 " + key)
    else:
        dest = batch / "docs/videos" / video / "agent_reviews" / f"{stage}.json"
        data = json.loads(src.read_text(encoding="utf-8"))
        if data.get("status", data.get("result")) not in ("pass", "通过", "accept"):
            raise ValueError(f"{stage} Agent 回执必须是通过状态")
        data.setdefault("review_type", "agent_review")
        data.setdefault("reviewed_at", now())
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Review metadata is normalized into the batch copy so the deterministic
    # gate can require an explicit Agent review type and timestamp. The source
    # file remains untouched as the Agent's original evidence.
    if stage != "decision":
        dest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        shutil.copy2(src, dest)
    log_event(batch_id=batch_name, stage=stage, action="agent_artifact", status="pass", message=f"{video} Agent {stage} 回执已登记", details={"video_id": video, "artifact": relative_or_absolute(dest), "source": relative_or_absolute(src)})
    return dest


def cmd_retry(batch_name: str, video: str, stage: str) -> int:
    batch = get_batch(batch_name)
    vid = safe_video(video)
    failed = latest_failure(batch, vid, stage)
    path = write_retry_context(batch, vid, stage)
    if not failed or not path:
        print(json.dumps({"schema": "beeflow.retry-context/1", "status": "none", "video_id": vid, "stage": stage, "message": "没有可重试的失败回执"}, ensure_ascii=False, indent=2))
        return 0
    print(json.dumps({"schema": "beeflow.retry-context/1", "status": "created", "path": relative_or_absolute(path), "feedback": failed[1].get("feedback") or failed[1].get("details", {}).get("error", "")}, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="./beeflow agent-run")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("next", "status"):
        q = sub.add_parser(name)
        q.add_argument("batch")
        q.add_argument("--video")
    q = sub.add_parser("decision")
    q.add_argument("batch")
    q.add_argument("--video", required=True)
    q.add_argument("--file", required=True)
    q = sub.add_parser("review")
    q.add_argument("batch")
    q.add_argument("--video", required=True)
    q.add_argument("--stage", choices=tuple(sorted(set(AGENT_STAGES) - {"script", "creative", "visual_study", "preflight"})), required=True)
    q.add_argument("--file", required=True)
    q = sub.add_parser("retry")
    q.add_argument("batch")
    q.add_argument("--video", required=True)
    q.add_argument("--stage", required=True)
    args = p.parse_args(argv)
    try:
        if args.cmd in ("next", "status"):
            return cmd_next(args.batch, args.video)
        if args.cmd == "decision":
            dest = copy_agent_artifact(args.batch, args.video, "decision", args.file)
            print(json.dumps({"status": "pass", "artifact": relative_or_absolute(dest)}, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "review":
            dest = copy_agent_artifact(args.batch, args.video, args.stage, args.file)
            print(json.dumps({"status": "pass", "artifact": relative_or_absolute(dest)}, ensure_ascii=False, indent=2))
            return 0
        return cmd_retry(args.batch, args.video, args.stage)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("FAIL  " + str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

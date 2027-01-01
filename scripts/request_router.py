#!/usr/bin/env python3
"""High-level natural-language request router for BeeFlow.

The router decides which deterministic CLI capabilities are needed.  It does
not make editorial decisions and it never publishes without an explicit
release authorization flag.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "workspace"
sys.path.insert(0, str(ROOT / "scripts"))
from topic_intent import compile_intent, persist
from execution_log import log_event


def _has(text: str, *words: str) -> bool:
    lowered = text.casefold()
    return any(word.casefold() in lowered for word in words)


def detect_capabilities(text: str, intent: dict, batch: str | None) -> list[dict]:
    hot = _has(text, "热点", "热榜", "热搜", "榜单", "趋势")
    select = _has(text, "选题", "筛选", "挑选", "挑几个", "适合")
    produce = _has(text, "制作", "做", "生成", "出片", "视频", "课件", "PPT", "说课")
    reference = bool(intent.get("reference_urls")) or _has(text, "参考片", "参考视频", "仿照", "照着", "同类作品")
    if produce and not _has(text, "不用参考", "不需要参考", "跳过参考"):
        # New creation flows always study at least one comparable visual
        # experience.  A supplied URL is an additional required item.
        reference = True
    qa = _has(text, "审片", "审查", "质检", "验收", "检查成片", "技术检查")
    publish = _has(text, "发布", "投稿", "定时", "上传", "发到抖音", "发到视频号")
    status = _has(text, "进度", "状态", "做到哪", "卡住")
    if hot and (produce or select):
        select = True
    if hot:
        fetch = {"name": "topic_fetch", "owner": "cli", "status": "ready", "reason": "抓取平台原始热榜"}
        fetch["command"] = f"./beeflow topic-run fetch --source {intent['source']} --days {intent['range_days']} --out <批次>/artifacts/source/raw-hot-board.json"
        fetch["transport"] = "web.run"
        fetch["follow_up"] = "Agent 用 web.run 执行请求文件后，运行 topic-run import-web 回写标准快照"
    else:
        fetch = None
    capabilities: list[dict] = []
    if fetch:
        capabilities.append(fetch)
    if select:
        capabilities.append({"name": "topic_select", "owner": "agent", "status": "needs_model", "reason": "模型依据热度、适配度、可理解性和风险筛选候选", "input": "raw-hot-board.json", "output": "模型筛选结果.json"})
    if reference:
        capabilities.append({"name": "visual_reference_study", "owner": "agent+cli", "status": "needs_evidence", "reason": "先核用户链接，再主动搜索同类作品和素材", "command": "./beeflow visual-study init/add-search/add-material/add-row/check"})
    if produce:
        name = "lecture_produce" if intent.get("kind") == "lecture" or _has(text, "课件", "PPT", "说课") else "video_produce"
        capabilities.append({"name": name, "owner": "cli+agent", "status": "blocked_until_inputs", "reason": "按固定阶段逐条推进", "command": f"./beeflow pipeline advance {batch or '<批次ID>'} [--video video-01]"})
    if qa:
        capabilities.append({"name": "technical_qa", "owner": "cli+agent", "status": "blocked_until_render", "reason": "机器检查加实际逐帧、独听和合看证据", "command": f"./beeflow pipeline check {batch or '<批次ID>'} technical_qa"})
        capabilities.append({"name": "creative_qa", "owner": "cli+agent", "status": "blocked_until_technical_qa", "reason": "技术修复后回到创意目标复核", "command": f"./beeflow pipeline check {batch or '<批次ID>'} creative_qa"})
    if publish:
        capabilities.append({"name": "publish", "owner": "external_platform", "status": "requires_explicit_authorization", "reason": "准备和提交可以程序化，发布动作必须有明确授权并回读平台状态", "command": "./beeflow publish ..."})
    if status:
        capabilities.append({"name": "status", "owner": "cli", "status": "ready" if batch else "needs_batch", "command": f"./beeflow pipeline status {batch or '<批次ID>'}"})
    if not capabilities:
        capabilities.append({"name": "manual_clarification", "owner": "agent", "status": "needs_clarification", "reason": "没有识别到热点、参考、制作、审片或发布能力"})
    return capabilities


def build_plan(text: str, *, batch: str | None = None, source: str | None = None, days: int | None = None, count: int | None = None) -> dict:
    intent = compile_intent(text, source=source, days=days, count=count, batch=batch)
    chosen_batch = batch or intent["batch"]
    capabilities = detect_capabilities(text, intent, chosen_batch)
    intent["batch"] = chosen_batch
    return {
        "schema": "beeflow.request-plan/1",
        "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "raw_text": text,
        "batch": chosen_batch,
        "intent": intent,
        "capabilities": capabilities,
        "execution_policy": {
            "deterministic_cli_first": True,
            "agent_is_orchestrator": True,
            "model_makes_editorial_decisions": True,
            "agent_reads_every_receipt": True,
            "program_must_not_make_editorial_decisions": True,
            "program_must_not_auto_advance_without_agent_artifact": True,
            "publish_requires_explicit_authorization": True,
        },
    }


def persist_plan(plan: dict) -> Path:
    batch = SPACE / "batches" / plan["batch"]
    (batch / "docs").mkdir(parents=True, exist_ok=True)
    path = batch / "docs/request-plan.json"
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Also keep the lower-level request intent used by topic and pipeline.
    persist(plan["intent"])
    return path


def execute(plan: dict) -> dict:
    result = {"executed": [], "failed": []}
    intent = plan["intent"]
    batch = plan["batch"]
    log_event(batch_id=batch, action="request_start", status="started", message="开始执行自然语言请求", details={"raw_text": plan.get("raw_text", ""), "capabilities": [x.get("name") for x in plan.get("capabilities", [])]})
    for capability in plan["capabilities"]:
        name = capability["name"]
        if name in ("topic_select", "technical_qa", "creative_qa", "publish"):
            capability["status"] = "waiting_for_agent_or_authorization"
            break
        if name == "topic_fetch":
            out = SPACE / "batches" / batch / "artifacts/source/raw-hot-board.json"
            command = [str(ROOT / "beeflow"), "topic-run", "fetch", "--source", intent["source"], "--days", str(intent["range_days"]), "--out", str(out)]
        elif name in ("video_produce", "lecture_produce"):
            mode = "single"
            command = [str(ROOT / "beeflow"), "pipeline", "init", batch, "--mode", mode, "--title", "课件视频请求" if name == "lecture_produce" else "视频制作请求", "--topic", intent.get("raw_text", "")]
        elif name == "visual_reference_study":
            pipeline_path = SPACE / "batches" / batch / "docs/film/pipeline.json"
            if not pipeline_path.is_file():
                init_mode = "reference" if intent.get("kind") == "reference" else "single"
                init_command = [str(ROOT / "beeflow"), "pipeline", "init", batch, "--mode", init_mode]
                init_code = subprocess.call(init_command, cwd=ROOT)
                init_item = {"name": "pipeline_scaffold", "command": " ".join(init_command), "exit_code": init_code}
                (result["executed"] if init_code == 0 else result["failed"]).append(init_item)
                if init_code != 0:
                    break
            command = [str(ROOT / "beeflow"), "visual-study", "init", batch, "--platform", intent["source"]]
            for url in intent.get("reference_urls", []):
                command += ["--reference-url", url]
        elif name == "status" and batch:
            command = [str(ROOT / "beeflow"), "pipeline", "status", batch]
        else:
            capability["status"] = "waiting_for_previous_stage"
            break
        code = subprocess.call(command, cwd=ROOT)
        item = {"name": name, "command": " ".join(command), "exit_code": code}
        log_event(batch_id=batch, action="capability", status="pass" if code == 0 else "pending" if name == "topic_fetch" and code == 2 else "fail", message=f"能力 {name} 执行完成", command=" ".join(command), details={"exit_code": code})
        if name == "topic_fetch" and code == 2:
            snapshot_status = None
            try:
                snapshot_status = json.loads((SPACE / "batches" / batch / "artifacts/source/raw-hot-board.json").read_text(encoding="utf-8")).get("status")
            except (OSError, json.JSONDecodeError):
                pass
            if snapshot_status == "needs_web_run":
                item["status"] = "awaiting_web_run"
                result["executed"].append(item)
                capability["status"] = "waiting_for_web_run"
                break
        (result["executed"] if code == 0 else result["failed"]).append(item)
        if code != 0:
            # Do not execute later deterministic steps after a failed input
            # stage.  The plan remains on disk for diagnosis and retry.
            break
        if name == "visual_reference_study":
            capability["status"] = "waiting_for_agent_evidence"
            break
    log_event(batch_id=batch, action="request_end", status="pending" if not result["failed"] else "fail", message="自然语言请求执行到当前门禁", details={"executed": result["executed"], "failed": result["failed"]})
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="./beeflow request")
    parser.add_argument("--text", required=True, help="用户自然语言请求")
    parser.add_argument("--batch")
    parser.add_argument("--source")
    parser.add_argument("--days", type=int)
    parser.add_argument("--count", type=int)
    parser.add_argument("--execute", action="store_true", help="执行可确定的 CLI 步骤，模型判断和发布仍保留门禁")
    args = parser.parse_args(argv)
    plan = build_plan(args.text, batch=args.batch, source=args.source, days=args.days, count=args.count)
    path = persist_plan(plan)
    result = {"plan_path": str(path), "plan": plan}
    if args.execute:
        result["execution"] = execute(plan)
        executed_names = {row["name"] for row in result["execution"]["executed"]}
        awaiting_names = {row["name"] for row in result["execution"]["executed"] if row.get("status") == "awaiting_web_run"}
        failed_names = {row["name"] for row in result["execution"]["failed"]}
        for capability in plan["capabilities"]:
            if capability["name"] in awaiting_names:
                capability["status"] = "waiting_for_web_run"
            elif capability["name"] in executed_names:
                capability["status"] = "done"
            elif capability["name"] in failed_names:
                capability["status"] = "failed"
        persist_plan(plan)
        code = 1 if result["execution"]["failed"] else 0
    else:
        code = 0
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())

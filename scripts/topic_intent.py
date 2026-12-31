#!/usr/bin/env python3
"""Compile a natural-language production request into a deterministic plan.

The conversational agent may still decide the creative wording.  This command
ensures that the operational meaning is captured as machine-readable intent:
hot-board lookup, a supplied reference URL, or a direct topic request.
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
URL_RE = re.compile(r"https?://[^\s\]\[)>，。；;]+", re.I)


def _source(text: str) -> str:
    checks = [
        ("all", ("全网", "全部平台", "所有平台")),
        ("douyin", ("抖音", "douyin")),
        ("wechat", ("视频号", "微信视频号")),
        ("weibo", ("微博", "weibo")),
        ("bilibili", ("b站", "哔哩哔哩", "bilibili")),
        ("x", ("x平台", "twitter", "推特")),
    ]
    lowered = text.casefold()
    for key, words in checks:
        if any(word.casefold() in lowered for word in words):
            return key
    if re.search(r"(?<![a-z])x(?:热点|平台)?(?:\b|$)", lowered):
        return "x"
    return "douyin"


def _days(text: str) -> int:
    for pattern in (r"(?:近|最近)\s*(\d+)\s*天", r"过去\s*(\d+)\s*天", r"最近的?\s*(\d+)\s*天"):
        match = re.search(pattern, text, flags=re.I)
        if match:
            return int(match.group(1))
    if re.search(r"当天|今天|今日|实时|现在", text):
        return 1
    return 1


def _count(text: str) -> int | None:
    patterns = (
        r"(?:做|制作|生成|产出|拍|选)\s*(\d+)\s*(?:条|个)(?:视频|片|选题)?",
        r"(\d+)\s*条\s*(?:视频|片)",
        r"数量\s*[=:：]?\s*(\d+)",
    )
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.I)
        if match:
            return int(match.group(1))
    chinese = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
    match = re.search(r"(?:做|制作|生成|产出|拍|选)\s*([一二两三四五六七八九十])\s*(?:条|个)", text)
    if match:
        return chinese[match.group(1)]
    return None


def compile_intent(text: str, *, urls: list[str] | None = None, topics: list[str] | None = None,
                   source: str | None = None, days: int | None = None, count: int | None = None,
                   batch: str | None = None) -> dict:
    text = text or ""
    found_urls = list(dict.fromkeys((urls or []) + URL_RE.findall(text)))
    explicit_topics = [item.strip() for item in (topics or []) if item.strip()]
    lower = text.casefold()
    is_reference = bool(found_urls) and any(word in lower for word in ("参考", "仿照", "模仿", "照着", "根据这个视频", "按这个视频"))
    is_hot = any(word in lower for word in ("热点", "热榜", "热搜", "趋势", "榜单"))
    is_lecture = any(word in lower for word in ("课件", "ppt", "说课", "讲稿", "课程视频", "教学视频"))
    if is_lecture:
        # A reference URL can be part of a lecture request.  It is still a
        # creative production request, with reference-study as a mandatory
        # first stage rather than a reference-only audit.
        kind = "lecture"
    elif is_reference:
        kind = "reference"
    elif is_hot or not explicit_topics:
        kind = "hotboard" if is_hot else "topic"
    else:
        kind = "topic"
    source_key = source or _source(text)
    range_days = days if days is not None else _days(text)
    parsed_count = _count(text)
    count_was_explicit = count is not None or parsed_count is not None
    requested_count = count if count is not None else parsed_count
    if requested_count is None and kind != "hotboard":
        # The 5–10 default belongs to hot-board selection only.  A direct
        # topic or a supplied reference is a normal single-film request unless
        # the user explicitly asks for a batch.
        requested_count = 1
    stamp = dt.datetime.now().strftime("%Y%m%d")
    slug = {
        "reference": "reference",
        "hotboard": "hot-topic",
        "lecture": "lecture",
        "topic": "topic",
    }[kind]
    batch_id = batch or f"{stamp}-{source_key}-{slug}-01"
    intent = {
        "schema": "beeflow.request-intent/1",
        "kind": kind,
        "raw_text": text,
        "source": source_key,
        "range_days": range_days,
        "requested_count": requested_count,
        "count_policy": "auto_5_to_10" if kind == "hotboard" and not count_was_explicit else "explicit",
        "reference_urls": found_urls,
        "explicit_topics": explicit_topics,
        "batch": batch_id,
        "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
    }
    if kind == "hotboard":
        snapshot = f"workspace/batches/{batch_id}/artifacts/source/raw-hot-board.json"
        intent["next"] = [
            f"./beeflow topic-run fetch --source {source_key} --days {range_days} --out {snapshot}",
            f"Agent 用 web.run 执行对应的 *.web-run-request.json，并将响应保存为 workspace/batches/{batch_id}/artifacts/source/web-run-response.json",
            f"./beeflow topic-run import-web --request workspace/batches/{batch_id}/artifacts/source/raw-hot-board.web-run-request.json --response workspace/batches/{batch_id}/artifacts/source/web-run-response.json --out {snapshot}",
            "模型读取 raw-hot-board.json，按热度、BeeFlow 适配度、普通观众可理解性和风险筛选候选",
            f"./beeflow topic-run --batch {batch_id} " + (f"--count {requested_count} " if requested_count is not None else "") + f"--source {source_key} --days {range_days} --topics-file <模型筛选结果.json>",
        ]
    elif kind == "reference":
        intent["next"] = [
            f"保存参考 URL 和拆片证据到 workspace/batches/{batch_id}/docs/reference_input.json",
            "运行 visual-reference-study，再生成逐镜脚本和独立任务，随后进入同一套 preflight、pilot、成片和逐帧审片门禁",
        ]
    elif kind == "lecture":
        intent["reference_mode"] = "study_and_create" if found_urls else "required_self_search"
        intent["next"] = [
            f"保存原始文案或文档路径、参考 URL 和配图索引到 workspace/batches/{batch_id}/docs/lecture_input.json",
            "按课件视频制作方法拆成 groups、sections、pages、shots 和音频时间线",
            "同步生成 PPT 与视频，执行旁白、数字人出镜、逐帧技术审片和创意回归",
        ]
    else:
        intent["next"] = [
            f"将直接主题写入 workspace/batches/{batch_id}/docs/topic_request.json",
            "按单条或显式数量进入脚本、分镜、preflight、pilot、成片和逐帧审片流程",
        ]
    return intent


def persist(intent: dict) -> Path:
    batch = SPACE / "batches" / intent["batch"]
    (batch / "docs").mkdir(parents=True, exist_ok=True)
    path = batch / "docs/request-intent.json"
    path.write_text(json.dumps(intent, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    handoff = batch / "handoff.md"
    if not handoff.exists():
        handoff.write_text(
            f"# {intent['batch']}\n\n"
            f"- 请求类型：{intent['kind']}\n"
            f"- 来源：{intent['source']}\n"
            f"- 时间范围：近 {intent['range_days']} 天\n"
            f"- 数量策略：{intent['count_policy']}\n"
            f"- 入口意图：docs/request-intent.json\n",
            encoding="utf-8",
        )
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="./beeflow topic")
    parser.add_argument("--text", default="", help="用户原话，支持热点、参考链接和直接主题请求")
    parser.add_argument("--url", action="append", default=[], help="参考视频或页面 URL，可重复")
    parser.add_argument("--topic", action="append", default=[], help="直接指定主题，可重复")
    parser.add_argument("--source", help="覆盖自动识别的平台")
    parser.add_argument("--days", type=int, help="覆盖时间范围")
    parser.add_argument("--count", type=int, help="覆盖视频或选题数量")
    parser.add_argument("--batch", help="覆盖批次 ID")
    parser.add_argument("--execute", action="store_true", help="热点请求立即执行 topic-run fetch")
    args = parser.parse_args(argv)
    if args.days is not None and args.days < 1:
        parser.error("--days 必须是正整数")
    if args.count is not None and not 1 <= args.count <= 10:
        parser.error("--count 必须在 1 到 10 之间")
    intent = compile_intent(args.text, urls=args.url, topics=args.topic, source=args.source, days=args.days, count=args.count, batch=args.batch)
    path = persist(intent)
    result = {"intent": intent, "intent_path": str(path), "executed": False}
    if args.execute and intent["kind"] == "hotboard":
        out = SPACE / "batches" / intent["batch"] / "artifacts/source/raw-hot-board.json"
        command = [str(ROOT / "beeflow"), "topic-run", "fetch", "--source", intent["source"], "--days", str(intent["range_days"]), "--out", str(out)]
        result["command"] = "./beeflow topic-run fetch " + " ".join(command[3:])
        result["fetch_exit_code"] = subprocess.call(command, cwd=ROOT)
        result["executed"] = True
        try:
            snapshot_status = json.loads(out.read_text(encoding="utf-8")).get("status")
        except (OSError, json.JSONDecodeError):
            snapshot_status = None
        if snapshot_status == "needs_web_run":
            result["status"] = "waiting_for_web_run"
        elif result["fetch_exit_code"] == 0:
            result["status"] = "fetched"
        else:
            result["status"] = "fetch_failed"
    elif args.execute and intent["kind"] in ("reference", "topic", "lecture"):
        mode = "reference" if intent["kind"] == "reference" else "single"
        command = [str(ROOT / "beeflow"), "pipeline", "init", intent["batch"], "--mode", mode]
        if intent["kind"] == "reference" and intent["reference_urls"]:
            command += ["--reference", intent["reference_urls"][0]]
        elif intent["kind"] in ("topic", "lecture"):
            command += ["--title", "课件视频请求" if intent["kind"] == "lecture" else "直接主题请求", "--topic", intent["raw_text"]]
        result["command"] = "./beeflow pipeline init " + " ".join(command[3:])
        result["pipeline_exit_code"] = subprocess.call(command, cwd=ROOT)
        if result["pipeline_exit_code"] == 0:
            study_command = [str(ROOT / "beeflow"), "visual-study", "init", intent["batch"], "--platform", intent["source"]]
            for url in intent["reference_urls"]:
                study_command += ["--reference-url", url]
            result["visual_study_command"] = "./beeflow visual-study init " + " ".join(study_command[3:])
            result["visual_study_exit_code"] = subprocess.call(study_command, cwd=ROOT)
        else:
            result["visual_study_exit_code"] = result["pipeline_exit_code"]
        result["executed"] = True
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.execute and intent["kind"] == "hotboard":
        return 0 if result.get("status") == "waiting_for_web_run" else int(result["fetch_exit_code"])
    if args.execute and intent["kind"] in ("reference", "topic", "lecture"):
        return max(int(result["pipeline_exit_code"]), int(result.get("visual_study_exit_code", 0)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

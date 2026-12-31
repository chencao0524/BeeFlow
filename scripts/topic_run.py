#!/usr/bin/env python3
"""CLI entry for parameter-driven topic selection and production setup."""
from __future__ import annotations
import argparse, json
from pathlib import Path
import subprocess, sys

# ``beeflow`` runs this file with ``python -I``.  Make the project-local
# source registry import explicit instead of relying on the caller's cwd.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from topic_sources import normalize_source, source_label, source_keys
import topic_fetch

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "workspace"
STAGES = ["topic_evidence","creative","visual_study","script","preflight","audio_generate","audio_review","pilot","assets","render","technical_qa","creative_qa","package","archive"]

def create_main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="./beeflow topic-run")
    p.add_argument("--batch", required=True)
    p.add_argument(
        "--count",
        type=int,
        default=None,
        help="视频数量。省略时使用模型筛选后的 5–10 条，指定后严格按该数量执行",
    )
    p.add_argument(
        "--source",
        default="douyin",
        help="热点源，默认 douyin。可用 douyin/wechat/weibo/bilibili/x/all，也接受中文名称",
    )
    p.add_argument(
        "--days",
        type=int,
        default=1,
        help="热点时间范围，默认当天（1），可指定任意正整数天数，例如 3、7、30、90",
    )
    p.add_argument("--topics-file", required=True)
    p.add_argument("--advance", action="store_true")
    args = p.parse_args(argv)
    if args.count is not None and (args.count < 1 or args.count > 10):
        raise SystemExit("--count 必须在 1 到 10 之间")
    if args.days < 1:
        raise SystemExit("--days 必须是正整数")
    try:
        source_scope = normalize_source(args.source)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    source = Path(args.topics_file).expanduser().resolve()
    if not source.is_file():
        raise SystemExit("选题输入不存在 " + str(source))
    data = json.loads(source.read_text(encoding="utf-8"))
    declared_days = data.get("range_days", data.get("days")) if isinstance(data, dict) else None
    if declared_days is not None:
        try:
            declared_days = int(declared_days)
        except (TypeError, ValueError) as exc:
            raise SystemExit("topics-file 的 range_days/days 必须是整数") from exc
        if declared_days != args.days:
            raise SystemExit(f"时间范围不一致：CLI 是 {args.days} 天，topics-file 是 {declared_days} 天")
    elif args.days != 1:
        raise SystemExit(f"--days {args.days} 要求 topics-file 声明 range_days 或 days")
    candidates = data.get("candidates", data if isinstance(data, list) else [])
    if not isinstance(candidates, list):
        raise SystemExit("topics-file 缺 candidates 列表")
    auto_count = args.count is None
    if auto_count:
        declared_count = data.get("selected_count") if isinstance(data, dict) else None
        if declared_count is not None:
            try:
                declared_count = int(declared_count)
            except (TypeError, ValueError) as exc:
                raise SystemExit("topics-file 的 selected_count 必须是整数") from exc
            if declared_count != len(candidates):
                raise SystemExit(f"selected_count={declared_count} 与 candidates 数量 {len(candidates)} 不一致")
        count = len(candidates)
        if count < 5 or count > 10:
            raise SystemExit("未指定 --count 时，模型筛选后的 candidates 必须是 5–10 条，并按热度与适配程度排序")
    else:
        count = args.count
        if len(candidates) != count:
            raise SystemExit(f"选题数量与 --count 不一致，实际 {len(candidates)}")
    source_rows = []
    for index, row in enumerate(candidates, 1):
        if not isinstance(row, dict) or not row.get("term"):
            raise SystemExit(f"第 {index} 条缺 term")
        row.setdefault("id", f"video-{index:02d}")
        raw_platform = row.get("source_key") or row.get("platform") or row.get("source")
        if source_scope == "all" and not raw_platform:
            raise SystemExit(f"全网模式第 {index} 条必须填写 platform/source_key（抖音、视频号、微博、B站或 X）")
        try:
            row_source = normalize_source(raw_platform or source_scope, allow_all=False)
        except ValueError as exc:
            raise SystemExit(f"第 {index} 条热点源无效：{exc}") from exc
        if source_scope != "all" and row_source != source_scope:
            raise SystemExit(
                f"第 {index} 条平台是 {source_label(row_source)}，与 --source {source_label(source_scope)} 不一致"
            )
        row["source_key"] = row_source
        row["platform"] = source_label(row_source)
        row.setdefault("scope", "热点榜")
        row.setdefault("at", data.get("captured_at", "待记录") if isinstance(data, dict) else "待记录")
        row.setdefault("url", data.get("source", "") if isinstance(data, dict) else "")
        row.setdefault("value", "待记录")
        source_rows.append(row_source)
    if source_scope == "all":
        # ``all`` means all five sources were actually checked.  Candidate
        # selection alone is insufficient because a source may have no chosen
        # topic.  The input snapshot therefore declares its source coverage.
        raw_coverage = data.get("sources") if isinstance(data, dict) else None
        if raw_coverage is None and isinstance(data, dict):
            raw_coverage = data.get("source_snapshots")
        covered = set()
        if isinstance(raw_coverage, dict):
            raw_coverage = list(raw_coverage)
        if isinstance(raw_coverage, list):
            for item in raw_coverage:
                value = item if isinstance(item, str) else (item.get("source_key") or item.get("platform") if isinstance(item, dict) else None)
                if value:
                    try:
                        covered.add(normalize_source(value, allow_all=False))
                    except ValueError as exc:
                        raise SystemExit(f"全网输入含未知来源：{exc}") from exc
        missing_sources = [key for key in source_keys("all") if key not in covered]
        if missing_sources:
            labels = ", ".join(source_label(key) for key in missing_sources)
            raise SystemExit(f"全网模式缺少来源覆盖声明：{labels}。请在 topics-file 的 sources 或 source_snapshots 中列出五个源")
    batch = SPACE / "batches" / args.batch
    for rel in ("docs/film","docs/videos","artifacts/source","artifacts/preflight","artifacts/delivery"):
        (batch / rel).mkdir(parents=True, exist_ok=True)
    pool = {
        "version": 1,
        "production_count": count,
        "requested_count": count,
        "count_policy": "auto_5_to_10" if auto_count else "explicit",
        "mode": "small-batch" if count < 5 else "hot-batch",
        "source": source_scope,
        "sources": source_keys(source_scope),
        "source_coverage": source_keys(source_scope) if source_scope == "all" else [source_scope],
        "range_days": args.days,
        "time_range": "当天" if args.days == 1 else f"近 {args.days} 天",
        "visual_study_contract": 2,
        "production_contract": 2,
        "creative_contract": 2,
        "script_contract": 2,
        "audio_review_contract": 2,
        "assets_contract": 2,
        "qa_contract": 2,
        "candidates": candidates,
    }
    (batch / "docs/热点选题池.json").write_text(json.dumps(pool,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    proof = batch / "artifacts/source/榜单摘录.json"
    proof.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    evidence = {
        row["id"]: {
            "kind": "direct_hot_term",
            "platform": row["platform"],
            "source_key": row["source_key"],
            "source_scope": source_scope,
            "range_days": args.days,
            "time_range": "当天" if args.days == 1 else f"近 {args.days} 天",
            "term": row["term"],
            "value": row["value"],
            "scope": row["scope"],
            "at": row["at"],
            "url": row["url"],
            "proof": "artifacts/source/榜单摘录.json",
        }
        for row in candidates
    }
    (batch / "docs/film/evidence.json").write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    ids=[row["id"] for row in candidates]
    for vid in ids: (batch / "docs/videos" / vid).mkdir(parents=True,exist_ok=True)
    (batch / "docs/task.json").write_text(json.dumps({"schema":"beeflow.production-task/1","mode":pool["mode"],"requested_count":count,"count_policy":pool["count_policy"],"source":source_scope,"sources":source_keys(source_scope),"range_days":args.days,"time_range":pool["time_range"],"visual_study_contract":2,"creative_contract":2,"script_contract":2,"production_contract":2,"audio_review_contract":2,"assets_contract":2,"qa_contract":2,"video_ids":ids},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (batch / "docs/film/pipeline.json").write_text(json.dumps({"schema":"beeflow.production-pipeline/1","batch_id":args.batch,"mode":pool["mode"],"count_policy":pool["count_policy"],"source":source_scope,"sources":source_keys(source_scope),"range_days":args.days,"time_range":pool["time_range"],"visual_study_contract":2,"creative_contract":2,"script_contract":2,"production_contract":2,"audio_review_contract":2,"assets_contract":2,"qa_contract":2,"stages":STAGES,"video_ids":ids,"expected":count},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    labels = ", ".join(source_label(key) for key in source_keys(source_scope))
    selection_note = "模型按热度与适配程度自动确定" if auto_count else "用户显式指定数量"
    (batch / "handoff.md").write_text(f"# {args.batch}\n\n状态\n- CLI 已接收 {count} 条 {labels} 选题输入。\n- 数量策略：{selection_note}。\n- 每条视频独立推进。\n- `source`={source_scope}，`range_days`={args.days}（{pool['time_range']}），热点证据按条保存平台、时间、榜单口径和来源链接。\n",encoding="utf-8")
    print(json.dumps({"batch":args.batch,"count":count,"count_policy":pool["count_policy"],"source":source_scope,"sources":source_keys(source_scope),"range_days":args.days,"time_range":pool["time_range"],"video_ids":ids,"next":"./beeflow pipeline advance "+args.batch},ensure_ascii=False,indent=2))
    if args.advance:
        return subprocess.call([sys.executable,str(ROOT/'scripts/production_pipeline.py'),'advance',args.batch],cwd=ROOT)
    return 0


def fetch_main(argv: list[str] | None = None) -> int:
    """Fetch raw board evidence before the model performs editorial choice."""
    return topic_fetch.main(argv)


def main(argv: list[str] | None = None) -> int:
    # Keep the existing create command stable while adding an explicit
    # web.run transport step.  Fetch and import remain separate from
    # production creation so a pending or partial fetch cannot create a
    # misleading batch.
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["fetch"]:
        return fetch_main(args[1:])
    if args[:1] == ["import-web"]:
        return topic_fetch.import_main(args[1:])
    return create_main(args)

if __name__ == "__main__":
    raise SystemExit(main())

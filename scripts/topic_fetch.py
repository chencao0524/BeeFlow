#!/usr/bin/env python3
"""Prepare and persist auditable hot-board snapshots.

This module deliberately handles transport and evidence only.  It does not
decide which topics are suitable for BeeFlow.  Editorial selection remains a
separate model step that consumes the JSON produced here.

The default transport is ``web.run``.  ``web.run`` is an Agent tool, so a
Python process cannot invoke it directly.  The CLI therefore writes a
machine-readable request, the Agent executes that request with web.run, and
``import-web`` normalizes the returned evidence into the same snapshot schema.
This keeps network access outside the sandbox while keeping the workflow and
gates inside BeeFlow.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from topic_sources import SOURCE_ORDER, normalize_source, source_label, source_keys
from execution_log import batch_id_from_path, log_event


DEFAULT_URLS = {
    # nxux is a public aggregator used only as a transport adapter.  The
    # original page URL and capture time are retained in every snapshot.
    "douyin": "https://hot.nxux.cn/hot/?type=douyin",
    "wechat": "https://hot.nxux.cn/hot/?type=wechat",
    "weibo": "https://hot.nxux.cn/hot/?type=weibo",
    "bilibili": "https://hot.nxux.cn/hot/?type=bilibili",
    "x": "https://hot.nxux.cn/hot/?type=x",
}

WEB_RUN_SCHEMA = "beeflow.web-run-request/1"
WEB_RESPONSE_SCHEMA = "beeflow.web-run-response/1"
BEIJING_TZ = dt.timezone(dt.timedelta(hours=8), name="Asia/Shanghai")


def _beijing_today() -> dt.date:
    return dt.datetime.now(BEIJING_TZ).date()


def _web_query_plan(source: str, days: int) -> list[dict]:
    """Build explicit web.run queries without making editorial choices."""
    labels = {
        "douyin": "抖音",
        "wechat": "视频号",
        "weibo": "微博",
        "bilibili": "B站",
        "x": "X",
    }
    today = _beijing_today()
    plans: list[dict] = []
    for key in source_keys(source):
        label = labels[key]
        if days == 1:
            plans.append({
                "source_key": key,
                "query": f"{label} 热榜 今日榜单",
                "recency_days": 2,
                "date": today.isoformat(),
            })
            continue
        for offset in range(days):
            date = today - dt.timedelta(days=offset)
            plans.append({
                "source_key": key,
                "query": f"{label} 热榜 {date.isoformat()} 榜单",
                "recency_days": max(days + 1, 2),
                "date": date.isoformat(),
            })
    return plans


def build_web_run_request(*, source: str, days: int, out: Path, raw_dir: Path) -> dict:
    scope = normalize_source(source)
    return {
        "schema": WEB_RUN_SCHEMA,
        "transport": "web.run",
        "source": scope,
        "sources": source_keys(scope),
        "range_days": days,
        "time_range": "当天" if days == 1 else f"近 {days} 天",
        "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "output": str(out),
        "raw_dir": str(raw_dir),
        "queries": _web_query_plan(scope, days),
        "instructions": [
            "对每个 query 使用 web.run search_query",
            "保留搜索结果的标题、直接 URL、检索时间和返回文本",
            "优先选择能显示名次、原词、热度和榜单时间的公开榜单页",
            "不要把搜索摘要中的缺失热度补成 0",
            "把返回内容原样放入 sources[].text，供 import-web 留证",
        ],
    }


class VisibleTextParser(HTMLParser):
    """Collect visible text while preserving rough line boundaries."""

    BLOCKS = {
        "br", "p", "div", "li", "tr", "td", "th", "h1", "h2", "h3",
        "section", "article", "header", "footer", "ol", "ul",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self._parts: list[str] = []

    def _flush(self) -> None:
        text = re.sub(r"\s+", " ", "".join(self._parts)).strip()
        if text:
            self.lines.append(text)
        self._parts = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in self.BLOCKS:
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self.BLOCKS:
            self._flush()

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def close(self) -> None:
        super().close()
        self._flush()


def visible_lines(page: str) -> list[str]:
    parser = VisibleTextParser()
    parser.feed(page)
    parser.close()
    return parser.lines


def _clean(value: str) -> str:
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value).strip(" \t\r\n|｜")
    return value


def _heat_value(raw: str) -> tuple[str, float | None, str]:
    """Return display value, numeric value and unit without inventing data."""
    text = _clean(raw)
    match = re.search(r"(\d+(?:\.\d+)?)\s*(亿|万|w|W|k|K)?", text)
    if not match:
        return text, None, ""
    number = float(match.group(1))
    unit = match.group(2) or ""
    multiplier = {"亿": 100_000_000, "万": 10_000, "w": 10_000, "W": 10_000, "k": 1_000, "K": 1_000}.get(unit, 1)
    return text, number * multiplier, unit


def _candidate(rank: int, term: str, raw_value: str, *, source_key: str,
              source_url: str, captured_at: str, scope: str = "实时热榜") -> dict | None:
    term = _clean(term)
    raw_value = _clean(raw_value)
    if not term or len(term) < 2:
        return None
    display, numeric, unit = _heat_value(raw_value)
    # A row without a heat value is not usable evidence for a hot-board run.
    if numeric is None:
        return None
    return {
        "rank": rank,
        "term": term,
        "value": display,
        "value_numeric": numeric,
        "value_unit": unit,
        "platform": source_label(source_key),
        "source_key": source_key,
        "scope": scope,
        "at": captured_at,
        "url": source_url,
    }


def _parse_table_rows(page: str, *, source_key: str, source_url: str, captured_at: str) -> list[dict]:
    rows: list[dict] = []
    for raw_row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, flags=re.I | re.S):
        cells = [_clean(re.sub(r"<[^>]+>", " ", cell)) for cell in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", raw_row, flags=re.I | re.S)]
        if len(cells) < 2:
            continue
        rank_match = re.search(r"\d{1,3}", cells[0])
        if not rank_match:
            continue
        rank = int(rank_match.group(0))
        value_index = next((i for i, cell in enumerate(cells[1:], 1) if re.search(r"\d+(?:\.\d+)?\s*(?:亿|万|w|W|k|K)", cell)), None)
        if value_index is None:
            continue
        term = " ".join(cells[1:value_index])
        row = _candidate(rank, term, cells[value_index], source_key=source_key, source_url=source_url, captured_at=captured_at)
        if row:
            rows.append(row)
    return rows


ROW_RE = re.compile(
    r"(?<!\d)(?P<rank>\d{1,3})\s*(?:[.．、:：)）]|\s)\s*"
    r"(?P<term>[^|｜\n]{2,120}?)\s*[|｜]\s*"
    r"(?P<value>\d+(?:\.\d+)?\s*(?:亿|万|w|W|k|K))",
)


def parse_hot_html(page: str, *, source_key: str, source_url: str, captured_at: str) -> list[dict]:
    """Parse common table and text-row layouts from public hot-board pages."""
    rows = _parse_table_rows(page, source_key=source_key, source_url=source_url, captured_at=captured_at)
    lines = visible_lines(page)
    joined = "\n".join(lines)
    for match in ROW_RE.finditer(joined):
        row = _candidate(
            int(match.group("rank")), match.group("term"), match.group("value"),
            source_key=source_key, source_url=source_url, captured_at=captured_at,
        )
        if row:
            rows.append(row)
    # Some pages place the rank, title and heat value in adjacent text nodes
    # without a pipe.  Keep this fallback strict so headings are not promoted.
    loose = re.compile(r"^(?P<rank>\d{1,3})\s*[.．、)）]\s*(?P<term>.+?)\s+(?P<value>\d+(?:\.\d+)?\s*(?:亿|万|w|W))$")
    for line in lines:
        match = loose.match(line)
        if not match:
            continue
        row = _candidate(int(match.group("rank")), match.group("term"), match.group("value"), source_key=source_key, source_url=source_url, captured_at=captured_at)
        if row:
            rows.append(row)
    # Deduplicate by rank and term, keeping the first auditable occurrence.
    unique: list[dict] = []
    seen: set[tuple[int, str]] = set()
    for row in sorted(rows, key=lambda item: (item["rank"], item["term"])):
        key = (row["rank"], row["term"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    return unique


def _page_time(page: str) -> str | None:
    text = " ".join(visible_lines(page))
    patterns = [
        r"\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}(?::\d{2})?",
        r"\d{1,2}月\d{1,2}日\s*\d{1,2}:\d{2}",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0)
    return None


def _stale_current_page(page_time: str | None, *, max_age_hours: int = 36) -> bool:
    """Reject a current-board page whose displayed timestamp is clearly old."""
    if not page_time:
        return False
    match = re.search(r"(\d{1,2})月(\d{1,2})日\s*(\d{1,2}):(\d{2})", page_time)
    if not match:
        return False
    now_local = dt.datetime.now(BEIJING_TZ).replace(tzinfo=None)
    try:
        observed = now_local.replace(month=int(match.group(1)), day=int(match.group(2)), hour=int(match.group(3)), minute=int(match.group(4)), second=0, microsecond=0)
    except ValueError:
        return True
    if observed - now_local > dt.timedelta(days=2):
        observed = observed.replace(year=observed.year - 1)
    return (now_local - observed) > dt.timedelta(hours=max_age_hours)


def _load_url_config(path: Path | None) -> dict:
    if not path:
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("--config 必须是 JSON 对象")
    return data


def _source_url(source_key: str, config: dict, date: dt.date | None = None) -> str | None:
    entry = config.get(source_key, {})
    if isinstance(entry, str):
        entry = {"url": entry}
    if not isinstance(entry, dict):
        entry = {}
    url = entry.get("url") or os.environ.get(f"BEEFLOW_HOT_SOURCE_URL_{source_key.upper()}") or DEFAULT_URLS.get(source_key)
    template = entry.get("url_template") or os.environ.get(f"BEEFLOW_HOT_SOURCE_URL_TEMPLATE_{source_key.upper()}")
    if date is not None:
        if template:
            return str(template).format(date=date.isoformat(), source=source_key)
        # A fixed current URL cannot prove a multi-day range.
        return None
    return str(url) if url else None


def _fetch(url: str, timeout: float) -> tuple[str, str]:
    request = Request(url, headers={
        "User-Agent": "BeeFlow-topic-fetch/1.0 (+auditable hot-board snapshot)",
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.1",
    })
    with urlopen(request, timeout=timeout) as response:
        body = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
        return body.decode(charset, errors="replace"), str(response.geturl())


def _response_sources(response: object) -> list[dict]:
    """Accept the small response contract written by an Agent after web.run.

    The tool result is commonly plain text, while tests and integrations may
    provide a list of structured results.  Normalizing both forms here keeps
    the evidence boundary deterministic.
    """
    if isinstance(response, dict):
        raw = response.get("sources", response.get("results", []))
        if isinstance(raw, dict):
            raw = [raw]
        if isinstance(raw, list):
            return [item for item in raw if isinstance(item, dict)]
        # A single web.run text response is still a valid source record.
        text = response.get("text") or response.get("content")
        if isinstance(text, str):
            return [{"text": text, "url": response.get("url"), "title": response.get("title", "web.run") }]
        return []
    if isinstance(response, str):
        return [{"text": response, "title": "web.run"}]
    return []


def _source_text(item: dict) -> str:
    for key in ("text", "snippet", "content", "body", "description"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _source_url_from_item(item: dict) -> str:
    for key in ("url", "link", "source_url"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _date_from_item(item: dict, text: str, *, year: int) -> str | None:
    for key in ("date", "day", "captured_date", "board_date"):
        value = item.get(key)
        if isinstance(value, str):
            match = re.search(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", value)
            if match:
                return match.group(0).replace("/", "-")
    match = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", text)
    if match:
        return f"{int(match.group(1)):04d}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"
    match = re.search(r"(\d{1,2})月(\d{1,2})日", text)
    if match:
        return f"{year:04d}-{int(match.group(1)):02d}-{int(match.group(2)):02d}"
    return None


def _parse_web_text(text: str, *, source_key: str, source_url: str, captured_at: str) -> list[dict]:
    """Parse rank/title/heat rows from web.run text or a copied page excerpt."""
    # web.run often returns Markdown tables.  Converting table separators to
    # pipes lets the existing strict parser handle them without guessing.
    # web.run returns plain Markdown/text.  The HTML parser collapses plain
    # lines into one visible line, which can create cross-row false matches.
    # Use it only when the response actually contains HTML table/block tags.
    if re.search(r"<(?:table|tr|td|th|div|p)\b", text, flags=re.I):
        rows = parse_hot_html(text, source_key=source_key, source_url=source_url, captured_at=captured_at)
        if rows:
            return rows
    lines = [re.sub(r"\s+", " ", line).strip(" |") for line in text.splitlines()]
    loose_patterns = [
        re.compile(r"^\|?\s*(?P<rank>\d{1,3})\s*\|\s*(?P<term>[^|]{2,120}?)\s*\|\s*(?P<value>\d+(?:\.\d+)?\s*(?:亿|万|w|W|k|K))\b"),
        # The separator after rank is mandatory.  Without it a four-digit
        # year such as 2026 would be misread as rank=202 and term=6...
        re.compile(r"^(?P<rank>\d{1,3})(?:\s+|\s*[.．、:：)）]\s*)(?P<term>.+?)\s+(?P<value>\d+(?:\.\d+)?\s*(?:亿|万|w|W|k|K))(?:\s|$)"),
        # Some public aggregators omit the space after the rank.  Requiring a
        # Chinese character prevents a year such as 2026 from becoming rank 202.
        re.compile(r"^(?P<rank>\d{1,3})(?P<term>[\u4e00-\u9fff].+?)\s+(?P<value>\d+(?:\.\d+)?\s*(?:亿|万|w|W|k|K))(?:\s|$)"),
        re.compile(r"^(?P<rank>\d{1,3})(?P<term>[\u4e00-\u9fff].*?)(?P<value>\d+(?:\.\d+)?\s*(?:亿|万|w|W|k|K))(?:\s|$)"),
        re.compile(r"(?:排名|rank)\s*(?P<rank>\d{1,3}).{0,20}?(?P<term>[^|｜\n]{2,120}?)(?:热度|heat)\s*(?P<value>\d+(?:\.\d+)?\s*(?:亿|万|w|W|k|K))", re.I),
    ]
    result: list[dict] = []
    for line in lines:
        match = next((pattern.search(line) for pattern in loose_patterns if pattern.search(line)), None)
        if not match:
            continue
        term = re.sub(r"\s+(?:\d+\s*)?[🔥⭐↑↓↔]+(?:\s*\d+)?$", "", match.group("term")).strip()
        row = _candidate(
            int(match.group("rank")), term, match.group("value"),
            source_key=source_key, source_url=source_url, captured_at=captured_at,
        )
        if row:
            result.append(row)
    unique: list[dict] = []
    seen: set[tuple[int, str]] = set()
    for row in sorted(result, key=lambda item: (item["rank"], item["term"])):
        key = (row["rank"], row["term"])
        if key not in seen:
            seen.add(key)
            unique.append(row)
    return unique


def import_web_response(*, request: dict, response: object, raw_dir: Path) -> dict:
    """Turn Agent/web.run evidence into the normal hot-board snapshot."""
    if request.get("schema") != WEB_RUN_SCHEMA:
        raise ValueError("web-run request schema 不正确")
    source = normalize_source(str(request.get("source", "douyin")))
    days = int(request.get("range_days", 1))
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_text = json.dumps(response, ensure_ascii=False, indent=2) if not isinstance(response, str) else response
    raw_path = raw_dir / f"web-run-{dt.datetime.now().strftime('%Y%m%dT%H%M%SZ')}.txt"
    raw_path.write_text(raw_text, encoding="utf-8")
    items = _response_sources(response)
    wanted = source_keys(source)
    query_dates: dict[str, set[str]] = {key: set() for key in wanted}
    for query in request.get("queries", []):
        if isinstance(query, dict) and query.get("source_key") in query_dates and query.get("date"):
            query_dates[query["source_key"]].add(str(query["date"]))
    if not any(query_dates.values()) and days == 1:
        query_dates = {key: set() for key in wanted}
    request_year = _beijing_today().year
    source_snapshots: dict[str, dict] = {}
    for key in wanted:
        matching = [item for item in items if item.get("source_key") == key]
        if not matching:
            # A single web.run call may return a combined response.  Use it
            # only for a single-source request, never silently for ``all``.
            if len(wanted) == 1:
                matching = items
        rows: list[dict] = []
        urls: list[str] = []
        source_texts: list[str] = []
        covered_dates: set[str] = set()
        for item in matching:
            text = _source_text(item)
            if not text:
                continue
            url = _source_url_from_item(item)
            if not url:
                url_match = re.search(r"https?://[^\s)】]+", text)
                url = url_match.group(0).rstrip(".,") if url_match else ""
            url = url or (DEFAULT_URLS.get(key, ""))
            urls.append(url)
            source_texts.append(text)
            item_date = _date_from_item(item, text, year=request_year)
            if item_date:
                covered_dates.add(item_date)
            parsed = _parse_web_text(text, source_key=key, source_url=url, captured_at=now)
            # Preserve explicit structured rows when an Agent supplies them.
            explicit = item.get("rows")
            if isinstance(explicit, list):
                parsed = []
                for raw in explicit:
                    if not isinstance(raw, dict):
                        continue
                    row = _candidate(int(raw.get("rank", 0)), str(raw.get("term", "")), str(raw.get("value", "")), source_key=key, source_url=url, captured_at=now)
                    if row:
                        parsed.append(row)
            if item_date:
                for row in parsed:
                    row["at"] = item_date
            rows.extend(parsed)
        unique: list[dict] = []
        seen: set[tuple[int, str]] = set()
        for row in sorted(rows, key=lambda item: (item["rank"], item["term"])):
            marker = (row["rank"], row["term"])
            if marker not in seen:
                seen.add(marker)
                unique.append(row)
        required_dates = query_dates.get(key, set())
        if days > 1 and required_dates and not required_dates.issubset(covered_dates):
            status = "partial" if unique else ("parse_failed" if matching else "fetch_failed")
        else:
            status = "ok" if unique else ("parse_failed" if matching else "fetch_failed")
        source_snapshots[key] = {
            "source_key": key,
            "platform": source_label(key),
            "status": status,
            "transport": "web.run",
            "captured_at": now,
            "rows": unique,
            "row_count": len(unique),
            "urls": sorted(set(urls)),
            "raw_path": str(raw_path),
            "raw_sha256": hashlib.sha256(raw_text.encode("utf-8")).hexdigest(),
            "required_dates": sorted(required_dates),
            "covered_dates": sorted(covered_dates),
        }
        if days > 1 and required_dates and not required_dates.issubset(covered_dates):
            missing = sorted(required_dates - covered_dates)
            source_snapshots[key]["error"] = "web.run 未提供全部日期的可验证榜单证据：" + ", ".join(missing)
        if source_texts:
            board_time = next((_page_time(text) for text in source_texts if _page_time(text)), None)
            if board_time:
                source_snapshots[key]["page_time"] = board_time
                if _stale_current_page(board_time):
                    source_snapshots[key]["status"] = "stale"
                    source_snapshots[key]["error"] = "web.run 返回页面的榜单时间超过当前抓取窗口"
    statuses = [item["status"] for item in source_snapshots.values()]
    overall = "ok" if statuses and all(status == "ok" for status in statuses) else ("partial" if any(status in {"ok", "partial"} for status in statuses) else "pending")
    rows = [row for key in wanted for row in source_snapshots[key].get("rows", [])]
    return {
        "schema": "beeflow.hot-topic-snapshot/1",
        "source": source,
        "sources": wanted,
        "range_days": days,
        "time_range": "当天" if days == 1 else f"近 {days} 天",
        "captured_at": now,
        "transport": "web.run",
        "retrieved_at": response.get("retrieved_at") if isinstance(response, dict) else None,
        "status": overall,
        "source_snapshots": source_snapshots,
        "candidates": rows,
        "candidate_count": len(rows),
        "selection_status": "raw_board_rows",
        "selection_note": "这是 web.run 返回的原始榜单行，尚未经过模型的 BeeFlow 适配度筛选。",
    }


def fetch_source(source_key: str, *, days: int, config: dict, raw_dir: Path, timeout: float) -> dict:
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    snapshot = {
        "source_key": source_key,
        "platform": source_label(source_key),
        "status": "pending",
        "captured_at": now,
        "rows": [],
        "row_count": 0,
        "days_requested": days,
    }
    if days != 1:
        # The CLI must not claim a historical range when the adapter only has
        # a current board.  A configured {date} template is required.
        dates = [_beijing_today() - dt.timedelta(days=offset) for offset in range(days)]
        if not all(_source_url(source_key, config, date) for date in dates):
            snapshot["status"] = "unsupported_range"
            snapshot["error"] = "当前适配器没有可验证的历史日期 URL 模板，请在 config 或环境变量中配置 {date}"
            return snapshot
        all_rows: list[dict] = []
        source_urls: list[str] = []
        for date in dates:
            url = _source_url(source_key, config, date)
            assert url is not None
            try:
                page, final_url = _fetch(url, timeout)
            except (HTTPError, URLError, TimeoutError, OSError) as exc:
                snapshot["status"] = "fetch_failed"
                snapshot["error"] = f"{type(exc).__name__}: {exc}"
                snapshot["failed_date"] = date.isoformat()
                return snapshot
            path = raw_dir / source_key / f"{date.isoformat()}.html"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(page, encoding="utf-8")
            source_urls.append(final_url)
            board_time = _page_time(page) or date.isoformat()
            rows = parse_hot_html(page, source_key=source_key, source_url=final_url, captured_at=now)
            for row in rows:
                row["at"] = board_time
                row["captured_at"] = now
            all_rows.extend(rows)
        snapshot.update({"status": "ok", "rows": all_rows, "row_count": len(all_rows), "urls": source_urls})
        return snapshot
    url = _source_url(source_key, config)
    if not url:
        snapshot["status"] = "not_configured"
        snapshot["error"] = "该平台没有默认抓取地址，请用 --config 或 BEEFLOW_HOT_SOURCE_URL_* 配置"
        return snapshot
    try:
        page, final_url = _fetch(url, timeout)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        snapshot["status"] = "fetch_failed"
        snapshot["url"] = url
        snapshot["error"] = f"{type(exc).__name__}: {exc}"
        return snapshot
    raw_path = raw_dir / source_key / f"{dt.datetime.now().strftime('%Y%m%dT%H%M%SZ')}.html"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(page, encoding="utf-8")
    board_time = _page_time(page)
    rows = parse_hot_html(page, source_key=source_key, source_url=final_url, captured_at=now)
    for row in rows:
        row["at"] = board_time or now
        row["captured_at"] = now
    snapshot.update({
        "status": "ok" if rows else "parse_failed",
        "url": final_url,
        "page_time": board_time,
        "raw_path": str(raw_path),
        "raw_sha256": hashlib.sha256(page.encode("utf-8")).hexdigest(),
        "rows": rows,
        "row_count": len(rows),
    })
    if board_time and _stale_current_page(board_time):
        snapshot["status"] = "stale"
        snapshot["error"] = "页面显示的榜单时间超过当前抓取窗口，不能作为当天热榜证据"
    if not rows:
        snapshot["error"] = "抓到页面但没有解析出带排名和热度单位的榜单行"
    return snapshot


def build_snapshot(*, source: str, days: int, config: dict, raw_dir: Path, timeout: float, transport: str = "web.run", request_path: Path | None = None, out: Path | None = None) -> dict:
    if transport == "web.run":
        if out is None:
            raise ValueError("web.run transport 需要 --out")
        request = build_web_run_request(source=source, days=days, out=out, raw_dir=raw_dir)
        target = request_path or out.with_name(out.stem + ".web-run-request.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(request, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        scope = normalize_source(source)
        snapshots = {
            key: {
                "source_key": key,
                "platform": source_label(key),
                "status": "needs_web_run",
                "transport": "web.run",
                "captured_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
                "rows": [],
                "row_count": 0,
            }
            for key in source_keys(scope)
        }
        return {
            "schema": "beeflow.hot-topic-snapshot/1",
            "source": scope,
            "sources": source_keys(scope),
            "range_days": days,
            "time_range": "当天" if days == 1 else f"近 {days} 天",
            "captured_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
            "transport": "web.run",
            "status": "needs_web_run",
            "web_run_request": str(target),
            "source_snapshots": snapshots,
            "candidates": [],
            "candidate_count": 0,
            "selection_status": "awaiting_web_run",
            "selection_note": "CLI 已生成 web.run 请求，等待 Agent 执行并通过 import-web 回写原始榜单证据。",
        }
    if transport != "direct":
        raise ValueError("--transport 只能是 web.run 或 direct")
    scope = normalize_source(source)
    keys = source_keys(scope)
    snapshots = {key: fetch_source(key, days=days, config=config, raw_dir=raw_dir, timeout=timeout) for key in keys}
    statuses = [item["status"] for item in snapshots.values()]
    overall = "ok" if all(status == "ok" for status in statuses) else ("partial" if any(status == "ok" for status in statuses) else "pending")
    rows = [row for key in keys for row in snapshots[key].get("rows", [])]
    return {
        "schema": "beeflow.hot-topic-snapshot/1",
        "source": scope,
        "sources": keys,
        "range_days": days,
        "time_range": "当天" if days == 1 else f"近 {days} 天",
        "captured_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "status": overall,
        "source_snapshots": snapshots,
        "candidates": rows,
        "candidate_count": len(rows),
        "selection_status": "raw_board_rows",
        "selection_note": "这是 CLI 抓取的原始榜单行，尚未经过模型的 BeeFlow 适配度筛选。",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="./beeflow topic-run fetch")
    parser.add_argument("--source", default="douyin", help="抖音、视频号、微博、B站、X 或全网")
    parser.add_argument("--days", type=int, default=1, help="当天为 1，可指定历史天数")
    parser.add_argument("--out", required=True, help="输出 JSON 快照路径")
    parser.add_argument("--config", help="平台 URL 配置 JSON，可使用 {date} 模板")
    parser.add_argument("--raw-dir", help="原始 HTML 保存目录，默认输出文件旁的 raw")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--transport", choices=("web.run", "direct"), default="web.run", help="默认使用 web.run。direct 仅用于明确的宿主机诊断")
    parser.add_argument("--request-out", help="web.run 请求文件路径，默认与 --out 同目录")
    args = parser.parse_args(argv)
    if args.days < 1:
        parser.error("--days 必须是正整数")
    try:
        normalize_source(args.source)
    except ValueError as exc:
        parser.error(str(exc))
    out = Path(args.out).expanduser().resolve()
    raw_dir = Path(args.raw_dir).expanduser().resolve() if args.raw_dir else out.parent / "raw"
    batch_id = batch_id_from_path(out)
    log_event(batch_id=batch_id, stage="topic_evidence", action="hotboard_fetch", status="started", message="开始生成 web.run 热榜请求", command="./beeflow topic-run fetch", details={"source": args.source, "days": args.days, "transport": args.transport})
    config = _load_url_config(Path(args.config).expanduser().resolve()) if args.config else {}
    result = build_snapshot(
        source=args.source,
        days=args.days,
        config=config,
        raw_dir=raw_dir,
        timeout=args.timeout,
        transport=args.transport,
        request_path=Path(args.request_out).expanduser().resolve() if args.request_out else None,
        out=out,
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "out": str(out),
        "status": result["status"],
        "source": result["source"],
        "range_days": result["range_days"],
        "candidate_count": result["candidate_count"],
        "transport": result.get("transport", args.transport),
        "web_run_request": result.get("web_run_request"),
        "source_status": {key: value["status"] for key, value in result["source_snapshots"].items()},
    }, ensure_ascii=False, indent=2))
    log_event(batch_id=batch_id, stage="topic_evidence", action="hotboard_fetch", status=result["status"], message="热点抓取阶段完成", details={"candidate_count": result["candidate_count"], "transport": result.get("transport", args.transport), "out": str(out)})
    # A partial or pending snapshot is useful evidence, but must not silently
    # enter production as if every requested source succeeded.
    return 0 if result["status"] == "ok" else 2


def import_main(argv: list[str] | None = None) -> int:
    """Import a response captured from web.run into a normal snapshot."""
    parser = argparse.ArgumentParser(prog="./beeflow topic-run import-web")
    parser.add_argument("--request", required=True, help="topic-run fetch 生成的 *.web-run-request.json")
    parser.add_argument("--response", required=True, help="Agent 保存的 web.run 响应 JSON。可为字符串或 sources/results 列表")
    parser.add_argument("--out", required=True, help="标准热点快照 JSON 输出路径")
    parser.add_argument("--raw-dir", help="原始 web.run 响应保存目录，默认输出文件旁的 raw")
    args = parser.parse_args(argv)
    request_path = Path(args.request).expanduser().resolve()
    response_path = Path(args.response).expanduser().resolve()
    out = Path(args.out).expanduser().resolve()
    if not request_path.is_file():
        parser.error(f"request 不存在：{request_path}")
    if not response_path.is_file():
        parser.error(f"response 不存在：{response_path}")
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"))
        response = json.loads(response_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        parser.error(f"request/response 不是有效 JSON：{exc}")
    raw_dir = Path(args.raw_dir).expanduser().resolve() if args.raw_dir else out.parent / "raw"
    result = import_web_response(request=request, response=response, raw_dir=raw_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "out": str(out),
        "status": result["status"],
        "transport": result["transport"],
        "source": result["source"],
        "range_days": result["range_days"],
        "candidate_count": result["candidate_count"],
        "source_status": {key: value["status"] for key, value in result["source_snapshots"].items()},
    }, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())

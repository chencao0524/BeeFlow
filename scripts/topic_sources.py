"""Canonical source names for the parameter-driven topic CLI.

The production pipeline stores the canonical key and the human-readable
platform label separately.  This keeps Chinese input such as ``全网`` and
``视频号`` stable in JSON and makes multi-source evidence auditable.
"""
from __future__ import annotations

SOURCE_DEFINITIONS = {
    "douyin": {"label": "抖音", "aliases": ("douyin", "抖音")},
    "wechat": {"label": "视频号", "aliases": ("wechat", "weixin", "微信", "视频号", "微信视频号")},
    "weibo": {"label": "微博", "aliases": ("weibo", "微博")},
    "bilibili": {"label": "B站", "aliases": ("bilibili", "b站", "哔哩哔哩")},
    "x": {"label": "X", "aliases": ("x", "twitter", "推特")},
}
SOURCE_ORDER = tuple(SOURCE_DEFINITIONS)
ALL_ALIASES = frozenset(("all", "全网", "全部", "所有", "*"))

_ALIASES = {
    alias.casefold(): key
    for key, definition in SOURCE_DEFINITIONS.items()
    for alias in definition["aliases"]
}


def normalize_source(value: str, *, allow_all: bool = True) -> str:
    """Return a canonical source key or raise ``ValueError``.

    ``value`` is intentionally a single source.  The CLI uses ``all`` for a
    multi-source run so that a candidate cannot silently inherit an arbitrary
    platform.  Per-candidate platform values are normalized with this helper.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError("热点源不能为空")
    raw = value.strip()
    if raw.endswith("热点") and len(raw) > 2:
        raw = raw[:-2].strip()
    if allow_all and raw.casefold() in ALL_ALIASES:
        return "all"
    key = _ALIASES.get(raw.casefold())
    if key:
        return key
    raise ValueError("不支持的热点源 %r，可选：抖音、视频号、微博、B站、X、全网" % raw)


def source_label(key: str) -> str:
    """Return the stable Chinese display label for a canonical source key."""
    if key == "all":
        return "全网"
    try:
        return SOURCE_DEFINITIONS[key]["label"]
    except KeyError as exc:
        raise ValueError("未知热点源 " + repr(key)) from exc


def source_keys(scope: str) -> list[str]:
    """Expand a scope to ordered canonical keys for manifests and reports."""
    key = normalize_source(scope)
    return list(SOURCE_ORDER) if key == "all" else [key]


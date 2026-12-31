#!/usr/bin/env python3
"""校验旧版课件脚本结构，确保原稿、页面和逐句镜头连续对应。"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def _integer(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _cover(rows, first_key, last_key, n, label):
    errors = []
    expected = 0
    for i, row in enumerate(rows or []):
        a, b = row.get(first_key), row.get(last_key)
        if not _integer(a) or not _integer(b):
            errors.append(f"{label}[{i}] 缺少整数范围")
            continue
        if a < 0 or b < a or b >= n:
            errors.append(f"{label}[{i}] 范围越界")
        if a != expected:
            errors.append(f"{label}[{i}] 不连续，期望从 {expected} 开始")
        expected = b + 1
    if rows and expected != n:
        errors.append(f"{label} 未覆盖全部 {n} 句")
    return errors


def check(plan):
    errors = []
    groups = plan.get("groups")
    if not isinstance(groups, list) or not groups or any(not isinstance(x, str) or not x.strip() for x in groups):
        return ["groups 必须是非空的逐句文本数组"]
    n = len(groups)
    for key in ("sections", "pages", "shots"):
        if not isinstance(plan.get(key), list) or not plan[key]:
            errors.append(f"{key} 必须是非空数组")
    errors += _cover(plan.get("sections"), "first", "last", n, "sections")
    errors += _cover(plan.get("pages"), "first", "last", n, "pages")
    for i, page in enumerate(plan.get("pages") or []):
        if not isinstance(page.get("heading"), str) or not page["heading"].strip():
            errors.append(f"pages[{i}].heading 不能为空")
        if page.get("role") != "open" and not page.get("builds") and not page.get("images"):
            errors.append(f"pages[{i}] 除开场外必须有 builds 或 images")
    shots = plan.get("shots") or []
    expected = 0
    page_ids = {p.get("n") for p in plan.get("pages") or []}
    for i, shot in enumerate(shots):
        idx = shot.get("index")
        if idx != expected:
            errors.append(f"shots[{i}].index 不连续，期望 {expected}")
        expected += 1
        if shot.get("page") not in page_ids:
            errors.append(f"shots[{i}].page 不存在")
        if not isinstance(shot.get("spoken"), str) or not shot["spoken"].strip():
            errors.append(f"shots[{i}].spoken 不能为空")
        elif _integer(idx) and 0 <= idx < n and shot["spoken"] != plan["groups"][idx]:
            errors.append(f"shots[{i}].spoken 与 groups[{idx}] 不一致")
        if shot.get("start") is not None and shot.get("end") is not None and shot["end"] <= shot["start"]:
            errors.append(f"shots[{i}] 时间范围无效")
    if expected != n:
        errors.append(f"shots 未逐句覆盖全部 {n} 句")
    for i, page in enumerate(plan.get("pages") or []):
        a, b = page.get("first"), page.get("last")
        for j, build in enumerate(page.get("builds") or []):
            at = build.get("at")
            if not _integer(at) or not (_integer(a) and _integer(b) and a <= at <= b):
                errors.append(f"pages[{i}].builds[{j}].at 不在本页范围")
            if build.get("at_seconds") is not None and (not isinstance(build.get("at_seconds"), (int, float)) or build["at_seconds"] < 0):
                errors.append(f"pages[{i}].builds[{j}].at_seconds 无效")
    timeline = plan.get("audio_timeline")
    if timeline:
        if not isinstance(timeline, list) or len(timeline) != n:
            errors.append("audio_timeline 必须与 groups 一一对应")
        else:
            previous = -1.0
            for i, cue in enumerate(timeline):
                start, end = cue.get("start"), cue.get("end")
                if not isinstance(start, (int, float)) or not isinstance(end, (int, float)) or end <= start:
                    errors.append(f"audio_timeline[{i}] 时间范围无效")
                elif start < previous:
                    errors.append(f"audio_timeline[{i}] start 不递增")
                previous = float(end)
                if cue.get("spoken") is not None and cue.get("spoken") != groups[i]:
                    errors.append(f"audio_timeline[{i}].spoken 与 groups[{i}] 不一致")
    return errors


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("用法：python3 scripts/lecture_plan_check.py <lecture_plan.json>", file=sys.stderr)
        return 2
    path = Path(argv[0])
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"读取失败：{exc}", file=sys.stderr)
        return 2
    errors = check(plan)
    result = {"passed": not errors, "errors": errors, "groups": len(plan.get("groups", [])), "pages": len(plan.get("pages", [])), "shots": len(plan.get("shots", []))}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())

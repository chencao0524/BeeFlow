#!/usr/bin/env python3
"""BeeFlow 自有课件计划脚本。

这是从上一批课件的 lesson_plan.py 提炼出来的独立版本，不导入 BeeMedia、BeeModel
或任何相邻项目。它保留已经验证的 groups → shots → pages 数据关系，并把原稿、音频
时间和出镜安排写入一个可复用的 lecture_plan.json。

示例：
    python3 scripts/lecture_plan.py \
      --source 讲稿.txt --out docs/pm-course/lecture_plan.json \
      --title "课程标题" --speaker pm --template-id ppt-master-ppt169-teachers-day-chalkboard \
      --page-plan docs/pm-course/pages.json --timeline docs/pm-course/audio_timeline.json \
      --host-at 0,8,15,22

page-plan 是一个数组，每项至少有 first、last、heading，可选 role、builds、images。
timeline 是一个数组，每项有 start、end，按 groups 顺序排列。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path


SENTENCE_RE = re.compile(r"[^。！？!?；;]+[。！？!?；;”’」]*")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def split_sentences(text: str) -> list[str]:
    """按中文和英文句末标点拆句，保留句子原文和标点。"""
    return [part.strip() for part in SENTENCE_RE.findall(text) if part.strip()]


def read_groups(path: Path) -> list[str]:
    """读取 TXT、DOCX 原稿，或读取 JSON 中的 groups 数组。"""
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("groups", data.get("script", data))
        if isinstance(data, list) and data and isinstance(data[0], dict) and "groups" in data[0]:
            data = data[0]["groups"]
        if isinstance(data, list) and all(isinstance(x, str) and x.strip() for x in data):
            return [x.strip() for x in data]
        raise ValueError(f"JSON 中没有可用的 groups：{path}")
    if path.suffix.lower() == ".docx":
        with zipfile.ZipFile(path) as archive:
            xml = ET.fromstring(archive.read("word/document.xml"))
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        paragraphs = []
        for paragraph in xml.iter(ns + "p"):
            text = "".join(node.text or "" for node in paragraph.iter(ns + "t"))
            if text.strip():
                paragraphs.append(text.strip())
        text = "\n".join(paragraphs)
    else:
        text = path.read_text(encoding="utf-8")
    groups: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if line:
            groups.extend(split_sentences(line))
    if not groups:
        raise ValueError(f"原稿没有可用句子：{path}")
    return groups


def auto_pages(groups: list[str], per_page: int) -> list[dict]:
    pages = []
    for n, first in enumerate(range(0, len(groups), per_page), 1):
        last = min(len(groups) - 1, first + per_page - 1)
        pages.append({
            "n": n,
            "role": "open" if n == 1 else "pair",
            "first": first,
            "last": last,
            "heading": "课程导入" if n == 1 else f"第{n - 1}部分",
            "builds": [],
            "images": [],
        })
    return pages


def normalize_pages(raw_pages: list[dict], groups: list[str]) -> list[dict]:
    pages = []
    for n, row in enumerate(raw_pages, 1):
        page = dict(row)
        page["n"] = int(page.get("n", n))
        page["first"] = int(page["first"])
        page["last"] = int(page["last"])
        page.setdefault("role", "pair" if page["n"] > 1 else "open")
        page.setdefault("heading", "课程导入" if page["n"] == 1 else f"第{page['n'] - 1}部分")
        page.setdefault("builds", [])
        page.setdefault("images", [])
        for build in page["builds"]:
            build["at"] = int(build.get("at", page["first"]))
            build.setdefault("words", [])
        if page["first"] < 0 or page["last"] >= len(groups) or page["last"] < page["first"]:
            raise ValueError(f"页面范围无效：{page}")
        pages.append(page)
    return pages


def page_for(index: int, pages: list[dict]) -> dict:
    for page in pages:
        if page["first"] <= index <= page["last"]:
            return page
    raise ValueError(f"句子没有页面：{index}")


def build_shots(groups: list[str], pages: list[dict], timeline: list[dict] | None, host_at: set[int], host_source: str, host_audio_dir: str) -> list[dict]:
    if timeline is not None and len(timeline) != len(groups):
        raise ValueError("timeline 数量必须与 groups 数量一致")
    shots = []
    for index, spoken in enumerate(groups):
        page = page_for(index, pages)
        timing = timeline[index] if timeline else {}
        host = index in host_at
        shots.append({
            "index": index,
            "page": page["n"],
            "start": timing.get("start"),
            "end": timing.get("end"),
            "spoken": spoken,
            "performance": "",
            "onscreen": "",
            "visual": "",
            "host": host,
            "host_source": host_source if host else "",
            "host_audio": f"{host_audio_dir}/group-{index:03d}.wav" if host and host_audio_dir else "",
            "host_rect": None,
        })
    return shots


def build_plan(source: Path, title: str, speaker: str, speaker_name: str, template_id: str, pages: list[dict], timeline: list[dict] | None, host_at: set[int], host_source: str = "", host_audio_dir: str = "") -> dict:
    groups = read_groups(source)
    pages = normalize_pages(pages, groups)
    shots = build_shots(groups, pages, timeline, host_at, host_source, host_audio_dir)
    sections = [
        {
            "id": f"s{page['n']:02d}",
            "title": page["heading"],
            "first": page["first"],
            "last": page["last"],
            "bullets": [
                {"text": "、".join(build.get("words", [])), "at": build["at"], "concl": bool(build.get("concl", False))}
                for build in page.get("builds", []) if build.get("words")
            ],
        }
        for page in pages
    ]
    return {
        "schema": "beeflow/lecture-plan/v1",
        "title": title,
        "source": {"file": str(source), "sha256": sha256(source)},
        "template": {"library_id": template_id, "file": "", "sha256": ""},
        "speaker": {"id": speaker, "name": speaker_name},
        "groups": groups,
        "sections": sections,
        "pages": pages,
        "shots": shots,
        "audio_timeline": timeline or [],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--title", default="")
    parser.add_argument("--speaker", default="")
    parser.add_argument("--speaker-name", default="")
    parser.add_argument("--template-id", default="")
    parser.add_argument("--page-plan", type=Path)
    parser.add_argument("--timeline", type=Path)
    parser.add_argument("--sentences-per-page", type=int, default=4)
    parser.add_argument("--host-at", default="")
    parser.add_argument("--host-source", default="")
    parser.add_argument("--host-audio-dir", default="")
    args = parser.parse_args(argv)
    groups = read_groups(args.source)
    if args.page_plan:
        page_rows = json.loads(args.page_plan.read_text(encoding="utf-8"))
    else:
        page_rows = auto_pages(groups, max(1, args.sentences_per_page))
    timeline = json.loads(args.timeline.read_text(encoding="utf-8")) if args.timeline else None
    host_at = {int(x) for x in args.host_at.split(",") if x.strip()}
    plan = build_plan(args.source, args.title, args.speaker, args.speaker_name, args.template_id, page_rows, timeline, host_at, args.host_source, args.host_audio_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(args.out), "groups": len(plan["groups"]), "pages": len(plan["pages"]), "shots": len(plan["shots"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

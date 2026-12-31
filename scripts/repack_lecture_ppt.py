#!/usr/bin/env python3
"""在保留粉笔模板和原文配图的前提下，重排课件页面。

这是生成链路的保底重排器。它只操作 PPTX 的 OOXML 包，不引入 BeeMedia，
并把旧版 Claude 结构化计划中确定的 13 个章节重新编排为独立交付文件。
"""
from __future__ import annotations

import argparse
import html
import re
import zipfile
from pathlib import Path


DEFAULT_KEEP = [1, 2, 3, 6, 8, 10, 12, 13, 15, 16, 17, 18, 19]

RENAME = {
    2: {"网络内容": "网络内容 · 场域", "人工智能": "人工智能 · 变量"},
    3: {"课程边界与基础定位": "划清边界，不止于实务"},
    6: {"知识与能力目标": "贴合学情，确立三维目标"},
    8: {"媒介即讯息与推荐书单": "基本理论与概念破冰"},
    10: {"让理论面对最新内容": "用动态案例更新教材"},
    12: {"教材、任务单与动漫微课": "教材、任务单与微课"},
    13: {"案例分析如何解释理论": "理论+实践，先分析再动手"},
    15: {"AI协同": "任务落地与AI协同"},
    16: {"用作品检验传播能力": "全面转向作品化考核"},
    17: {"协同共建与真实成效": "协同共建，形成课程特色"},
    18: {"短板与下一步改革": "看见短板，持续改进"},
}


def replace_text(xml: bytes, old: str, new: str) -> bytes:
    old_tag = f"<a:t>{html.escape(old)}</a:t>".encode()
    new_tag = f"<a:t>{html.escape(new)}</a:t>".encode()
    return xml.replace(old_tag, new_tag)


def rewrite_slide(xml: bytes, old_no: int, new_no: int, total: int) -> bytes:
    for old, new in RENAME.get(old_no, {}).items():
        xml = replace_text(xml, old, new)
    xml = re.sub(rb"<a:t>\d{2} / 19</a:t>", f"<a:t>{new_no:02d} / {total}</a:t>".encode(), xml)
    return xml


def repack(source: Path, output: Path, keep: list[int]) -> None:
    with zipfile.ZipFile(source, "r") as zin:
        data = {name: zin.read(name) for name in zin.namelist()}
    total = len(keep)
    # 复制全部未改动 parts，旧的未引用 slide parts 留在包中作为版本兼容数据。
    out_data = dict(data)
    for new_no, old_no in enumerate(keep, 1):
        out_data[f"ppt/slides/slide{new_no}.xml"] = rewrite_slide(data[f"ppt/slides/slide{old_no}.xml"], old_no, new_no, total)
        old_rel = f"ppt/slides/_rels/slide{old_no}.xml.rels"
        new_rel = f"ppt/slides/_rels/slide{new_no}.xml.rels"
        if old_rel in data:
            out_data[new_rel] = data[old_rel]

    pres_xml = data["ppt/presentation.xml"].decode("utf-8-sig")
    sld_ids = "".join(f'<p:sldId id="{255 + i}" r:id="rIdNew{i}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" />' for i in range(1, total + 1))
    pres_xml = re.sub(r"<p:sldIdLst>.*?</p:sldIdLst>", f"<p:sldIdLst>{sld_ids}</p:sldIdLst>", pres_xml, flags=re.S)
    out_data["ppt/presentation.xml"] = pres_xml.encode("utf-8")

    rel_xml = data["ppt/_rels/presentation.xml.rels"].decode("utf-8-sig")
    rel_xml = re.sub(r"<Relationship Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide\"[^>]*/>", "", rel_xml)
    insert = "".join(f'<Relationship Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="/ppt/slides/slide{i}.xml" Id="rIdNew{i}" />' for i in range(1, total + 1))
    rel_xml = rel_xml.replace("</Relationships>", insert + "</Relationships>")
    out_data["ppt/_rels/presentation.xml.rels"] = rel_xml.encode("utf-8")
    if "docProps/app.xml" in out_data:
        app = out_data["docProps/app.xml"].decode("utf-8-sig")
        app = re.sub(r"<Slides>\d+</Slides>", f"<Slides>{total}</Slides>", app)
        out_data["docProps/app.xml"] = app.encode("utf-8")

    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, blob in out_data.items():
            zout.writestr(name, blob)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    repack(args.source, args.output, DEFAULT_KEEP)
    print({"output": str(args.output), "slides": len(DEFAULT_KEEP), "kept": DEFAULT_KEEP})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


#!/usr/bin/env python3
"""从旧版 Claude/BeeMedia 讲稿格式生成 BeeFlow 课件计划。

输入是 19 段已经生成并锁定的 PM 旁白和真实时长清单。脚本把旁白拆成句子，
把章节、要点、结论绑定到句子，再按实际音频建立秒级和帧级时间轴。它不改写
旁白，不依赖 BeeMedia 或 BeeModel。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from lecture_markdown import parse, spoken_text, split_sentences


PAGE_DEFS = [
    ("课程导入", "open", "说课课程", "媒体与传播基础", [1], []),
    ("文件思想与课程支点", "trio", "政策与行业", "文件思想与六个支点", [2, 3], [
        ("文化自信", "根", False, "文化自信是根"),
        ("创新创造", "魂", False, "创新创造是魂"),
        ("两个效益", "尺", False, "两个效益是尺"),
        ("网络内容", "场域", False, "网络内容是场域"),
        ("人工智能", "变量", False, "人工智能是变量"),
    ]),
    ("课程设置与基础定位", "pair", "课程定位", "划清边界，不止于实务", [4, 5], [
        ("课程边界", "专业基础", False, "专业基础与媒介素养奠基课"),
        ("本课重点", "传播逻辑与判断", True, "为什么传播、向谁传播、守什么底线"),
    ]),
    ("课程目标与学情", "trio", "课程目标", "贴合学情，确立三维目标", [6, 7], [
        ("知识目标", "核心概念", False, "知识目标"),
        ("能力目标", "案例与策划", False, "能力目标"),
        ("素质目标", "价值与审美", True, "素质目标"),
    ]),
    ("理论破冰与教材内容", "image", "课程内容", "基本理论与概念破冰", [8, 9], [
        ("媒介即讯息", "理论破冰", False, "媒介即讯息"),
        ("推荐书单", "理解媒介与传播学", False, "推荐书单"),
        ("课程衔接", "重点讲授第1至3章", True, "重点讲授第1至3章"),
    ]),
    ("动态案例更新", "image", "课程内容", "用动态案例更新教材", [10, 11], [
        ("热点案例", "红果短剧与优质内容", False, "红果短剧"),
        ("专业分析", "提升媒介素养", True, "用专业视角分析最新热点"),
    ]),
    ("教学资源", "image", "教学资源", "教材、任务单与微课", [12], [
        ("线下资源", "教材与小组任务单", False, "线下以教材为基础"),
        ("线上资源", "多平台优质内容", False, "微信、抖音、小红书、B站"),
        ("动漫微课", "阶段复盘与反复回看", True, "动漫版老师"),
    ]),
    ("教学组织", "image", "教学组织", "理论+实践，先分析再动手", [13], [
        ("案例切片", "选题、剪辑、图文与情绪", False, "选题、剪辑、图文适配、情绪价值"),
        ("紧扣原理", "用热点解释传播效果", True, "全程紧扣传播学原理"),
    ]),
    ("任务落地与AI协同", "trio", "教学组织", "任务落地与AI协同", [14], [
        ("小组任务", "图文、脚本与评论", False, "小组任务"),
        ("AI协同", "草图探索", False, "AI工具辅助选题发散"),
        ("人的判断", "立意、事实、伦理", True, "人定立意、人核事实、人把伦理"),
    ]),
    ("考核评价", "pair", "考核评价", "全面转向作品化考核", [15, 16], [
        ("图文策划", "60分", False, "图文策划作品占60分"),
        ("网络评论", "40分", False, "网络评论占40分"),
        ("增值评价", "修改迭代", True, "修改迭代"),
    ]),
    ("教学团队与课程特色", "trio", "团队与成效", "协同共建，形成课程特色", [17], [
        ("协同共建", "行业规范", False, "专任教师与兼职教师协同共建"),
        ("课程成效", "叙事、辨别与表达", False, "叙事结构、信息辨别与公域表达分寸"),
        ("特色创新", "价值、思辨、表达、审美", True, "价值—思辨—表达—审美"),
    ]),
    ("存在问题与改革思路", "risk", "持续改进", "看见短板，持续改进", [18], [
        ("以赛促练", "作品质量", False, "以赛促练"),
        ("AI训练", "课时有限", False, "AI赋能新媒体内容制作无法展开训练"),
        ("下一步", "完善作品档案", True, "持续完善跨学期作品档案"),
    ]),
    ("结课", "end", "传播者", "把传播逻辑留下来", [19], [
        ("传播逻辑", "面对谁、通过什么媒介", True, "我的说课到此结束"),
    ]),
]

IMAGE_MAP = [
    {"id": "entertainment-until-death", "source": "artifacts/runs/pm-chalk-12-new-doc-v1/source/images/image1.png", "page": 5, "purpose": "《娱乐至死》书籍配图", "box": [770, 230, 430, 340]},
    {"id": "red-fruit-short-drama", "source": "artifacts/runs/pm-chalk-12-new-doc-v1/source/images/image2.jpeg", "page": 6, "purpose": "红果短剧热点案例配图", "box": [770, 205, 430, 420]},
    {"id": "pm-micro-course", "source": "artifacts/runs/pm-chalk-12-new-doc-v1/source/images/image3.png", "page": 7, "purpose": "PM动漫微课示例", "box": [755, 235, 465, 315]},
    {"id": "company-theme-park", "source": "artifacts/runs/pm-chalk-12-new-doc-v1/source/images/image4.png", "page": 8, "purpose": "案例分析配图", "box": [750, 205, 470, 410]},
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def split_segment(text: str) -> list[str]:
    return split_sentences(text)


def load_docx_paragraphs(path: Path) -> list[str]:
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    return ["".join(node.text or "" for node in p.iter(ns + "t")).strip() for p in root.findall(".//" + ns + "body/" + ns + "p") if "".join(node.text or "" for node in p.iter(ns + "t")).strip()]


def phrase_time(phrase: str, segment_text: str, seg_start: float, seg_seconds: float) -> float:
    """用短语在实际旁白段中的字符位置估算要点出现时间。"""
    clean = lambda s: re.sub(r"\s+", "", s)
    hay, needle = clean(segment_text), clean(phrase)
    idx = hay.find(needle)
    if idx < 0:
        return seg_start
    return seg_start + seg_seconds * (idx / max(1, len(hay)))


def find_phrase_time(phrase: str, segment_ids: list[int], segments: list[dict], seg_times: list[tuple[float, float]]) -> float | None:
    for sid in segment_ids:
        segment = segments[sid - 1]
        clean = re.sub(r"\s+", "", segment["text"])
        if re.sub(r"\s+", "", phrase) in clean:
            start, _ = seg_times[sid - 1]
            return phrase_time(phrase, segment["text"], start, float(segment["seconds"]))
    return None


def build_markdown(segments: list[dict]) -> str:
    lines: list[str] = []
    for title, _, _, _, seg_ids, bullets in PAGE_DEFS:
        lines.append(f"# {title}")
        for sid in seg_ids:
            lines.append(segments[sid - 1]["text"])
        for left, right, concl, _ in bullets:
            lines.append(("★ " if concl else "- ") + (left + " · " + right if right else left))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-docx", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    segments = manifest["segments"]
    # 旁白清单必须能在当前 DOCX 中找到，避免拿错批次或只凭旧计划重排。
    docx_paragraphs = load_docx_paragraphs(args.source_docx)
    docx_body = "".join(docx_paragraphs[2:])
    normalize = lambda value: re.sub(r"[\s•·]", "", value)
    if normalize(docx_body) != normalize("".join(seg["text"] for seg in segments)):
        raise SystemExit("PM 旁白清单与当前 DOCX 正文不一致")
    markdown = build_markdown(segments)
    md_path = out / "课件讲稿-粉笔格式-v1.md"
    md_path.write_text(markdown, encoding="utf-8")
    parsed = parse(markdown)
    if len(parsed) != len(PAGE_DEFS):
        raise SystemExit(f"章节数不符：{len(parsed)}")
    source_plain = "".join(seg["text"] for seg in segments)
    parsed_plain = spoken_text(parsed)
    if re.sub(r"\s+", "", source_plain) != re.sub(r"\s+", "", parsed_plain):
        raise SystemExit("结构化讲稿与原旁白字符不一致")

    # 实际音频段起止。暂停属于段尾，因此下一段从上一段结束加 pause_after 开始。
    seg_times = []
    cursor = 0.0
    for seg in segments:
        start, end = cursor, cursor + float(seg["seconds"])
        seg_times.append((start, end))
        cursor = end + float(seg.get("pause_after", 0.0))

    # 逐段拆句并估算句子时间，严格保留句子文本。
    groups, timeline, seg_sentence_ranges = [], [], []
    for si, seg in enumerate(segments):
        ss = split_segment(seg["text"])
        if not ss:
            continue
        first = len(groups)
        start, end = seg_times[si]
        clean_total = max(1, len(re.sub(r"\s+", "", seg["text"])))
        pos = 0
        for sentence in ss:
            clean_sentence = re.sub(r"\s+", "", sentence)
            found = re.sub(r"\s+", "", seg["text"]).find(clean_sentence, pos)
            found = pos if found < 0 else found
            s0 = start + float(seg["seconds"]) * found / clean_total
            s1 = start + float(seg["seconds"]) * (found + len(clean_sentence)) / clean_total
            groups.append(sentence)
            timeline.append({"index": len(groups) - 1, "segment": si + 1, "start": round(s0, 3), "end": round(max(s1, s0 + 0.1), 3), "spoken": sentence})
            pos = found + len(clean_sentence)
        seg_sentence_ranges.append((first, len(groups) - 1))

    # 章节边界按实际旁白段定义，和 13 页视觉计划一致。
    pages = []
    sections = []
    for n, (title, role, eyebrow, heading, seg_ids, bullet_defs) in enumerate(PAGE_DEFS, 1):
        first = seg_sentence_ranges[seg_ids[0] - 1][0]
        last = seg_sentence_ranges[seg_ids[-1] - 1][1]
        bullets = []
        for left, right, concl, phrase in bullet_defs:
            at = next((i for i in range(first, last + 1) if phrase in groups[i]), None)
            if at is None:
                # 先用章节中短语的音频估计位置，再回退到章节首句。
                at = first
            bullets.append({"text": (left + " · " + right).strip(" ·"), "at": at, "concl": bool(concl), "phrase": phrase})
        build_rows = []
        for b in bullets:
            t = find_phrase_time(b.get("phrase", ""), seg_ids, segments, seg_times)
            if t is None:
                t = timeline[b["at"]]["start"]
            build_rows.append({"at": b["at"], "at_seconds": t, "words": [x for x in b["text"].split(" · ") if x], "concl": b["concl"]})
        image_rows = []
        for image in IMAGE_MAP:
            if image["page"] == n:
                image_rows.append({"id": image["id"], "at": first, "box": image["box"], "fit": "contain", "alt": image["purpose"]})
        pages.append({"n": n, "role": role, "first": first, "last": last, "origin": {"open": 1, "trio": 7, "pair": 3, "image": 3, "three": 2, "goal": 13, "risk": 3, "end": 13}.get(role, 3), "eyebrow": eyebrow, "heading": heading, "start": round(timeline[first]["start"] * 24), "end": round((timeline[last]["end"] + (3.0 if n == len(PAGE_DEFS) else 0.0)) * 24), "builds": build_rows, "notes": [title], "images": image_rows})
        sections.append({"id": f"s{n:02d}", "title": title, "first": first, "last": last, "bullets": [{"text": b["text"], "at": b["at"], "concl": b["concl"]} for b in bullets]})

    shots = []
    for i, sentence in enumerate(groups):
        page = next(p for p in pages if p["first"] <= i <= p["last"])
        shots.append({"index": i, "page": page["n"], "start": timeline[i]["start"], "end": timeline[i]["end"], "spoken": sentence, "performance": "自然讲解，章节边界留出停顿", "onscreen": "", "visual": page["heading"], "host": page["role"] in {"open", "end"}, "host_source": "pm" if page["role"] in {"open", "end"} else "", "host_audio": "", "host_rect": None, "template_page": page["origin"]})

    template = next((candidate for candidate in [
        Path("workspace/batches/20261230-multi-lecture-02/artifacts/source/ppt-master-04/original/ppt-master-examples/examples/ppt169_teachers_day_chalkboard/exports/ppt169_teachers_day_chalkboard_native_charts_tables.pptx"),
        Path("workspace/batches/20261229-multi-lecture-01/artifacts/source/ppt-master-04/original/ppt-master-examples/examples/ppt169_teachers_day_chalkboard/exports/ppt169_teachers_day_chalkboard_native_charts_tables.pptx"),
    ] if candidate.exists()), None)
    if template is None:
        raise SystemExit("找不到粉笔写下的节日模板")
    plan = {"schema": "beeflow/lecture-plan/v1", "title": "媒体与传播基础说课", "source": {"file": str(args.source_docx), "sha256": sha256(args.source_docx)}, "template": {"library_id": "ppt-master-ppt169-teachers-day-chalkboard", "file": str(template), "sha256": sha256(template)}, "speaker": {"id": "pm", "name": "彭玫"}, "groups": groups, "sections": sections, "pages": pages, "shots": shots, "audio_timeline": timeline, "image_map": IMAGE_MAP, "narration_segments": seg_times, "format": {"name": "beemedia-lecture-markdown-compatible", "rules": ["# 章节", "普通文字为旁白", "- 为要点", "★ 为结论", "要点按句子锚点出现"]}}
    plan_path = out / "lecture_plan_claude_v1.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 旧版板书脚本把 at/start/end 写成 24fps 帧号。标准计划保留句子编号，
    # 渲染计划单独转换为帧号，避免 PPT 和旁白各自再发明一套时间线。
    render_path = out / "page-plan-claude-v1.json"
    render_pages = json.loads(json.dumps(pages, ensure_ascii=False))
    for page in render_pages:
        for build in page.get("builds", []):
            build["at"] = round(float(build.get("at_seconds", 0.0)) * 24)
            build.pop("at_seconds", None)
        page["start"] = round(float(timeline[page["first"]]["start"]) * 24)
        page["end"] = round(float(timeline[page["last"]]["end"]) * 24)
    render_template = dict(plan["template"])
    render_template["file"] = "artifacts/source/ppt-master-04/original/ppt-master-examples/examples/ppt169_teachers_day_chalkboard/exports/ppt169_teachers_day_chalkboard_native_charts_tables.pptx"
    render_path.write_text(json.dumps({"title": plan["title"], "template": render_template, "image_map": IMAGE_MAP, "pages": render_pages}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"markdown": str(md_path), "plan": str(plan_path), "render_plan": str(render_path), "groups": len(groups), "pages": len(pages), "duration": round(cursor, 3)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


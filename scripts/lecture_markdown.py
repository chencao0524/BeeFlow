#!/usr/bin/env python3
"""BeeFlow 自有的旧版课件讲稿格式解析器。

格式约定来自 BeeMedia 旧版课件流程，但实现不依赖 BeeMedia：

    # 章节标题
    普通文字是必须保留的旁白。
    - 课件要点
    ★ 结论或重点

要点不进入旁白。它们按顺序绑定到章节中最相近的旁白句子，供页面和视频
在对应时间点显示。解析结果只包含纯文本和句子编号，时间由实际音频再写入。
"""
from __future__ import annotations

import re

CORE = re.compile(r"[一-鿿A-Za-z0-9]")
TOK = re.compile(r"[A-Za-z]+|[0-9]+|[一-鿿]")


def core(text: str) -> str:
    return "".join(CORE.findall(text or ""))


def split_sentences(text: str) -> list[str]:
    """按旧版句末规则拆句，并保持原文字符不改。"""
    return [x.strip() for x in re.findall(r"[^。！？!?；;]+[。！？!?；;”’」]*", text or "") if core(x)]


def _bigrams(text: str) -> set[str]:
    text = core(text)
    return {text[i:i + 2] for i in range(len(text) - 1)} or {text}


def _match_trailing(sentences: list[str], bullets: list[dict], offset: int = 0) -> None:
    """把章节末尾的要点按顺序绑定到最相近的句子。"""
    prev = 0
    for i, bullet in enumerate(bullets):
        bg = _bigrams(bullet["text"])
        best, score = min(prev, max(0, len(sentences) - 1)), -1.0
        for k in range(prev, len(sentences)):
            value = len(bg & _bigrams(sentences[k])) / max(1, len(bg))
            if value > score + 1e-9:
                best, score = k, value
        if score <= 0:
            best = min(prev + (1 if i else 0), max(0, len(sentences) - 1))
        bullet["at_sentence"] = offset + best
        prev = best


def parse(document: str) -> list[dict]:
    """解析课件讲稿格式。

    返回的 section 包含 title、sentences 和 bullets。sentences 只来自普通文字，
    因此可用它检查原稿字符是否完整保留。
    """
    sections: list[dict] = []
    in_fence = False
    for raw in (document or "").splitlines():
        line = raw.strip()
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if not line:
            continue
        if line.startswith("#"):
            sections.append({"title": line.lstrip("#").strip(), "items": [], "bullets": []})
            continue
        if not sections:
            sections.append({"title": "", "items": [], "bullets": []})
        if line[0] in "-•·" and len(line) > 1:
            bullet = {"text": line[1:].strip(), "concl": False}
            sections[-1]["items"].append(("B", bullet))
            sections[-1]["bullets"].append(bullet)
        elif line[0] in "★☆*" and len(line) > 1:
            bullet = {"text": line[1:].strip(), "concl": True}
            sections[-1]["items"].append(("B", bullet))
            sections[-1]["bullets"].append(bullet)
        else:
            sections[-1]["items"].append(("S", line))

    out: list[dict] = []
    global_sentence = 0
    for section in sections:
        spoken = "".join(value for kind, value in section["items"] if kind == "S")
        sentences = split_sentences(spoken)
        if not sentences:
            continue
        # 计算普通文字中的偏移。写在对应句子前面的要点直接绑定，
        # 章节末尾的要点延后用相似度绑定。
        ends, pos = [], 0
        for sentence in sentences:
            found = spoken.find(sentence, pos)
            pos = (found if found >= 0 else pos) + len(sentence)
            ends.append(pos)
        trailing: list[dict] = []
        cursor = 0
        for kind, value in section["items"]:
            if kind != "B":
                continue
            # 以要点在原 markdown 中出现的位置为准，找它前面的普通文字长度。
            # 由于 items 已经保留顺序，累计普通文本长度即可。
            # 先通过直接查找的方式处理放在句子后的要点。
            pass
        spoken_len = 0
        for kind, value in section["items"]:
            if kind == "S":
                spoken_len += len(value)
                continue
            if spoken_len < len(spoken):
                at = next((i for i, end in enumerate(ends) if end > spoken_len), len(ends) - 1)
                value["at_sentence"] = global_sentence + at
            else:
                trailing.append(value)
        if trailing:
            _match_trailing(sentences, trailing, global_sentence)
        section_out = {
            "title": section["title"],
            "sentences": sentences,
            "bullets": [dict(x) for x in section["bullets"]],
            "first": global_sentence,
            "last": global_sentence + len(sentences) - 1,
        }
        out.append(section_out)
        global_sentence += len(sentences)
    return out


def spoken_text(sections: list[dict]) -> str:
    return "".join(sentence for section in sections for sentence in section["sentences"])


def as_plain_text(sections: list[dict]) -> str:
    return "\n".join(sentence for section in sections for sentence in section["sentences"]) + "\n"


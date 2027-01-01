#!/usr/bin/env python3
"""Standalone Qinghe legacy-style renderer.

This entry intentionally bypasses production_pipeline.py and the current
generic-card renderer. It renders narration-driven frames directly, adds the
archived Qinghe brand layer, and composites the existing full-sentence host
clips only at the planned semantic beats.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "workspace/assets/brand/qinghe-radio/v2/定位层/蜂羽映境与青禾-视频-9x16-月白.png"
FONT_PATH = "/System/Library/AssetsV2/com_apple_MobileAsset_Font8/86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc"
FONT_INDEX = 3
DIN_PATH = "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf"


LEGACY_PLANS = {
    "video-01": {
        "theme": "violet",
        "music": "templates/video-01-hf-wall/sound.wav",
        "host_shots": {1: "qinghe-rerun-01-video-01-host-01", 7: "qinghe-rerun-01-video-01-host-07"},
        "shots": [
            {"layout": "question", "accent": "#d8ff4e", "lines": ["明年国补继续？", "先别把它理解成\"什么都能补\""]},
            {"layout": "notice", "accent": "#ffb3db", "lines": ["官方通知", "2027 年继续实施并优化"], "badge": "两新政策"},
            {"layout": "three", "accent": "#91f4ff", "lines": ["按品类", "按条件", "有上限"]},
            {"layout": "route", "accent": "#ffc46b", "lines": ["能不能领", "地区细则 · 参与商家 · 官方入口"]},
            {"layout": "check", "accent": "#a9f5d2", "lines": ["买前四查", "目录 · 比例上限 · 开放时间 · 官方入口"]},
            {"layout": "equation", "accent": "#ff8fb6", "lines": ["政策继续 ≠", "所有商品自动补贴"]},
            {"layout": "share", "accent": "#d8ff4e", "lines": ["先查清楚", "再下单"]},
        ],
    },
    "video-02": {
        "theme": "teal",
        "music": "templates/video-02-hf-trains/sound.wav",
        "host_shots": {1: "qinghe-rerun-01-video-02-host-01", 6: "qinghe-rerun-01-video-02-host-06"},
        "shots": [
            {"layout": "fuel", "accent": "#ffd16a", "lines": ["油价预计上调", "最终价格吗？"]},
            {"layout": "calendar", "accent": "#7df1dc", "lines": ["每 10 个工作日调整", "发布日 24 时生效"]},
            {"layout": "gauge", "accent": "#ffb167", "lines": ["不足 50 元 / 吨", "这一轮可能不调"]},
            {"layout": "split", "accent": "#8dd7ff", "lines": ["按行程决定", "不为预计盲目排队"]},
            {"layout": "official", "accent": "#ffd16a", "lines": ["最终价格", "以官方公告为准"]},
            {"layout": "loop", "accent": "#7df1dc", "lines": ["先看机制", "再看公告，按行程决定"]},
        ],
    },
}


def run(cmd: list[str], *, cwd: Path = ROOT) -> None:
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout)[-4000:])


def font(size: int, din: bool = False) -> ImageFont.FreeTypeFont:
    path = DIN_PATH if din else FONT_PATH
    return ImageFont.truetype(path, size, index=0 if din else FONT_INDEX)


def lerp(a: float, b: float, x: float) -> float:
    x = max(0.0, min(1.0, x))
    x = x * x * (3.0 - 2.0 * x)
    return a + (b - a) * x


def hexrgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


def alpha_color(value: str, alpha: int = 255) -> tuple[int, int, int, int]:
    return (*hexrgb(value), alpha)


def rounded(draw: ImageDraw.ImageDraw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def text_center(im: Image.Image, xy: tuple[float, float], text: str, size: int, fill="#fff9eb", *, din=False, stroke=0):
    d = ImageDraw.Draw(im)
    box = d.textbbox((0, 0), text, font=font(size, din), stroke_width=stroke)
    d.text((xy[0] - (box[2] - box[0]) / 2, xy[1] - (box[3] - box[1]) / 2), text,
           font=font(size, din), fill=fill, stroke_width=stroke,
           stroke_fill="#081624" if stroke else None)


def text_left(im: Image.Image, xy: tuple[float, float], text: str, size: int, fill="#fff9eb", *, din=False):
    ImageDraw.Draw(im).text(xy, text, font=font(size, din), fill=fill)


def fit_text_center(im: Image.Image, xy: tuple[float, float], text: str, size: int, max_width: int,
                    fill="#fff9eb", *, din=False, min_size=16, stroke=0):
    """Old Qinghe captions/headings shrink to the available line width."""
    d = ImageDraw.Draw(im)
    n = int(size)
    while n > min_size and d.textbbox((0, 0), text, font=font(n, din), stroke_width=stroke)[2] > max_width:
        n -= 1
    box = d.textbbox((0, 0), text, font=font(n, din), stroke_width=stroke)
    d.text((xy[0] - (box[2] - box[0]) / 2, xy[1] - (box[3] - box[1]) / 2), text,
           font=font(n, din), fill=fill, stroke_width=stroke,
           stroke_fill="#081624" if stroke else None)


def fit_text_left(im: Image.Image, xy: tuple[float, float], text: str, size: int, max_width: int,
                  fill="#fff9eb", *, din=False, min_size=16, stroke=0):
    d = ImageDraw.Draw(im)
    n = int(size)
    while n > min_size and d.textbbox((0, 0), text, font=font(n, din), stroke_width=stroke)[2] > max_width:
        n -= 1
    d.text(xy, text, font=font(n, din), fill=fill, stroke_width=stroke,
           stroke_fill="#081624" if stroke else None)


def background(theme: str, t: float) -> Image.Image:
    w, h = 1080, 1920
    palettes = {
        "violet": ("#120d2b", "#25133c", "#8c4ff0"),
        "teal": ("#062328", "#103d3c", "#35d8c5"),
        "rose": ("#2a101d", "#4a1c32", "#ff5f93"),
        "amber": ("#281a0b", "#4d2c0e", "#ffb347"),
        "blue": ("#07182d", "#123d67", "#3e9cff"),
        "gold": ("#231a08", "#52340d", "#ffd16a"),
        "coral": ("#321617", "#642a31", "#ff8166"),
        "indigo": ("#101638", "#202c61", "#9ca8ff"),
    }
    top, bottom, glow = palettes.get(theme, palettes["teal"])
    im = Image.new("RGB", (w, h), hexrgb(top))
    d = ImageDraw.Draw(im)
    a, b = hexrgb(top), hexrgb(bottom)
    for y in range(0, h, 12):
        q = y / h
        c = tuple(round(a[i] * (1 - q) + b[i] * q) for i in range(3))
        d.rectangle((0, y, w, y + 12), fill=c)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    cx = 570 + math.sin(t * 0.55) * 250
    cy = 720 + math.cos(t * 0.34) * 180
    for r, alpha in [(520, 10), (380, 14), (240, 20)]:
        ld.ellipse((cx - r, cy - r, cx + r, cy + r), fill=alpha_color(glow, alpha))
    for i in range(24):
        x = (i * 131 + t * (14 + i % 4)) % 1160 - 40
        y = 170 + ((i * 97) % 1450)
        r = 2 + (i % 3)
        ld.ellipse((x - r, y - r, x + r, y + r), fill=alpha_color(glow if i % 2 else "#ffffff", 36))
    im = Image.alpha_composite(im.convert("RGBA"), layer)
    d = ImageDraw.Draw(im)
    # Editorial rules echo the archived Qinghe frame language.
    for y in (250, 1510, 1660):
        d.line((76, y, 1004, y), fill=(255, 255, 255, 42), width=2)
    d.line((92, 250, 92, 1510), fill=alpha_color(glow, 70), width=3)
    return im


def chip(im: Image.Image, xy: tuple[float, float], text: str, color: str, *, width: int | None = None):
    d = ImageDraw.Draw(im)
    f = font(34)
    box = d.textbbox((0, 0), text, font=f)
    w = width or (box[2] - box[0] + 44)
    h = 58
    x, y = xy
    rounded(d, (x - w / 2, y - h / 2, x + w / 2, y + h / 2), 29, alpha_color(color, 215), outline=(255, 255, 255, 110), width=2)
    text_center(im, xy, text, 34, "#071724")


def draw_icon(im: Image.Image, kind: str, xy: tuple[float, float], size: int, color: str):
    d = ImageDraw.Draw(im)
    x, y = xy
    c = alpha_color(color, 240)
    if kind == "cart":
        d.rounded_rectangle((x - size * .42, y - size * .25, x + size * .34, y + size * .22), radius=12, outline=c, width=8)
        d.line((x - size * .52, y - size * .4, x - size * .42, y - size * .25), fill=c, width=8)
        d.ellipse((x - size * .25, y + size * .28, x - size * .1, y + size * .43), fill=c)
        d.ellipse((x + size * .16, y + size * .28, x + size * .31, y + size * .43), fill=c)
    elif kind == "fuel":
        d.rounded_rectangle((x - size * .28, y - size * .44, x + size * .2, y + size * .43), radius=12, outline=c, width=8)
        d.rectangle((x - size * .16, y - size * .2, x + size * .08, y + size * .03), outline=c, width=6)
        d.line((x + size * .2, y - size * .3, x + size * .48, y - size * .08, x + size * .48, y + size * .34), fill=c, width=8)
    elif kind == "file":
        d.rounded_rectangle((x - size * .33, y - size * .43, x + size * .33, y + size * .43), radius=10, outline=c, width=7)
        d.line((x - size * .18, y - size * .15, x + size * .2, y - size * .15), fill=c, width=6)
        d.line((x - size * .18, y + size * .05, x + size * .2, y + size * .05), fill=c, width=6)
        d.line((x - size * .18, y + size * .25, x + size * .1, y + size * .25), fill=c, width=6)
    elif kind == "check":
        d.ellipse((x - size * .42, y - size * .42, x + size * .42, y + size * .42), outline=c, width=7)
        d.line((x - size * .2, y, x - size * .02, y + size * .2, x + size * .27, y - size * .22), fill=c, width=9, joint="curve")


def draw_host(im: Image.Image, host_frame: Image.Image | None, xy=(760, 460), size=(292, 389), border="#d8ff4e", radius=24):
    if host_frame is None:
        return
    x, y = (int(round(xy[0])), int(round(xy[1])))
    w, h = (int(round(size[0])), int(round(size[1])))
    host = host_frame.convert("RGB").resize((w, h), Image.Resampling.LANCZOS).convert("RGBA")
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    host.putalpha(mask)
    im.alpha_composite(host, (x - w // 2, y - h // 2))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((x - w // 2, y - h // 2, x + w // 2, y + h // 2), radius=radius, outline=alpha_color(border, 240), width=5)


def visual(im: Image.Image, vid: str, shot: int, p: float, title_lines: list[str], accent: str):
    d = ImageDraw.Draw(im)
    theme = LEGACY_PLANS[vid]["theme"]
    cx = 548
    # persistent editorial topic marker
    topic = "国补判断清单" if vid == "video-01" else "油价机制三步"
    chip(im, (206, 312), topic, accent, width=250)
    if shot == 1 and vid == "video-01":
        # Keep the title left of the host window, as in the archived Qinghe layout.
        fit_text_left(im, (118, 650), title_lines[0], 78, 505, "#fff9eb", stroke=2)
        fit_text_left(im, (118, 770), title_lines[1], 44, 540, accent)
        draw_icon(im, "cart", (540, 1010), 190, accent)
        d.line((300, 1145, 790, 1145), fill=alpha_color(accent, 160), width=5)
        chip(im, (540, 1240), "不是所有商品自动打折", accent, width=470)
    elif shot == 2 and vid == "video-01":
        rounded(d, (130, 480, 900, 1235), 34, alpha_color("#f8f1df", 245), outline=alpha_color(accent, 220), width=5)
        d.polygon([(760, 480), (900, 620), (760, 620)], fill=alpha_color("#d9ceb4", 255))
        text_center(im, (515, 610), "国家发展改革委  ·  财政部", 34, "#29333a")
        text_center(im, (515, 760), "通知", 120, "#8a2352", stroke=1)
        text_center(im, (515, 950), "2027", 150, "#243943", din=True)
        chip(im, (515, 1110), "继续实施并优化", accent, width=350)
    elif shot == 3 and vid == "video-01":
        labels = [("家电", "cart"), ("汽车", "fuel"), ("家装", "file")]
        for i, (label, icon) in enumerate(labels):
            x = 250 + i * 285
            y = 760 + math.sin(p * math.pi + i) * 18
            rounded(d, (x - 115, y - 170, x + 115, y + 170), 28, alpha_color(accent if i == 1 else "#17354b", 225), outline=alpha_color(accent, 180), width=4)
            draw_icon(im, icon, (x, y - 30), 120, "#071724" if i == 1 else accent)
            text_center(im, (x, y + 105), label, 46, "#071724" if i == 1 else "#fff9eb")
        text_center(im, (540, 1310), "品类 · 条件 · 补助上限", 48, accent)
    elif shot == 4 and vid == "video-01":
        pts = [(230, 820), (540, 650), (840, 900)]
        for i, (x, y) in enumerate(pts):
            if i:
                d.line((pts[i - 1][0], pts[i - 1][1], x, y), fill=alpha_color(accent, 220), width=7)
            d.ellipse((x - 42, y - 42, x + 42, y + 42), fill=alpha_color(accent, 230), outline=(255, 255, 255, 180), width=4)
            text_center(im, (x, y), str(i + 1), 44, "#071724", din=True)
        for (x, y), label in zip(pts, ("地区细则", "参与商家", "官方入口")):
            text_center(im, (x, y + 105), label, 42, "#fff9eb")
        text_center(im, (540, 1250), "商家海报不能代替官方口径", 42, accent)
    elif shot == 5 and vid == "video-01":
        rows = ["商品在目录里", "补助比例和上限", "地区开放时间", "官方申报入口"]
        for i, label in enumerate(rows):
            y = 590 + i * 150
            prog = min(1.0, max(0.0, (p * 1.25 - i * .13)))
            d.rounded_rectangle((170, y - 48, 910, y + 48), radius=24, fill=alpha_color("#132a3d", 240), outline=alpha_color(accent, 130), width=3)
            d.ellipse((205, y - 25, 255, y + 25), outline=alpha_color(accent, 220), width=5)
            if prog > .2:
                d.line((220, y, 232, y + 12, 250, y - 17), fill=alpha_color(accent, 240), width=7)
            text_left(im, (290, y - 26), label, 43, "#fff9eb")
        text_center(im, (540, 1335), "四件事，先查清楚", 48, accent)
    elif shot == 6 and vid == "video-01":
        text_center(im, (540, 650), title_lines[0], 120, "#fff9eb", stroke=2)
        text_center(im, (540, 850), title_lines[1], 92, accent, stroke=1)
        d.line((230, 885, 850, 885), fill=alpha_color("#ff5c83", 235), width=13)
        d.line((260, 1050, 820, 1050), fill=alpha_color(accent, 210), width=6)
        text_center(im, (540, 1215), "规则继续，条件仍要核对", 46, "#fff9eb")
    elif shot == 7 and vid == "video-01":
        rounded(d, (150, 520, 930, 1190), 42, alpha_color("#12283a", 240), outline=alpha_color(accent, 220), width=5)
        draw_icon(im, "check", (300, 710), 150, accent)
        text_center(im, (590, 700), title_lines[0], 92, accent)
        text_center(im, (540, 900), title_lines[1], 78, "#fff9eb")
        d.line((245, 1020, 835, 1020), fill=alpha_color(accent, 160), width=4)
        text_center(im, (540, 1095), "发给准备买大件的家人", 40, "#cfe1e1")
    elif shot == 1 and vid == "video-02":
        draw_icon(im, "fuel", (290, 785), 205, accent)
        chip(im, (700, 620), "预计", accent, width=190)
        text_center(im, (620, 850), title_lines[0], 78, "#fff9eb", stroke=2)
        text_center(im, (620, 1010), title_lines[1], 66, accent)
        d.line((190, 1235, 890, 1235), fill=alpha_color(accent, 170), width=6)
        text_center(im, (540, 1320), "预计上调 ≠ 正式调价", 48, "#fff9eb")
    elif shot == 2 and vid == "video-02":
        x0, y0 = 170, 610
        for i in range(10):
            x = x0 + (i % 5) * 170
            y = y0 + (i // 5) * 190
            active = p > i / 12
            rounded(d, (x - 58, y - 66, x + 58, y + 66), 18, alpha_color(accent if active else "#163544", 220), outline=alpha_color(accent, 160), width=3)
            text_center(im, (x, y - 10), str(i + 1), 52, "#071724" if active else "#fff9eb", din=True)
            text_center(im, (x, y + 34), "工作日", 24, "#071724" if active else "#b6d2d2")
        d.line((175, 1120, 895, 1120), fill=alpha_color(accent, 220), width=6)
        text_center(im, (540, 1265), title_lines[1], 52, accent)
    elif shot == 3 and vid == "video-02":
        # Gauge with an animated pointer and a clear threshold.
        cx0, cy0, r = 540, 820, 280
        d.arc((cx0 - r, cy0 - r, cx0 + r, cy0 + r), 200, 340, fill=alpha_color("#355466", 210), width=28)
        d.arc((cx0 - r, cy0 - r, cx0 + r, cy0 + r), 200, 270, fill=alpha_color(accent, 240), width=28)
        angle = math.radians(200 + min(70, p * 95))
        d.line((cx0, cy0, cx0 + math.cos(angle) * (r - 15), cy0 + math.sin(angle) * (r - 15)), fill=alpha_color(accent, 250), width=12)
        d.ellipse((cx0 - 25, cy0 - 25, cx0 + 25, cy0 + 25), fill=alpha_color(accent, 250))
        text_center(im, (540, 820), "50", 124, accent, din=True)
        text_center(im, (540, 965), "元 / 吨", 42, "#fff9eb")
        text_center(im, (540, 1220), title_lines[1], 53, accent)
    elif shot == 4 and vid == "video-02":
        rounded(d, (120, 570, 500, 1210), 32, alpha_color("#15394b", 235), outline=alpha_color(accent, 190), width=4)
        rounded(d, (580, 570, 960, 1210), 32, alpha_color("#2b2442", 235), outline=alpha_color("#ff8ba8", 190), width=4)
        text_center(im, (310, 680), "今天正好出城", 46, accent)
        text_center(im, (770, 680), "只是看到热搜", 46, "#ff9fb3")
        d.line((205, 865, 415, 865), fill=alpha_color(accent, 220), width=8)
        d.polygon([(415, 865), (375, 840), (375, 890)], fill=alpha_color(accent, 220))
        d.line((665, 865, 875, 865), fill=alpha_color("#ff9fb3", 170), width=8)
        d.line((775, 805, 775, 925), fill=alpha_color("#ff9fb3", 210), width=12)
        text_center(im, (540, 1340), title_lines[1], 48, accent)
    elif shot == 5 and vid == "video-02":
        rounded(d, (160, 515, 920, 1230), 34, alpha_color("#fbf0d9", 242), outline=alpha_color(accent, 220), width=5)
        text_center(im, (540, 660), "国家发展改革委", 42, "#273943")
        text_center(im, (540, 790), "价格公告", 94, "#9b4f36")
        d.line((245, 900, 835, 900), fill=(80, 92, 99, 130), width=3)
        text_center(im, (540, 1030), "最终价格", 62, "#273943")
        chip(im, (540, 1140), "以公告为准", accent, width=260)
    elif shot == 6 and vid == "video-02":
        pts = [(210, 850), (540, 590), (870, 850)]
        for i, (x, y) in enumerate(pts):
            if i:
                d.line((pts[i - 1][0], pts[i - 1][1], x, y), fill=alpha_color(accent, 220), width=8)
            d.ellipse((x - 60, y - 60, x + 60, y + 60), fill=alpha_color(accent, 225), outline=(255, 255, 255, 180), width=4)
            text_center(im, (x, y), str(i + 1), 50, "#071724", din=True)
        for (x, y), label in zip(pts, ("看机制", "看公告", "按行程")):
            text_center(im, (x, y + 105), label, 42, "#fff9eb")
        text_center(im, (540, 1270), title_lines[1], 50, accent)


def segment_manifest(batch: Path, vid: str) -> tuple[Path, dict]:
    candidates = [
        batch / "artifacts/runs" / vid,
        batch / "artifacts/runs/qinghe-rerun-01" / vid,
        batch / "artifacts/runs/qinghe-legacy-direct-01" / vid,
    ]
    paths = []
    for root in candidates:
        paths.extend(root.glob("tts-output-pipeline-*/manifest.json"))
        paths.extend(root.glob("tts-output-*/manifest.json"))
        paths.extend(root.glob("tts/manifest.json"))
    paths = sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True)
    if not paths:
        raise FileNotFoundError(f"missing TTS manifest {vid}")
    p = paths[0]
    return p, json.loads(p.read_text(encoding="utf-8"))


def host_frames(path: Path) -> list[Image.Image]:
    # Use ffmpeg to extract host frames to a small disposable folder. This keeps
    # the legacy renderer independent of OpenCV and preserves the source clip.
    tmp = path.parent / (path.stem + "-frames")
    tmp.mkdir(exist_ok=True)
    # LTX may hallucinate a small subtitle strip at the bottom of an otherwise
    # clean host clip. The Qinghe scene plan carries the spoken text separately,
    # so crop that strip before compositing the host into the main frame.
    run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-vf", "crop=iw:ceil(ih*0.68):0:0,scale=384:512", str(tmp / "%05d.png")])
    files = sorted(tmp.glob("*.png"))
    return [Image.open(f).convert("RGBA") for f in files]


def load_host_plan(batch: Path, video_id: str, path: str | None) -> tuple[list[dict], str | None]:
    """Load the old per-segment host board when one was supplied.

    The historical renderer treated a host appearance as a scene decision. A
    missing plan keeps the old two-shot fallback for archived reruns, but the
    manifest records that fallback so it cannot be mistaken for the full
    scene-aware route.
    """
    candidates = []
    if path:
        candidates.append(Path(path) if Path(path).is_absolute() else ROOT / path)
    candidates.extend([
        batch / "docs" / video_id / "host_scene_plan.json",
        batch / "docs" / f"{video_id}-host_scene_plan.json",
        batch / "artifacts" / "source" / video_id / "host_scene_plan.json",
    ])
    for candidate in candidates:
        if not candidate.is_file():
            continue
        data = json.loads(candidate.read_text(encoding="utf-8"))
        segments = data.get("segments", data) if isinstance(data, dict) else data
        if not isinstance(segments, list):
            raise RuntimeError(f"host plan must contain a segments list: {candidate}")
        for item in segments:
            required = {"shot", "start_frame", "end_frame", "job", "placement"}
            missing = required - set(item)
            if missing:
                raise RuntimeError(f"host plan missing {sorted(missing)}: {candidate}")
            if int(item["end_frame"]) <= int(item["start_frame"]):
                raise RuntimeError(f"host plan has empty frame range: {item}")
            placement = item["placement"]
            if not isinstance(placement, dict) or "center" not in placement:
                raise RuntimeError(f"host plan placement needs center: {item}")
        return segments, str(candidate.relative_to(ROOT)) if candidate.is_relative_to(ROOT) else str(candidate)
    return [], None


def load_agent_decision(batch: Path, video_id: str, path: str | None) -> tuple[dict | None, str | None]:
    candidates = []
    if path:
        candidates.append(Path(path) if Path(path).is_absolute() else ROOT / path)
    candidates.extend([
        batch / "docs" / "videos" / video_id / "agent_decision.json",
        batch / "docs" / video_id / "agent_decision.json",
    ])
    for candidate in candidates:
        if candidate.is_file():
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if data.get("status") != "approved" or data.get("runtime_bound") is not True:
                raise RuntimeError(f"agent_decision 未批准或未绑定运行时: {candidate}")
            if not data.get("shot_bindings") and data.get("shots"):
                data["shot_bindings"] = data["shots"]
            if not data.get("shot_bindings"):
                raise RuntimeError(f"agent_decision 缺少 shot_bindings/shots: {candidate}")
            required = ("shot", "spoken", "onscreen", "visual", "layout", "animation", "transition", "host", "music", "sfx", "start", "end")
            for i, binding in enumerate(data["shot_bindings"], 1):
                missing = [field for field in required if field not in binding]
                if missing:
                    raise RuntimeError(f"agent_decision shot_bindings[{i}] 缺少 {missing}")
            return data, str(candidate.relative_to(ROOT)) if candidate.is_relative_to(ROOT) else str(candidate)
    return None, None


def current_batch_spec(batch: Path, video_id: str, decision: dict | None) -> dict:
    """Adapt the current Qinghe plan to the archived direct-entry renderer."""
    plan_path = batch / "docs" / "production-plan.json"
    if not plan_path.is_file() or video_id not in json.loads(plan_path.read_text(encoding="utf-8")).get("videos", {}):
        raise KeyError(f"旧入口没有登记 {video_id}，且当前批次没有 production-plan.json")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    row = plan["videos"][video_id]
    bindings = (decision or {}).get("shot_bindings", [])
    shots = []
    for i in range(len(row.get("shot_titles", []))):
        b = bindings[i] if i < len(bindings) else {}
        shots.append({
            "layout": b.get("layout", row.get("kind", "generic")),
            "accent": row.get("accent", "#7df1dc"),
            "lines": [str(b.get("onscreen") or row.get("shot_titles", [""])[i]), str(b.get("visual") or row.get("shot_sub", [""])[i])],
        })
    return {
        "theme": row.get("theme", "teal"),
        "accent": row.get("accent", "#7df1dc"),
        "headline": row.get("headline", [row.get("title", "青禾电台"), ""]),
        "shot_titles": row.get("shot_titles", [x.get("onscreen", "") for x in bindings]),
        "shot_sub": row.get("shot_sub", [x.get("visual", "") for x in bindings]),
        "music": "",
        "music_path": ROOT / "workspace/third_party/hyperframes-templates/20261230/full-repos/hyperframes/skills/media-use/audio/assets/sfx/sparkle.mp3",
        "host_shots": {},
        "shots": shots,
        "video_id": video_id,
        "kind": row.get("kind", "generic"),
    }


def host_placement(item: dict) -> tuple[tuple[float, float], tuple[int, int], int]:
    placement = item["placement"]
    center = tuple(float(v) for v in placement["center"])
    width = int(placement.get("width", placement.get("size", [292, 389])[0]))
    height = int(placement.get("height", placement.get("size", [292, 389])[1]))
    radius = int(placement.get("radius", 24))
    return center, (width, height), radius


def render(video_id: str, batch_name: str, run_id: str, host_plan: str | None = None, decision_path: str | None = None) -> Path:
    batch = ROOT / "workspace/batches" / batch_name
    decision, decision_file = load_agent_decision(batch, video_id, decision_path)
    current_plan = batch / "docs" / "production-plan.json"
    use_current_plan = current_plan.is_file() and video_id in json.loads(current_plan.read_text(encoding="utf-8")).get("videos", {})
    if use_current_plan:
        spec = current_batch_spec(batch, video_id, decision)
    else:
        spec = LEGACY_PLANS[video_id]
    decision_sha256 = None
    if decision_file:
        decision_sha256 = hashlib.sha256(Path(decision_file if Path(decision_file).is_absolute() else ROOT / decision_file).read_bytes()).hexdigest()
    if decision:
        bindings = {int(x["shot"]): x for x in decision["shot_bindings"] if "shot" in x}
        if len(bindings) != len(spec["shots"]):
            raise RuntimeError(f"{video_id} agent_decision shot_bindings 数量不匹配")
        for n, item in enumerate(spec["shots"], 1):
            binding = bindings[n]
            onscreen = binding.get("onscreen")
            if isinstance(onscreen, list) and onscreen:
                item["lines"] = [str(x) for x in onscreen[:2]]
    manifest_path, manifest = segment_manifest(batch, video_id)
    audio = manifest_path.parent / "course.wav"
    out_root = batch / "artifacts/runs" / run_id / video_id
    frames_root = out_root / "frames"
    shots_root = out_root / "shots"
    frames_root.mkdir(parents=True, exist_ok=True)
    shots_root.mkdir(parents=True, exist_ok=True)
    brand = Image.open(BRAND).convert("RGBA")
    segments = manifest["segments"]
    if len(segments) != len(spec["shots"]):
        raise RuntimeError(f"{video_id} segment count mismatch")
    hosts: dict[str, list[Image.Image]] = {}
    scene_hosts, scene_plan_path = load_host_plan(batch, video_id, host_plan)
    jobs_to_load = {item["job"] for item in scene_hosts}
    if not jobs_to_load:
        jobs_to_load = set(spec["host_shots"].values())
    labels_to_shot = {label: shot for shot, label in spec["host_shots"].items()}
    for label in jobs_to_load:
        p = out_root.parent.parent / "qinghe-rerun-01" / video_id / "digital-human" / label / "result.mp4"
        if not p.is_file():
            p = batch / "artifacts/runs/qinghe-rerun-01" / video_id / "digital-human" / label / "result.mp4"
        if p.is_file():
            hosts[label] = host_frames(p)
    durations = [float(s["seconds"]) + float(s.get("pause_after", 0)) for s in segments]
    frame_counts = [max(1, round(duration * 24)) for duration in durations]
    shot_files = []
    placement_records: list[dict] = []
    global_t = 0.0
    for index, (seg, shot_spec, duration, n) in enumerate(zip(segments, spec["shots"], durations, frame_counts), 1):
        folder = frames_root / f"shot-{index:02d}"
        folder.mkdir(exist_ok=True)
        for frame_i in range(n):
            local_t = frame_i / 24.0
            p = min(1.0, local_t / max(0.01, float(seg["seconds"])))
            im = background(spec["theme"], global_t + local_t)
            if not use_current_plan and video_id in LEGACY_PLANS:
                visual(im, video_id, index, p, shot_spec["lines"], shot_spec["accent"])
            else:
                # Keep the archived direct entry as the orchestrator, while
                # allowing current eight-video plans to provide their own
                # scene drawing data.
                from render_qinghe_8_direct import draw_generic
                draw_generic(im, spec, index, p, global_t + local_t)
            # The legacy method carries one complete cue as a lower caption.
            caption = seg["text"]
            cap = Image.new("RGBA", (940, 112), (0, 0, 0, 0))
            cd = ImageDraw.Draw(cap)
            rounded(cd, (0, 0, 940, 112), 24, (4, 13, 25, 175), outline=alpha_color(shot_spec["accent"], 130), width=2)
            # The archived renderer always fits the complete cue to the caption lane.
            fit_text_center(cap, (470, 56), caption, 34, 890, "#fffdf6", min_size=18)
            im.alpha_composite(cap, (70, 1540))
            global_frame = sum(frame_counts[: index - 1]) + frame_i
            active = next((item for item in scene_hosts
                           if int(item["shot"]) == index
                           and int(item["start_frame"]) <= global_frame < int(item["end_frame"])), None)
            if active is not None and active["job"] in hosts:
                source = hosts[active["job"]]
                rel = global_frame - int(active["start_frame"])
                span = max(1, int(active["end_frame"]) - int(active["start_frame"]) - 1)
                host_i = min(len(source) - 1, round(rel * (len(source) - 1) / span))
                pos, size, radius = host_placement(active)
                draw_host(im, source[host_i], pos, size=size, radius=radius, border=shot_spec["accent"])
                if frame_i in (0, n // 2, n - 1):
                    placement_records.append({
                        "segment": active.get("id", active["job"]),
                        "shot": index,
                        "frame": global_frame,
                        "job": active["job"],
                        "rect": [
                            round(pos[0] - size[0] / 2),
                            round(pos[1] - size[1] / 2),
                            round(pos[0] + size[0] / 2),
                            round(pos[1] + size[1] / 2),
                        ],
                        "radius": radius,
                        "host_frame": host_i,
                    })
            elif not scene_hosts:
                # Compatibility path for old reruns without a host board.
                label = spec["host_shots"].get(index)
                source = hosts.get(label, [])
                if source:
                    host_i = min(len(source) - 1, frame_i)
                    pos = (840, 380) if index == 1 else (850, 330)
                    draw_host(im, source[host_i], pos, border=shot_spec["accent"])
            im.alpha_composite(brand)
            im.convert("RGB").save(folder / f"frame-{frame_i:06d}.png", quality=95)
        shot_file = shots_root / f"shot-{index:02d}.mp4"
        run(["ffmpeg", "-v", "error", "-y", "-framerate", "24", "-i", str(folder / "frame-%06d.png"), "-frames:v", str(n), "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", str(shot_file)])
        shot_files.append(shot_file)
        global_t += duration
    concat = out_root / "concat.txt"
    concat.write_text("".join(f"file {shlex_quote(str(p))}\n" for p in shot_files), encoding="utf-8")
    silent = out_root / "picture.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-c", "copy", str(silent)])
    music = Path(spec.get("music_path", "")) if spec.get("music_path") else batch / "artifacts/runs/qinghe-rerun-01" / spec["music"]
    if not music.is_file() and spec.get("music"):
        music = batch / "artifacts/runs/qinghe-rerun-01" / ("templates/" + spec["music"].split("templates/", 1)[-1])
    output = out_root / "正式成片-青禾旧法直出.mp4"
    # Use the actual rendered frame count as the master duration, matching the
    # archived Qinghe master contract instead of the unrounded TTS estimate.
    total = sum(frame_counts) / 24.0
    if music.is_file():
        graph = f"[1:a]aloop=loop=-1:size=200000000,volume=0.09,aresample=48000,atrim=duration={total:.3f}[m];[0:a]aresample=48000,apad,atrim=duration={total:.3f},volume=1.0[v];[v][m]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-16:TP=-1.5:LRA=10,aresample=48000,atrim=duration={total:.3f}[a]"
        run(["ffmpeg", "-v", "error", "-y", "-i", str(audio), "-i", str(music), "-i", str(silent), "-filter_complex", graph, "-map", "2:v:0", "-map", "[a]", "-t", f"{total:.3f}", "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k", "-movflags", "+faststart", str(output)])
    else:
        run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0", "-t", f"{total:.3f}", "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k", "-movflags", "+faststart", str(output)])
    (out_root / "placements.json").write_text(json.dumps({
        "schema": "beeflow.qinghe.host-placements.v1",
        "plan": scene_plan_path,
        "placements": placement_records,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_root / "legacy_render_manifest.json").write_text(json.dumps({
        "schema": "qinghe.legacy-direct-render/1",
        "status": "rendered_pending_review",
        "video_id": video_id,
        "method": "archived-qinghe-direct",
        "source_method_files": [
            "workspace/batches/20261227-qinghe-shorts-09/artifacts/runs/category-02/source/studio.py",
            "workspace/batches/20261227-qinghe-shorts-09/artifacts/runs/category-02/source/live.py",
            "workspace/batches/20261227-qinghe-shorts-09/artifacts/runs/category-02/source/master.py",
        ],
        "narration_first": True,
        "template": "qinghe legacy direct frame compositor",
        "voice": manifest.get("voice"),
        "audio": str(audio.relative_to(ROOT)),
        "host_shots": sorted(labels_to_shot.get(label, label) for label in hosts),
        "host_plan": scene_plan_path,
        "agent_decision": decision_file,
        "agent_decision_sha256": decision_sha256,
        "host_layout_mode": "scene-plan" if scene_hosts else "compatibility-fallback",
        "duration": total,
        "output": str(output.relative_to(ROOT)),
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output


def shlex_quote(value: str) -> str:
    return "'" + value.replace("'", "'\\''") + "'"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("batch")
    ap.add_argument("--video", required=True)
    ap.add_argument("--run-id", default="qinghe-legacy-direct-02")
    ap.add_argument("--host-plan", help="逐段 host_scene_plan.json，优先于旧版兼容坐标")
    ap.add_argument("--decision", help="已批准的 agent_decision.json")
    args = ap.parse_args()
    print(render(args.video, args.batch, args.run_id, args.host_plan, args.decision))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

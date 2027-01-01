#!/usr/bin/env python3
"""Read-only contracts for one Qinghe legacy runtime.

The old renderer was driven by several small files rather than by one opaque
pipeline call.  This module makes those bindings explicit.  It deliberately
does not render, call a worker, or mutate the runtime.
"""
from __future__ import annotations

import hashlib
import json
import wave
from pathlib import Path
from typing import Any


SHOT_FIELDS = (
    "shot", "spoken", "onscreen", "visual", "layout", "animation",
    "transition", "host", "music", "sfx", "start", "end",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON 无效: {path}: {exc}") from exc


def _rows(value: Any, *keys: str) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [x for x in value if isinstance(x, dict)]
    if isinstance(value, dict):
        for key in keys:
            candidate = value.get(key)
            if isinstance(candidate, list):
                return [x for x in candidate if isinstance(x, dict)]
    return []


def _file(path: Path, missing: list[str], label: str) -> bool:
    if not path.is_file():
        missing.append(f"{label}: {path}")
        return False
    return True


def _validate_decision(source: Path, errors: list[str], warnings: list[str]) -> dict[str, Any] | None:
    path = source / "agent_decision.json"
    if not path.is_file():
        errors.append(f"缺少 Agent 决策: {path}")
        return None
    data = read_json(path)
    if data.get("status") not in {"approved", "adopted", "pass"}:
        errors.append(f"agent_decision.status 未批准: {data.get('status')}")
    if data.get("runtime_bound") is not True:
        errors.append("agent_decision.runtime_bound 必须为 true")
    bindings = data.get("shot_bindings") or data.get("shots")
    if not isinstance(bindings, list) or not bindings:
        errors.append("agent_decision 缺少非空 shot_bindings/shots")
        return data
    for index, row in enumerate(bindings, 1):
        if not isinstance(row, dict):
            errors.append(f"agent_decision 第 {index} 镜不是对象")
            continue
        for field in SHOT_FIELDS:
            if field not in row:
                errors.append(f"agent_decision 第 {index} 镜缺少 {field}")
    if not data.get("method_profile"):
        warnings.append("agent_decision 未记录 method_profile")
    return data


def _validate_shot_plan(source: Path, errors: list[str]) -> list[dict[str, Any]]:
    path = source / "shot_plan.json"
    if not path.is_file():
        errors.append(f"缺少逐镜 shot_plan.json: {path}")
        return []
    rows = _rows(read_json(path), "shots", "shot_bindings")
    if not rows:
        errors.append("shot_plan.json 没有非空 shots")
        return []
    for index, row in enumerate(rows, 1):
        for field in SHOT_FIELDS:
            if field not in row:
                errors.append(f"shot_plan 第 {index} 镜缺少 {field}")
        try:
            if float(row.get("end", 0)) <= float(row.get("start", -1)):
                errors.append(f"shot_plan 第 {index} 镜 start/end 无效")
        except (TypeError, ValueError):
            errors.append(f"shot_plan 第 {index} 镜 start/end 不是数字")
    return rows


def _validate_voice(runtime: Path, source: Path, k: int, errors: list[str], warnings: list[str]) -> dict[str, Any] | None:
    path = source / "voice_receipt.json"
    if not path.is_file():
        errors.append(f"缺少 TTS 回执 voice_receipt.json: {path}")
        receipt = None
    else:
        receipt = read_json(path)
        if receipt.get("status") not in {"ready", "done", "approved", "pass"}:
            errors.append(f"voice_receipt.status 未完成: {receipt.get('status')}")
        for field in ("audio", "audio_sha256", "voice_label", "provider"):
            if not receipt.get(field):
                errors.append(f"voice_receipt 缺少 {field}")
        if not receipt.get("segments"):
            errors.append("voice_receipt 缺少 segments")

    audio = runtime / "work/live" / f"s{k}.wav"
    if not audio.is_file():
        errors.append(f"缺少旁白音频: {audio}")
    elif receipt and receipt.get("audio_sha256"):
        actual = sha256(audio)
        if actual != receipt.get("audio_sha256"):
            errors.append("voice_receipt.audio_sha256 与 s<k>.wav 不一致")
        try:
            with wave.open(str(audio), "rb") as wav:
                if wav.getframerate() != 24000:
                    errors.append(f"旁白采样率应为 24000，实际 {wav.getframerate()}")
        except (wave.Error, EOFError):
            warnings.append("旁白不是标准 WAV，需在宿主机用 ffprobe 复核")
    return receipt


def _validate_timeline(runtime: Path, source: Path, story: list[Any], k: int, errors: list[str]) -> dict[str, Any] | None:
    timeline_path = runtime / "work/live" / f"timeline{k}.json"
    if not timeline_path.is_file():
        errors.append(f"缺少逐句时间线: {timeline_path}")
        return None
    timeline = read_json(timeline_path)
    for field in ("fps", "n", "duration", "groups", "cues", "source", "sampleRate", "audio_sha256"):
        if field not in timeline:
            errors.append(f"timeline{k}.json 缺少 {field}")
    if timeline.get("fps") != 24:
        errors.append(f"timeline{k}.json fps 必须为 24")
    if not isinstance(timeline.get("n"), int) or timeline.get("n", 0) <= 0:
        errors.append(f"timeline{k}.json n 必须是正整数")
    if not isinstance(timeline.get("groups"), list) or not timeline.get("groups"):
        errors.append(f"timeline{k}.json groups 必须是非空数组")
    if not isinstance(timeline.get("cues"), list) or not timeline.get("cues"):
        errors.append(f"timeline{k}.json cues 必须是非空数组")
    if timeline.get("sampleRate") != 24000:
        errors.append(f"timeline{k}.json sampleRate 必须为 24000")
    if isinstance(story, list) and len(story) >= k:
        expected = story[k - 1]
        expected_groups = expected.get("groups") if isinstance(expected, dict) else None
        if isinstance(expected_groups, list) and len(timeline.get("groups", [])) != len(expected_groups):
            errors.append("timeline groups 数量与 scripts.json 不一致")
    return timeline


def _validate_host(source: Path, errors: list[str]) -> dict[str, Any] | None:
    path = source / "host_scene_plan.json"
    if not path.is_file():
        errors.append(f"缺少数字人出镜计划 host_scene_plan.json: {path}")
        return None
    data = read_json(path)
    enabled = bool(data.get("enabled", True))
    segments = data.get("segments", [])
    if not enabled:
        if not data.get("reason"):
            errors.append("host_scene_plan.enabled=false 时必须有 reason")
        if segments not in ([], None):
            errors.append("host_scene_plan.enabled=false 时 segments 必须为空")
        return data
    if not isinstance(segments, list) or not segments:
        errors.append("host_scene_plan.enabled=true 时必须有非空 segments")
        return data
    for index, row in enumerate(segments, 1):
        for field in ("shot", "start_frame", "end_frame", "job", "placement", "purpose", "next_shot"):
            if field not in row:
                errors.append(f"host_scene_plan 第 {index} 段缺少 {field}")
        try:
            if int(row.get("end_frame", 0)) <= int(row.get("start_frame", -1)):
                errors.append(f"host_scene_plan 第 {index} 段帧区间无效")
        except (TypeError, ValueError):
            errors.append(f"host_scene_plan 第 {index} 段帧号无效")
        placement = row.get("placement")
        if not isinstance(placement, dict):
            errors.append(f"host_scene_plan 第 {index} 段 placement 不是对象")
        elif not all(key in placement for key in ("center", "width", "height", "radius", "crop_anchor")):
            errors.append(f"host_scene_plan 第 {index} 段 placement 缺少几何字段")
    return data


def _validate_mix(source: Path, runtime: Path, k: int, errors: list[str]) -> dict[str, Any] | None:
    path = source / "mix_plan.json"
    if not path.is_file():
        errors.append(f"缺少混音方案 mix_plan.json: {path}")
        plan = None
    else:
        plan = read_json(path)
        if plan.get("status") not in {"ready", "approved", "pass"}:
            errors.append(f"mix_plan.status 未完成: {plan.get('status')}")
        music = plan.get("music")
        if not isinstance(music, dict) or not isinstance(music.get("cue"), int):
            errors.append("mix_plan.music.cue 必须是整数")
        events = plan.get("foley_events")
        if not isinstance(events, list) or not events:
            errors.append("mix_plan.foley_events 必须是非空数组")
        else:
            for index, event in enumerate(events, 1):
                for field in ("source", "start", "end", "at", "level"):
                    if field not in event:
                        errors.append(f"mix_plan 第 {index} 个拟音事件缺少 {field}")
    stem_dir = runtime / "work/sound1" / str(k)
    if stem_dir.exists():
        for name in ("voice.wav", "music.wav", "foley.wav", "mix.wav", "report.json"):
            if not (stem_dir / name).is_file():
                errors.append(f"缺少混音 stem: {stem_dir / name}")
    return plan


def validate_runtime(runtime: Path, story_file: Path, k: int, *, strict: bool = True,
                     expected_method_profile: str | None = None) -> dict[str, Any]:
    """Validate the pre-render contract and return structured evidence."""
    errors: list[str] = []
    warnings: list[str] = []
    source = runtime / "source"
    if not source.is_dir():
        errors.append(f"缺少 source 目录: {source}")
    if not story_file.is_file():
        errors.append(f"故事文件不存在: {story_file}")
        story: list[Any] = []
    else:
        value = read_json(story_file)
        story = value if isinstance(value, list) else []
        if not story:
            errors.append("故事配置必须是非空数组")
        if not 1 <= k <= len(story):
            errors.append(f"k={k} 超出故事配置范围")
    if not source.is_dir() or not story:
        return {"ok": False, "strict": strict, "errors": errors, "warnings": warnings}
    key = str(story[k - 1].get("key", "")) if isinstance(story[k - 1], dict) else ""
    topic = source / f"{key}look.py"
    if not topic.is_file():
        errors.append(f"缺少主题 Film 模块: {topic}")
    for path, label in ((source / "plan.json", "plan.json"), (source / f"en{k}.json", f"en{k}.json")):
        _file(path, errors, label)
    decision = _validate_decision(source, errors, warnings)
    if decision is not None and expected_method_profile:
        actual_profile = decision.get("method_profile")
        if actual_profile != expected_method_profile:
            errors.append(
                f"agent_decision.method_profile 应为 {expected_method_profile}: {actual_profile}"
            )
    shot_plan = _validate_shot_plan(source, errors)
    voice = _validate_voice(runtime, source, k, errors, warnings)
    timeline = _validate_timeline(runtime, source, story, k, errors)
    host = _validate_host(source, errors)
    mix = None
    if strict:
        mix = _validate_mix(source, runtime, k, errors)
    return {
        "ok": not errors,
        "strict": strict,
        "runtime": str(runtime),
        "source": str(source),
        "story_key": key,
        "topic_module": str(topic),
        "decision": decision is not None,
        "shot_plan": bool(shot_plan),
        "voice_receipt": voice is not None,
        "timeline": timeline is not None,
        "host_scene_plan": host is not None,
        "mix_plan": mix is not None if strict else None,
        "errors": errors,
        "warnings": warnings,
    }


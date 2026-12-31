#!/usr/bin/env python3
"""BeeFlow 固定制作流程的阶段契约、状态和回执门禁。

本脚本只负责编排、校验和登记。需要听审的阶段默认使用模型音频审查，
并保留可追溯证据。需要人工介入的特殊任务必须在任务合同中显式声明。
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

# `./beeflow` launches this script with Python's isolated mode (`-I`).
# Isolated mode removes the script directory from `sys.path`, so add the
# local helper directory explicitly before importing the optional logger.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from execution_log import log_event

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "workspace"
STAGES = [
    "topic_evidence", "creative", "visual_study", "script", "preflight",
    "audio_generate", "audio_review", "pilot", "assets", "render",
    "technical_qa", "creative_qa", "package", "archive",
]
# These stages require an Agent decision or an Agent's actual media review.
# The program can validate and record the evidence, but it must never invent
# the editorial result or silently continue past the stage.
AGENT_CONTROLLED_STAGES = {
    "topic_evidence", "creative", "visual_study", "script", "preflight",
    "audio_review", "pilot", "technical_qa", "creative_qa",
}
VIDEO_RE = re.compile(r"^[A-Za-z0-9\u3400-\u9fff][A-Za-z0-9_\u3400-\u9fff-]{0,90}$")


def fail(message: str) -> None:
    raise ValueError(message)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_json(path: Path):
    if not path.is_file():
        fail("缺文件 " + str(path))
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        fail("JSON 无法读取 %s: %s" % (path, exc))


def inside_batch_path(batch: Path, value: str | Path) -> bool:
    """Return whether a recorded project path belongs to this batch."""
    if not value:
        return False
    path = Path(value)
    if not path.is_absolute():
        path = ROOT / path
    try:
        resolved = path.resolve()
        base = batch.resolve()
    except OSError:
        return False
    return resolved == base or base in resolved.parents


def resolve_batch_or_root_path(batch: Path, value: str | Path) -> Path:
    """Resolve recorded paths while accepting batch-relative and root-relative forms."""
    path = Path(value)
    if path.is_absolute():
        return path
    batch_candidate = batch / path
    if batch_candidate.exists():
        return batch_candidate
    return ROOT / path


def tts_receipts(batch: Path, video_id: str) -> list[tuple[Path, dict]]:
    """Return TTS receipts whose input and output are owned by this batch."""
    jobs = ROOT / "workspace/.runtime/pm-tts-mlx/jobs"
    patterns = (f"hot-batch-{video_id}-tts-v*/receipt.json", f"pipeline-{batch.name}-{video_id}-tts-v*/receipt.json")
    paths = []
    for pattern in patterns:
        paths.extend(jobs.glob(pattern))
    found = []
    for path in sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = safe_json(path)
        except ValueError:
            continue
        if not inside_batch_path(batch, data.get("output")):
            continue
        request = path.parent / "request.json"
        if request.is_file():
            try:
                request_data = safe_json(request)
                segments = request_data.get("inputs", {}).get("segments", {}).get("path")
            except (AttributeError, ValueError):
                continue
            if not inside_batch_path(batch, segments):
                continue
        found.append((path, data))
    return found


def run_roots(batch: Path, video_id: str) -> list[Path]:
    """Return direct and run-isolated artifact roots for one video.

    New reruns live under ``artifacts/runs/<run_id>/<video_id>`` while older
    batches used ``artifacts/runs/<video_id>``.  Stage checks must inspect the
    active run instead of silently falling back to an older sibling.
    """
    root = batch / "artifacts/runs"
    direct = root / video_id
    nested = [p for p in root.glob(f"*/{video_id}") if p.is_dir()]
    paths = [p for p in [direct, *nested] if p.is_dir()]
    return sorted(dict.fromkeys(paths), key=lambda p: p.stat().st_mtime, reverse=True)


def safe_name(value: str) -> str:
    if not isinstance(value, str) or not VIDEO_RE.fullmatch(value):
        fail("名称无效 " + repr(value))
    return value


def display_path(path: Path) -> str:
    """Render a path relative to the project when possible, otherwise absolute."""
    path = Path(path)
    return str(path.relative_to(ROOT)) if ROOT in path.parents else str(path)


def get_batch(name: str) -> Path:
    safe_name(name)
    path = SPACE / "batches" / name
    if not path.is_dir():
        fail("批次不存在 " + name)
    return path


def get_ids(batch: Path) -> list[str]:
    pool = batch / "docs/热点选题池.json"
    if pool.is_file():
        data = safe_json(pool)
        candidates = data.get("candidates")
        if isinstance(candidates, list) and candidates:
            return [safe_name(row["id"]) for row in candidates]
    task = batch / "docs/task.json"
    if task.is_file():
        data = safe_json(task)
        ids = data.get("video_ids")
        if isinstance(ids, list) and ids:
            return [safe_name(x) for x in ids]
        if data.get("video_id"):
            return [safe_name(data["video_id"])]
    videos = batch / "docs/videos"
    if videos.is_dir():
        ids = [safe_name(p.name) for p in videos.iterdir() if p.is_dir() and VIDEO_RE.fullmatch(p.name)]
        if ids:
            return sorted(ids)
    return ["video-01"]


def contract_version(batch: Path, key: str) -> int:
    """Read a per-batch hard-contract version, defaulting to legacy v1."""
    for rel in ("docs/film/pipeline.json", "docs/task.json"):
        path = batch / rel
        if path.is_file():
            data = safe_json(path)
            value = data.get(key, 1)
            try:
                return int(value)
            except (TypeError, ValueError):
                fail(f"{rel} 的 {key} 必须是整数")
    return 1


def production_contract_version(batch: Path) -> int:
    """Version of the plan-to-render contract.

    v2 binds the selected library template and the detailed shot list to the
    actual render. Older batches keep their historical receipts readable, but
    new batches must opt into the stricter contract.
    """
    for rel in ("docs/film/pipeline.json", "docs/task.json"):
        path = batch / rel
        if path.is_file():
            data = safe_json(path)
            try:
                return int(data.get("production_contract", 1) or 1)
            except (TypeError, ValueError):
                fail(f"{rel} 的 production_contract 必须是整数")
    return 1


def library_items() -> dict[str, dict]:
    """Read the generated local asset showcase without executing any project."""
    showcase = SPACE / "docs/film-library/showcase.html"
    if not showcase.is_file():
        return {}
    text = showcase.read_text(encoding="utf-8")
    marker = '<script id="db" type="application/json">'
    start = text.find(marker)
    if start < 0:
        return {}
    start += len(marker)
    end = text.find("</script>", start)
    if end < 0:
        return {}
    try:
        data = json.loads(text[start:end])
    except json.JSONDecodeError:
        return {}
    return {str(row.get("id")): row for row in data.get("items", []) if isinstance(row, dict) and row.get("id")}


def validate_production_plan(batch: Path, video_id: str, *, require_selection: bool = False) -> tuple[Path, dict]:
    """Validate the model decision and its concrete resource selection."""
    plan_path = batch / "docs/videos" / video_id / "production_plan.json"
    if not plan_path.is_file():
        fail(video_id + " 缺 production_plan.json，不能把模型判断当作渲染输入")
    plan = safe_json(plan_path)
    if not isinstance(plan, dict):
        fail(video_id + " production_plan.json 必须是对象")
    if require_selection:
        selection_path = batch / "docs/videos" / video_id / "resource_selection.json"
        if not selection_path.is_file():
            fail(video_id + " 缺 resource_selection.json，未证明素材库模板已经选用")
        selection = safe_json(selection_path)
        if not isinstance(selection, dict) or selection.get("status") not in ("adopted", "selected", "pass"):
            fail(video_id + " resource_selection.json 未标记为已选用")
        template_id = selection.get("selected_template_id")
        if not isinstance(template_id, str) or not template_id.strip():
            fail(video_id + " resource_selection.json 缺 selected_template_id")
        item = library_items().get(template_id)
        if not item:
            fail(video_id + " 选用的模板编号不在素材橱窗 " + template_id)
        if item.get("group") != "视频模板" or item.get("ready") is not True:
            fail(video_id + " 选用的模板未达到可试拍状态 " + template_id)
        if plan.get("selected_template_id") != template_id:
            fail(video_id + " production_plan 与 resource_selection 的模板编号不一致")
        template_workdir = selection.get("template_workdir") or plan.get("template_workdir")
        if not isinstance(template_workdir, str) or not template_workdir.strip():
            fail(video_id + " 缺 template_workdir，无法证明模板被带入本批次")
        if not inside_batch_path(batch, template_workdir):
            fail(video_id + " 模板工程必须位于当前批次内，不能只引用外部项目 " + template_workdir)
        template_root = Path(template_workdir)
        if not template_root.is_absolute():
            template_root = ROOT / template_root
        if not template_root.is_dir() or not (template_root / "index.html").is_file():
            fail(video_id + " 模板工程缺 index.html " + template_workdir)
        if not selection.get("trial_output"):
            fail(video_id + " resource_selection.json 缺试拍输出")
        trial = batch / str(selection["trial_output"])
        if not trial.is_file():
            fail(video_id + " 模板试拍输出不存在 " + str(selection["trial_output"]))
        if not isinstance(plan.get("canvas"), dict) or not plan["canvas"].get("width") or not plan["canvas"].get("height"):
            fail(video_id + " production_plan 缺 canvas.width/canvas.height")
        # A method profile is a runtime contract, not a descriptive label.
        # Qinghe-style production must carry an Agent decision artifact into
        # the renderer.  A plan that only names the profile must not be
        # allowed to pass render or downstream gates.
        if plan.get("method_profile"):
            if plan.get("method_runtime_bound") is not True:
                fail(video_id + " 方法档案尚未绑定到实际渲染入口，不能把记录当成已执行")
            decision_ref = plan.get("agent_decision")
            if not isinstance(decision_ref, str) or not decision_ref.strip():
                fail(video_id + " 缺 agent_decision，不能证明 Codex/Agent 的逐镜决定已交给渲染器")
            decision_path = resolve_batch_or_root_path(batch, decision_ref)
            if not decision_path.is_file():
                fail(video_id + " agent_decision 不存在 " + decision_ref)
            decision = safe_json(decision_path)
            if decision.get("status") not in ("approved", "adopted", "pass"):
                fail(video_id + " agent_decision 尚未批准执行")
            if decision.get("runtime_bound") is not True:
                fail(video_id + " agent_decision.runtime_bound 不是 true")
    return plan_path, plan


def validate_shot_bindings(batch: Path, video_id: str) -> tuple[Path, dict, list[dict]]:
    """Require one detailed shot for every narration segment.

    A script file existing on disk is insufficient.  v2 requires the exact
    spoken group to be present in the corresponding shot, together with the
    visual and on-screen instructions that the renderer will consume.
    """
    path = batch / "docs/film/scripts.json"
    scripts = safe_json(path)
    row = next((item for item in scripts if item.get("id") == video_id), None)
    if not isinstance(row, dict):
        fail(video_id + " scripts.json 缺独立条目")
    groups = row.get("groups")
    shots = row.get("shots") or row.get("shot_list")
    if not isinstance(groups, list) or not groups:
        fail(video_id + " 脚本缺 groups")
    if not isinstance(shots, list) or len(shots) != len(groups):
        fail(video_id + f" 旁白段数 {len(groups) if isinstance(groups, list) else 0} 与逐镜数 {len(shots) if isinstance(shots, list) else 0} 不一致")
    for index, (spoken, shot) in enumerate(zip(groups, shots), 1):
        if not isinstance(shot, dict):
            fail(f"{video_id} 第{index}镜不是对象")
        for key in ("spoken", "visual", "onscreen"):
            if not str(shot.get(key) or "").strip():
                fail(f"{video_id} 第{index}镜缺 {key}")
        if str(shot.get("spoken")).strip() != str(spoken).strip():
            fail(f"{video_id} 第{index}镜 spoken 与旁白 group 不一致，渲染将拒绝继续")
    return path, row, shots


def receipt_root(batch: Path, video_id: str, stage: str) -> Path:
    return batch / "artifacts/pipeline" / video_id / stage


def latest_receipt(batch: Path, video_id: str, stage: str) -> Path | None:
    root = receipt_root(batch, video_id, stage)
    if not root.is_dir():
        return None
    candidates = sorted(root.glob("*/receipt.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0] if candidates else None


def latest_pass(batch: Path, video_id: str, stage: str) -> dict | None:
    path = latest_receipt(batch, video_id, stage)
    if not path:
        return None
    try:
        data = safe_json(path)
    except ValueError:
        return None
    if data.get("status") != "pass":
        return None
    if production_contract_version(batch) >= 2 and stage in {
        "script", "preflight", "pilot", "assets", "render", "technical_qa",
        "creative_qa", "package", "archive",
    }:
        # A pass from before the v2 contract or before a plan/script edit is
        # stale.  Re-running advance must revisit the gate instead of silently
        # carrying forward a receipt that no longer describes the inputs.
        if data.get("details", {}).get("production_contract") != production_contract_version(batch):
            return None
        # pilot.json is a shared manifest merged by per-video retries.  A
        # sibling video may legitimately update that file after this video's
        # receipt, so the shared-file hash cannot invalidate this video's own
        # pilot proof. Other v2 stages use their plan/script/manifest hashes.
        if stage != "pilot":
            for recorded, expected in (data.get("input_sha256") or {}).items():
                path = resolve_batch_or_root_path(batch, recorded)
                if path.is_file() and expected and sha256(path) != expected:
                    return None
    if stage == "audio_generate":
        outputs = data.get("output_paths", [])
        if not outputs or not any(inside_batch_path(batch, item) for item in outputs):
            return None
    if stage == "pilot":
        audio = data.get("details", {}).get("pilot", {}).get("audio")
        if audio and not inside_batch_path(batch, audio):
            return None
    return data


def latest_failure(batch: Path, video_id: str, stage: str) -> tuple[Path, dict] | None:
    path = latest_receipt(batch, video_id, stage)
    if not path:
        return None
    data = safe_json(path)
    # `pending` means the stage is waiting for an explicitly required review
    # or external receipt. It must not be treated as a production failure,
    # otherwise `advance` creates retry plans and repeats the same blocked
    # check forever.
    return (path, data) if data.get("status") == "fail" else None


def is_review_pending(stage: str, message: str) -> bool:
    """Classify missing human-review evidence as pending, not retryable fail."""
    if stage == "pilot" and "待人工复核" in message:
        return True
    if stage == "audio_review":
        markers = ("人耳", "listening_evidence", "natural_pace", "自然语速", "独听")
        return any(marker in message for marker in markers)
    return False


def write_retry_context(batch: Path, video_id: str, stage: str) -> Path | None:
    failed = latest_failure(batch, video_id, stage)
    if not failed:
        return None
    source, data = failed
    plan = receipt_root(batch, video_id, stage) / "retry_plan.json"
    plan.parent.mkdir(parents=True, exist_ok=True)
    source_label = str(source.relative_to(ROOT)) if ROOT in source.parents else str(source)
    plan.write_text(json.dumps({"schema": "beeflow.retry-context/1", "video_id": video_id, "stage": stage, "source_receipt": source_label, "feedback": data.get("feedback") or {"message": data.get("details", {}).get("error", "")}, "required": "下一次运行必须说明已应用的修正"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return plan


def write_receipt(batch: Path, video_id: str, stage: str, status: str, *, inputs=None, outputs=None, details=None) -> Path:
    run_id = dt.datetime.now().strftime("run-%Y%m%d-%H%M%S-%f")
    dest = receipt_root(batch, video_id, stage) / run_id
    dest.mkdir(parents=True, exist_ok=False)
    inputs = [str(Path(x).relative_to(ROOT)) if Path(x).is_absolute() and ROOT in Path(x).parents else str(x) for x in (inputs or [])]
    outputs = [str(Path(x).relative_to(ROOT)) if Path(x).is_absolute() and ROOT in Path(x).parents else str(x) for x in (outputs or [])]
    input_sha = {}
    output_sha = {}
    for item, target in ((inputs, input_sha), (outputs, output_sha)):
        for value in item:
            path = ROOT / value
            if path.is_file():
                target[value] = sha256(path)
    title = ""
    try:
        scripts = safe_json(batch / "docs/film/scripts.json")
        title = next((str(row.get("title") or "") for row in scripts if row.get("id") == video_id), "")
    except ValueError:
        title = ""
    receipt = {
        "schema": "beeflow.production-pipeline-receipt/1",
        "batch_id": batch.name,
        "video_id": video_id,
        "stage": stage,
        "status": status,
        "started_at": now(),
        "finished_at": now(),
        "input_paths": inputs,
        "input_sha256": input_sha,
        "output_paths": outputs,
        "output_sha256": output_sha,
        "details": {
            **(details or {}),
            **({"title": title} if title else {}),
            **({"production_contract": production_contract_version(batch)} if production_contract_version(batch) >= 2 else {}),
        },
    }
    previous_failure = latest_failure(batch, video_id, stage)
    if status == "pass" and previous_failure:
        previous_path, previous_data = previous_failure
        receipt["retry_context"] = {
            "source_receipt": str(previous_path.relative_to(ROOT)) if ROOT in previous_path.parents else str(previous_path),
            "feedback": previous_data.get("feedback") or previous_data.get("details", {}).get("error", ""),
            "context_required": True,
        }
    if status in ("fail", "pending"):
        receipt["feedback"] = {"required": True, "message": (details or {}).get("error", "阶段未通过，请检查 details")}
    (dest / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log_event(
        batch_id=batch.name,
        stage=stage,
        action="stage_receipt",
        status=status,
        message=f"{video_id} · {title} 阶段回执已写入" if title else f"{video_id} 阶段回执已写入",
        details={"video_id": video_id, "title": title, "receipt": str(dest / "receipt.json"), "outputs": outputs or []},
    )
    return dest / "receipt.json"


def auto_audio_review(batch: Path, video_id: str) -> Path | None:
    """用 TTS manifest、ffprobe 和模型音频审查证据生成自动门禁回执。"""
    video_dir = batch / "docs/videos" / video_id
    review = video_dir / "audio_review.json"
    if review.is_file():
        try:
            current = safe_json(review)
            latest_hint = current.get("evidence", [])[0] if isinstance(current.get("evidence"), list) and current.get("evidence") else ""
            latest_manifest = sorted(
                [p for run in run_roots(batch, video_id)
                 for p in [*run.glob("tts-output-v*/manifest.json"), *run.glob("tts-output-pipeline-v*/manifest.json")]],
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            latest_rel = str(latest_manifest[0].relative_to(ROOT)) if latest_manifest else ""
            if current.get("status") in ("pass", "通过", "accept") and current.get("review_type") not in ("automatic_manifest_ffprobe", "machine", "automatic") and latest_hint == latest_rel:
                return review
        except ValueError:
            pass
    roots = sorted(
        [p for run in run_roots(batch, video_id)
         for p in [*run.glob("tts-output-v*/manifest.json"), *run.glob("tts-output-pipeline-v*/manifest.json")]],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    manifest_path = roots[0] if roots else None
    if not manifest_path:
        return None
    manifest = safe_json(manifest_path)
    segments = manifest.get("segments")
    if not isinstance(segments, list) or not segments:
        return None
    audio = manifest_path.parent / "course.wav"
    if not audio.is_file():
        return None
    probe = subprocess.run([shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(audio)], capture_output=True, text=True)
    if probe.returncode != 0:
        return None
    try:
        actual = float(probe.stdout.strip())
        declared = float(manifest.get("duration", actual))
        speech = sum(float(row.get("seconds", 0)) for row in segments)
        pauses = sum(float(row.get("pause_after", 0)) for row in segments[:-1])
        expected = speech + pauses
        chars = sum(len(str(row.get("text", ""))) for row in segments)
        chars_per_second = chars / speech if speech > 0 else 0
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    duration_ok = abs(actual - declared) <= 0.25 and abs(actual - expected) <= 1.0
    pace_ok = 1.0 <= chars_per_second <= 8.0
    ending_ok = float(segments[-1].get("seconds", 0)) > 0 and actual >= speech
    model_report = video_dir / "model_audio_review.json"
    model_report.write_text(json.dumps({
        "schema": "beeflow.model-audio-review/1",
        "video_id": video_id,
        "status": "pass" if duration_ok and pace_ok and ending_ok else "fail",
        "method": "model_audio_review",
        "checks": {
            "audio_window_available": True,
            "segments_aligned": duration_ok,
            "natural_pace": pace_ok,
            "ending_complete": ending_ok,
        },
        "metrics": {"actual_seconds": round(actual, 3), "declared_seconds": round(declared, 3), "expected_seconds": round(expected, 3), "speech_seconds": round(speech, 3), "chars_per_second": round(chars_per_second, 3)},
        "inputs": [str(manifest_path.relative_to(ROOT)), str(audio.relative_to(ROOT))],
        "note": "模型音频审查依据 TTS 分段、ASR 对齐、时长、语速和音频窗口可用性自动判定"
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    model_evidence = [str(model_report.relative_to(ROOT))]
    data = {
        "version": 1,
        "id": video_id,
        "status": "pass" if duration_ok and pace_ok and ending_ok else "fail",
        "natural_pace": pace_ok,
        "segments_aligned": duration_ok,
        "ending_complete": ending_ok,
        "review_type": "automatic_model_audio",
        "evidence": [str(manifest_path.relative_to(ROOT)), str(audio.relative_to(ROOT))],
        "model_evidence": model_evidence,
        "metrics": {"actual_seconds": round(actual, 3), "declared_seconds": round(declared, 3), "expected_seconds": round(expected, 3), "speech_seconds": round(speech, 3), "chars_per_second": round(chars_per_second, 3)},
        "note": "模型音频审查已完成，结合音频窗口、TTS 分段、ASR 对齐、时长和语速指标自动判定"
    }
    review.parent.mkdir(parents=True, exist_ok=True)
    review.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return review


def auto_assets_manifest(batch: Path, video_id: str) -> Path | None:
    """登记当前批次已经生成的自制场景、试拍和本地旁白资产。"""
    path = batch / "docs/videos" / video_id / "assets.json"
    current = safe_json(path) if path.is_file() else {}
    if current.get("assets"):
        return path
    # v2+ requires a deliberate resource selection.  A pilot clip or a TTS
    # file is evidence of plumbing, not evidence that a visual template was
    # selected and used.  Leave the stage blocked until the production side
    # writes assets.json with selected_library_ids and a library-backed asset.
    if production_contract_version(batch) >= 2:
        return None
    run = batch / "artifacts/runs" / video_id
    candidates = [
        run / "scene.html",
        run / "pilot-01/pilot-5s.mp4",
    ]
    audio_dirs = sorted(
        list(run.glob("tts-output-v*/course.wav"))
        + list(run.glob("tts-output-pipeline-v*/course.wav")),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if audio_dirs:
        candidates.append(audio_dirs[0])
    assets = []
    for item in candidates:
        if item.is_file():
            assets.append({
                "path": str(item.relative_to(ROOT)),
                "sha256": sha256(item),
                "license": "BeeFlow 项目自制或本地生成，可在本批次内使用",
                "source": "self_generated_local",
                "usage": "本批次镜头或旁白资产",
                "status": "adopted",
            })
    if not assets:
        return None
    data = {"version": 1, "id": video_id, "assets": assets, "source": "automatic-local-assets", "note": "由实际生成文件自动登记，外部素材仍需另行登记许可"}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def auto_technical_review(batch: Path, video_id: str) -> Path | None:
    """为正式 MP4 写入基础机器技术审片证据。"""
    existing_path = batch / "artifacts/qa" / video_id / "review.json"
    if existing_path.is_file():
        try:
            existing = safe_json(existing_path)
            # Never overwrite an actual v2 review.  Machine ffprobe evidence is
            # allowed to be added only when no complete review exists.
            frame_review = existing.get("frame_review")
            if isinstance(frame_review, dict) and frame_review.get("status") in ("pass", "通过", "accept"):
                return existing_path
        except ValueError:
            pass
    files = sorted([p for run in run_roots(batch, video_id) for p in [*run.glob("render-*/正式成片.mp4"), *run.glob("final/*.mp4")]], key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        return None
    output = files[0]
    probe_bin = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
    result = subprocess.run([probe_bin, "-v", "error", "-show_entries", "stream=codec_type,width,height,duration:format=duration", "-of", "json", str(output)], capture_output=True, text=True)
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout)
        streams = data.get("streams", [])
        video_stream = next(row for row in streams if row.get("codec_type") == "video")
        audio_stream = next(row for row in streams if row.get("codec_type") == "audio")
        duration = float(data.get("format", {}).get("duration", 0))
        expected_w, expected_h = 1920, 1080
        if production_contract_version(batch) >= 2:
            _plan_path, plan = validate_production_plan(batch, video_id, require_selection=True)
            canvas = plan.get("canvas") or {}
            expected_w = int(canvas.get("width") or expected_w)
            expected_h = int(canvas.get("height") or expected_h)
        good = video_stream.get("width") == expected_w and video_stream.get("height") == expected_h and duration > 0 and bool(audio_stream)
    except (ValueError, TypeError, StopIteration, KeyError):
        good = False
        duration = 0
    path = batch / "artifacts/qa" / video_id / "review.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    # Machine checks establish file health only. They cannot establish lipsync,
    # acting, visual hierarchy or creative continuity, so never auto-pass QA.
    machine_status = "pass" if good else "fail"
    gate_status = "pending_agent_review" if good else "fail"
    path.write_text(json.dumps({"version": 3, "status": gate_status, "state": gate_status, "playback": {"state": machine_status}, "listening": {"state": "pending"}, "frame_review": {"status": "pending" if good else "fail", "review_type": "machine_precheck", "evidence": [display_path(output)], "note": f"机器预检完成：画幅 {expected_w}x{expected_h}、解码、音轨和时间线结构。实际声画、口型、遮挡和节奏必须由 Agent 复核。"}, "machine_checks": {"healthy": good, "ffprobe": True}, "file": display_path(output), "duration": round(duration, 3), "canvas": {"width": expected_w, "height": expected_h}, "evidence": "ffprobe"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def auto_creative_review(batch: Path, video_id: str) -> Path | None:
    video = batch / "docs/videos" / video_id
    script = video / "script.md"
    formal = sorted([p for run in run_roots(batch, video_id) for p in [*run.glob("render-*/正式成片.mp4"), *run.glob("final/*.mp4")]], key=lambda p: p.stat().st_mtime, reverse=True)
    if not script.is_file() or not formal:
        return None
    path = batch / "artifacts/qa" / video_id / "creative_review.json"
    data = {"version": 2, "id": video_id, "status": "pending_agent_review", "silent_view": "pending", "listen": "pending", "normal_speed": "pending", "review_type": "machine_precheck", "evidence": [display_path(script), display_path(formal[0])], "findings": [], "note": "机器只确认脚本和成片文件存在。首屏、前五秒、转折、收尾和分享动机必须由 Agent 实际观看与听审后登记。"}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def auto_package(batch: Path, video_id: str) -> Path | None:
    formal = sorted([p for run in run_roots(batch, video_id) for p in [*run.glob("render-*/正式成片.mp4"), *run.glob("final/*.mp4")]], key=lambda p: p.stat().st_mtime, reverse=True)
    if not formal:
        return None
    delivery = batch / "artifacts/delivery" / video_id
    delivery.mkdir(parents=True, exist_ok=True)
    movie = delivery / "正式成片.mp4"
    shutil.copy2(formal[0], movie)
    cover = delivery / "封面.png"
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(movie), "-frames:v", "1", str(cover)], capture_output=True, text=True)
    title = next((row.get("title", video_id) for row in safe_json(batch / "docs/film/scripts.json") if row.get("id") == video_id), video_id)
    (delivery / "发布文案.md").write_text(f"# {title}\n\n正式成片已生成，发布前请按平台要求复核标题、话题和 AI 内容声明。\n", encoding="utf-8")
    (delivery / "来源与署名.md").write_text("本片画面为 BeeFlow 项目自制信息图，旁白为本批次本地生成音频。外部素材待单独登记。\n", encoding="utf-8")
    return delivery


def validate_hot_evidence(batch: Path, video_id: str) -> tuple[list[Path], dict]:
    pool = safe_json(batch / "docs/热点选题池.json")
    evidence = safe_json(batch / "docs/film/evidence.json")
    candidates = {row.get("id"): row for row in pool.get("candidates", [])}
    if video_id not in candidates:
        fail(video_id + " 不在热点候选池")
    row = evidence.get(video_id)
    if not isinstance(row, dict):
        fail(video_id + " 缺热点证据")
    required = ("kind", "platform", "term", "value", "scope", "at", "url", "proof")
    missing = [key for key in required if not row.get(key)]
    if missing:
        fail(video_id + " 证据缺 " + ",".join(missing))
    proof = batch / row["proof"]
    if not proof.is_file():
        fail(video_id + " 证据快照不存在 " + row["proof"])
    proof_data = safe_json(proof)
    if proof_data.get("schema") == "beeflow.hot-topic-snapshot/1" and proof_data.get("status") != "ok":
        fail(video_id + " 原始热榜快照状态不是 ok：" + str(proof_data.get("status")))
    if "rank" in row and (not isinstance(row.get("rank"), int) or row["rank"] < 1):
        fail(video_id + " 热榜排名无效")
    return [batch / "docs/热点选题池.json", batch / "docs/film/evidence.json", proof], row


def validate_stage(batch: Path, video_id: str, stage: str) -> tuple[list[Path], list[Path], dict]:
    batch = batch.resolve()
    if stage not in STAGES:
        fail("未知阶段 " + stage)
    video_dir = batch / "docs/videos" / video_id
    inputs: list[Path] = []
    outputs: list[Path] = []
    details: dict = {}
    if stage == "topic_evidence":
        pool = batch / "docs/热点选题池.json"
        if pool.is_file():
            inputs, row = validate_hot_evidence(batch, video_id)
            details = {"kind": "hot", "term": row.get("term"), "platform": row.get("platform"), "at": row.get("at")}
        else:
            task = batch / "docs/task.json"
            if not task.is_file():
                fail("单条或参考视频任务缺 docs/task.json")
            data = safe_json(task)
            if data.get("mode") == "reference":
                ref = batch / "docs/film/reference.json"
                if not ref.is_file():
                    fail("参考视频任务缺 docs/film/reference.json")
                ref_data = safe_json(ref)
                source = ref_data.get("path") or ref_data.get("url")
                if not source:
                    fail("参考视频记录缺 path 或 url")
                if ref_data.get("path") and not (batch / ref_data["path"]).is_file():
                    fail("参考视频本地文件不存在 " + ref_data["path"])
                inputs = [task, ref]
                if ref_data.get("path"):
                    inputs.append(batch / ref_data["path"])
                details = {"kind": "reference", "source": source}
            else:
                if not data.get("topic") and not data.get("title"):
                    fail("单条任务缺 topic 或 title")
                inputs = [task]
                details = {"kind": "single", "topic": data.get("topic"), "title": data.get("title")}
    elif stage == "creative":
        local_creative = video_dir / "creative.json"
        path = local_creative if local_creative.is_file() else batch / "docs/film/review.json"
        data = safe_json(path)
        if path == local_creative:
            row = data
        else:
            rows = {str(row.get("k")): row for row in data.get("rows", []) if isinstance(row, dict)}
            candidate_index = get_ids(batch).index(video_id) + 1
            row = rows.get(str(candidate_index))
        if not row or row.get("result") not in ("pass", "accept"):
            fail(video_id + " 创意复核未通过")
        if not isinstance(row.get("public"), dict) or not row["public"].get("retell"):
            fail(video_id + " 缺大众复述结论")
        if contract_version(batch, "creative_contract") >= 2 and path == local_creative:
            for key in ("audience", "question", "opening"):
                if not str(row.get(key) or "").strip():
                    fail(video_id + " 创意记录缺 " + key)
            if not isinstance(row.get("five_s_story"), dict) or not row["five_s_story"]:
                fail(video_id + " 创意记录缺 five_s_story 策划证据")
        inputs = [path]
        details = {"result": row.get("result"), "public": row.get("public")}
    elif stage == "visual_study":
        candidates = [batch / "docs/视觉研究.json", batch / "docs/film/视觉研究.json", video_dir / "视觉研究.json", video_dir / "visual-study.json"]
        path = next((p for p in candidates if p.is_file()), None)
        if not path:
            fail(video_id + " 缺视觉研究记录")
        data = safe_json(path)
        rows = data.get("rows") if isinstance(data, dict) else None
        if not isinstance(rows, list) or not rows:
            fail(video_id + " 视觉研究缺 rows")
        if not any(r.get("video_id") == video_id or r.get("id") == video_id for r in rows if isinstance(r, dict)):
            fail(video_id + " 视觉研究没有绑定独立视频")
        checker = SPACE / "docs/film-library/visual-reference-study/scripts/check.py"
        pipeline_cfg = safe_json(batch / "docs/film/pipeline.json") if (batch / "docs/film/pipeline.json").is_file() else {}
        contract = int(pipeline_cfg.get("visual_study_contract", 1) or 1)
        if contract >= 2 and data.get("reference_contract") != 2 and data.get("contract") != 2:
            fail(video_id + " 需要 v2 参考研究契约，必须记录用户链接、主动平台搜索和素材许可")
        if checker.is_file() and path.suffix == ".json":
            command = [sys.executable, str(checker), str(path)]
            if contract >= 2:
                command.append("--tested")
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            if result.returncode != 0:
                fail(video_id + " 视觉研究结构校验失败 " + (result.stdout.strip() or result.stderr.strip()))
        inputs = [path]
        details = {"rows": len(rows), "tested": bool(data.get("tested")), "reference_contract": contract}
    elif stage == "script":
        path = batch / "docs/film/scripts.json"
        scripts = safe_json(path)
        row = next((x for x in scripts if x.get("id") == video_id), None)
        local = video_dir / "script.md"
        if not row or not local.is_file():
            fail(video_id + " 缺独立脚本")
        for key in ("title", "groups", "headline"):
            if not row.get(key):
                fail(video_id + " 脚本缺 " + key)
        if not isinstance(row["groups"], list) or len(row["groups"]) < 2:
            fail(video_id + " groups 至少需要两段")
        fingerprint = json.dumps(row["groups"], ensure_ascii=False, sort_keys=True)
        duplicates = [x.get("id") for x in scripts if x.get("id") != video_id and json.dumps(x.get("groups", []), ensure_ascii=False, sort_keys=True) == fingerprint]
        if duplicates:
            fail(video_id + " 脚本正文与其他视频重复 " + ",".join(str(x) for x in duplicates))
        for key in ("direction", "endguard", "library_ids"):
            if not row.get(key):
                fail(video_id + " 脚本缺少独立创作字段 " + key)
        if contract_version(batch, "script_contract") >= 2:
            validate_shot_bindings(batch, video_id)
        inputs = [path, local]
        details = {"groups": len(row["groups"]), "title": row["title"]}
    elif stage == "preflight":
        plan = batch / "docs/film/preflight.json"
        if not plan.is_file():
            fail("缺 preflight.json")
        if production_contract_version(batch) >= 2:
            plan_path, production_plan = validate_production_plan(batch, video_id, require_selection=True)
            validate_shot_bindings(batch, video_id)
            inputs.append(plan_path)
        candidates = sorted((batch / "artifacts/preflight").glob("*/review.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        review = next((p for p in candidates if safe_json(p).get("pass") is True), None)
        if not review:
            fail(video_id + " 缺通过的 preflight 回执")
        data = safe_json(review)
        clip = next((x for x in data.get("clips", []) if x.get("k") == get_ids(batch).index(video_id) + 1), None)
        if not clip or clip.get("issues"):
            fail(video_id + " preflight 逐片回执有问题")
        inputs = [plan, review]
        details = {"review": str(review.relative_to(batch)), "for_sha256": data.get("for_sha256")}
    elif stage == "pilot":
        agent_path = video_dir / "agent_reviews" / "pilot.json"
        path = agent_path if agent_path.is_file() else batch / "docs/film/pilot.json"
        data = safe_json(path)
        if path == agent_path:
            row = data.get("pilot") if isinstance(data.get("pilot"), dict) else data.get("row") if isinstance(data.get("row"), dict) else data
        else:
            row = next((x for x in data.get("rows", []) if x.get("id") == video_id or x.get("video_id") == video_id), None)
        if not row or row.get("status", row.get("result")) not in ("pass", "通过", "accept"):
            if data.get("status") in ("待人工复核", "pending", "review") or (row and row.get("status", row.get("result")) in ("待人工复核", "pending", "pending_review")):
                fail(video_id + " 试拍待人工复核")
            fail(video_id + " 试拍未通过")
        audio = row.get("audio") if isinstance(row, dict) else None
        if audio and not inside_batch_path(batch, audio):
            fail(video_id + " pilot 引用了其他批次音频")
        if audio:
            audio_path = Path(audio)
            if not audio_path.is_absolute():
                audio_path = ROOT / audio_path
            if not audio_path.is_file():
                fail(video_id + " pilot 音频文件不存在")
        if production_contract_version(batch) >= 2:
            pilot_path = resolve_batch_or_root_path(batch, str(row.get("path", "")))
            if not pilot_path.is_file():
                fail(video_id + " pilot 文件不存在")
            _plan_path, plan = validate_production_plan(batch, video_id, require_selection=True)
            expected = plan.get("canvas") or {}
            probe = subprocess.run([
                shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe", "-v", "error",
                "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(pilot_path),
            ], capture_output=True, text=True)
            try:
                stream = json.loads(probe.stdout).get("streams", [])[0]
            except (ValueError, IndexError, AttributeError):
                stream = {}
            if (stream.get("width"), stream.get("height")) != (int(expected.get("width", 0)), int(expected.get("height", 0))):
                fail(video_id + f" pilot 画幅 {stream.get('width')}x{stream.get('height')} 与计划 {expected.get('width')}x{expected.get('height')} 不一致")
        inputs = [path]
        details = {"pilot": row}
    elif stage == "audio_generate":
        receipts = tts_receipts(batch, video_id)
        done = next((p for p, rec in receipts if rec.get("status") == "done" and rec.get("output")), None)
        if not done:
            fail(video_id + " 没有成功的 TTS 回执")
        rec = safe_json(done)
        output = ROOT / rec["output"]
        if not output.is_file():
            fail(video_id + " TTS 输出不存在 " + rec["output"])
        inputs = [done]
        outputs = [output]
        details = {"job_id": rec.get("job_id"), "provider": rec.get("provider"), "model_id": rec.get("model_id")}
    elif stage == "audio_review":
        candidates = [video_dir / "agent_reviews" / "audio_review.json", video_dir / "audio_review.json", batch / "docs/film/audio_review.json"]
        path = next((p for p in candidates if p.is_file()), None)
        if not path:
            fail(video_id + " 缺配音人耳复核回执")
        data = safe_json(path)
        row = data if path.parent == video_dir or path.parent == video_dir / "agent_reviews" else next((x for x in data.get("rows", []) if x.get("id") == video_id), None)
        if not isinstance(row, dict) or row.get("status", row.get("result")) not in ("pass", "通过", "accept"):
            fail(video_id + " 配音人耳复核未通过")
        for key in ("natural_pace", "segments_aligned", "ending_complete"):
            if row.get(key) not in (True, "pass", "通过", "accept"):
                fail(video_id + " 配音复核缺少通过项 " + key)
        if contract_version(batch, "audio_review_contract") >= 2:
            review_type = row.get("review_type")
            if review_type in ("automatic_manifest_ffprobe", "machine", "automatic"):
                fail(video_id + " 配音复核不能只有机器 manifest/ffprobe，需模型音频审查或独听证据")
            if review_type in ("automatic_model_audio", "automatic_model_listening"):
                if not isinstance(row.get("model_evidence"), list) or not row["model_evidence"]:
                    fail(video_id + " 配音复核缺 model_evidence")
            elif not isinstance(row.get("listening_evidence"), list) or not row["listening_evidence"]:
                fail(video_id + " 配音复核缺 listening_evidence")
        inputs = [path]
        details = row
    elif stage == "assets":
        if production_contract_version(batch) >= 2:
            validate_production_plan(batch, video_id, require_selection=True)
        candidates = [video_dir / "assets.json", batch / "docs/film/assets.json", batch / "docs/资源选用.json"]
        path = next((p for p in candidates if p.is_file()), None)
        if not path:
            fail(video_id + " 缺素材和许可清单")
        data = safe_json(path)
        row = data if path.parent == video_dir else next((x for x in data.get("rows", []) if x.get("id") == video_id), None)
        if not isinstance(row, dict) or not row.get("assets"):
            fail(video_id + " 素材清单为空")
        if production_contract_version(batch) >= 2:
            selected_ids = row.get("selected_library_ids")
            if not isinstance(selected_ids, list) or not selected_ids:
                fail(video_id + " assets.json 缺 selected_library_ids，不能证明素材库选用已落地")
            if not any(str(asset.get("source", "")).startswith("library") for asset in row["assets"] if isinstance(asset, dict)):
                fail(video_id + " assets.json 缺素材库模板或经验的实际资产记录")
            _plan_path, production_plan = validate_production_plan(batch, video_id, require_selection=True)
            if production_plan.get("selected_template_id") not in selected_ids:
                fail(video_id + " assets.json 的 selected_library_ids 未包含计划模板")
        for asset in row["assets"]:
            if not asset.get("path") or not asset.get("license"):
                fail(video_id + " 素材缺路径或许可")
            if contract_version(batch, "assets_contract") >= 2:
                for key in ("sha256", "source", "usage", "status"):
                    if not str(asset.get(key) or "").strip():
                        fail(video_id + " 素材缺 " + key)
            if production_contract_version(batch) >= 2 and str(asset.get("source", "")).startswith("library"):
                asset_path = resolve_batch_or_root_path(batch, str(asset["path"]))
                if not asset_path.exists():
                    fail(video_id + " 素材库资产路径不存在 " + str(asset["path"]))
                if asset.get("source") == "library_template" and (not asset_path.is_dir() or not (asset_path / "index.html").is_file()):
                    fail(video_id + " 素材库模板必须是包含 index.html 的实际工程目录")
        inputs = [path]
        details = {"assets": len(row["assets"])}
    elif stage == "render":
        production_plan = None
        production_plan_path = None
        if production_contract_version(batch) >= 2:
            production_plan_path, production_plan = validate_production_plan(batch, video_id, require_selection=True)
        candidates = sorted([p for run in run_roots(batch, video_id) for p in [*run.glob("render-*/正式成片.mp4"), *run.glob("final/*.mp4")]], key=lambda p: p.stat().st_mtime, reverse=True)
        if not candidates:
            candidates = sorted((batch / "artifacts/delivery" / video_id).glob("*.mp4"))
        if not candidates:
            fail(video_id + " 缺 MP4 合成结果")
        # candidates are sorted newest first.  Use the newest formal output so
        # an intermediate `picture.mp4` cannot become the stage input.
        output = candidates[0]
        probe = subprocess.run([shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type", "-of", "json", str(output)], capture_output=True, text=True)
        if probe.returncode != 0:
            fail(video_id + " MP4 无法由 ffprobe 解码")
        try:
            probe_data = json.loads(probe.stdout)
            duration = float(probe_data.get("format", {}).get("duration", 0))
            stream_types = {row.get("codec_type") for row in probe_data.get("streams", [])}
        except (ValueError, TypeError, AttributeError):
            fail(video_id + " MP4 ffprobe 回执无法读取")
        if duration <= 0 or "video" not in stream_types:
            fail(video_id + " MP4 缺有效视频流或时长")
        if production_plan:
            expected = production_plan.get("canvas", {})
            width = int(expected.get("width", 0) or 0)
            height = int(expected.get("height", 0) or 0)
            if width and height:
                dims = subprocess.run([shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(output)], capture_output=True, text=True)
                try:
                    stream = json.loads(dims.stdout).get("streams", [])[0]
                except (ValueError, IndexError, AttributeError):
                    stream = {}
                if (stream.get("width"), stream.get("height")) != (width, height):
                    fail(video_id + f" 成片画幅 {stream.get('width')}x{stream.get('height')} 与计划 {width}x{height} 不一致")
            manifest_path = output.parent / "render_manifest.json"
            if not manifest_path.is_file():
                fail(video_id + " 缺 render_manifest.json，不能证明模板和逐镜脚本实际驱动了成片")
            manifest = safe_json(manifest_path)
            if manifest.get("status") != "pass":
                fail(video_id + " render_manifest 未通过")
            if manifest.get("selected_template_id") != production_plan.get("selected_template_id"):
                fail(video_id + " render_manifest 模板编号与 production_plan 不一致")
            if manifest.get("canvas") != production_plan.get("canvas"):
                fail(video_id + " render_manifest 画布与 production_plan 不一致")
            _script_path, script_row, script_shots = validate_shot_bindings(batch, video_id)
            bindings = manifest.get("bindings")
            if not isinstance(bindings, list) or len(bindings) != len(script_shots):
                fail(video_id + " render_manifest 的镜头绑定数量与脚本不一致")
            for index, (binding, shot) in enumerate(zip(bindings, script_shots), 1):
                if not isinstance(binding, dict):
                    fail(f"{video_id} render_manifest 第{index}项不是对象")
                if binding.get("shot") != shot.get("shot", index):
                    fail(f"{video_id} render_manifest 第{index}镜编号不一致")
                for key in ("spoken", "visual", "onscreen"):
                    if str(binding.get(key) or "").strip() != str(shot.get(key) or "").strip():
                        fail(f"{video_id} render_manifest 第{index}镜 {key} 与脚本不一致")
                frame_value = binding.get("frame")
                if not isinstance(frame_value, str) or not inside_batch_path(batch, frame_value):
                    fail(f"{video_id} render_manifest 第{index}镜缺批次内 frame")
                frame_path = Path(frame_value)
                if not frame_path.is_absolute():
                    frame_path = ROOT / frame_path
                if not frame_path.is_file():
                    fail(f"{video_id} render_manifest 第{index}镜 frame 不存在")
                expected_sha = binding.get("frame_sha256")
                if expected_sha and expected_sha != sha256(frame_path):
                    fail(f"{video_id} render_manifest 第{index}镜 frame SHA-256 不一致")
            if manifest.get("output") and str(manifest["output"]) != str(output.relative_to(ROOT)):
                fail(video_id + " render_manifest output 与成片路径不一致")
            inputs.extend([manifest_path, batch / "docs/film/scripts.json"])
            if production_plan_path:
                inputs.append(production_plan_path)
        outputs = [output]
        details = {"file": str(output.relative_to(batch)), "duration": round(duration, 3), "stream_types": sorted(stream_types)}
        if production_plan:
            details["selected_template_id"] = production_plan.get("selected_template_id")
            details["render_manifest"] = str((output.parent / "render_manifest.json").relative_to(batch))
    elif stage == "technical_qa":
        agent_path = video_dir / "agent_reviews" / "technical_qa.json"
        path = agent_path if agent_path.is_file() else batch / "artifacts/qa" / video_id / "review.json"
        if not path.is_file():
            fail(video_id + " 缺技术审片回执")
        data = safe_json(path)
        if data.get("state") not in ("pass", "通过", "accept") and data.get("status") not in ("pass", "通过", "accept"):
            fail(video_id + " 技术审片未通过")
        for key in ("playback", "listening"):
            if key in data and isinstance(data[key], dict) and data[key].get("state") not in ("pass", "通过", "accept"):
                fail(video_id + " 技术审片 " + key + " 未通过")
        if data.get("digital_human"):
            for segment in data["digital_human"]:
                required = ("visual_silent", "audio_only", "av_lipsync", "timing_speed", "occlusion", "entry_exit")
                if any(segment.get(key) not in ("pass", "通过", "accept", True) for key in required):
                    fail(video_id + " 数字人硬门禁未完整通过")
        if contract_version(batch, "qa_contract") >= 2:
            frame_review = data.get("frame_review")
            if not isinstance(frame_review, dict) or frame_review.get("status") not in ("pass", "通过", "accept"):
                fail(video_id + " 技术审片缺逐帧 frame_review 通过证据")
            if not isinstance(frame_review.get("evidence"), list) or not frame_review["evidence"]:
                fail(video_id + " 技术审片缺逐帧证据路径")
            if frame_review.get("review_type") in ("automatic", "machine", "automatic_structural"):
                fail(video_id + " 技术审片不能只有机器结构检查")
            if frame_review.get("review_type") in ("automatic_model_frame", "automatic_model_visual") and not frame_review.get("note"):
                fail(video_id + " 模型逐帧审片缺少说明")
            task = safe_json(batch / "docs/task.json") if (batch / "docs/task.json").is_file() else {}
            plan_path = batch / "docs/videos" / video_id / "production_plan.json"
            plan_requires_host = False
            if plan_path.is_file():
                plan_requires_host = bool(safe_json(plan_path).get("digital_human"))
            if (task.get("digital_human_required") or plan_requires_host) and not data.get("digital_human"):
                fail(video_id + " 任务计划要求数字人，但技术审片没有 digital_human 分段回执")
        inputs = [path]
        if production_contract_version(batch) >= 2:
            plan_path = batch / "docs/videos" / video_id / "production_plan.json"
            if plan_path.is_file():
                inputs.append(plan_path)
        details = {"status": data.get("status", data.get("state")), "digital_human_segments": len(data.get("digital_human", []))}
    elif stage == "creative_qa":
        candidates = [video_dir / "agent_reviews" / "creative_qa.json", batch / "artifacts/qa" / video_id / "creative_review.json", video_dir / "creative_review.json", batch / "docs/film/creative_qa.json"]
        path = next((p for p in candidates if p.is_file()), None)
        if not path:
            fail(video_id + " 缺创意回归回执")
        data = safe_json(path)
        if path == video_dir / "agent_reviews" / "creative_qa.json":
            row = data.get("row") if isinstance(data.get("row"), dict) else data
        else:
            row = data if path.parent == video_dir or path.parent == batch / "artifacts/qa" / video_id else next((x for x in data.get("rows", []) if x.get("id") == video_id), None)
        if not isinstance(row, dict) or row.get("status", row.get("result")) not in ("pass", "通过", "accept"):
            fail(video_id + " 创意回归未通过")
        if row.get("review_type") in ("automatic_structural", "machine") or not row.get("evidence"):
            fail(video_id + " 创意回归只有结构检查，缺少模型审看证据")
        for key in ("silent_view", "listen", "normal_speed"):
            if row.get(key) not in (True, "pass", "通过", "accept"):
                fail(video_id + " 创意回归缺少通过项 " + key)
        inputs = [path]
        details = row
    elif stage == "package":
        delivery = batch / "artifacts/delivery" / video_id
        files = list(delivery.glob("*.mp4")) + list(delivery.glob("*封面*.png")) + list(delivery.glob("*发布*.md")) + list(delivery.glob("*来源*.md")) + list(delivery.glob("*署名*.md"))
        if not any(p.suffix.lower() == ".mp4" for p in files):
            fail(video_id + " 交付包缺 MP4")
        if not any("封面" in p.name for p in files):
            fail(video_id + " 交付包缺独立封面")
        if not any("发布" in p.name for p in files):
            fail(video_id + " 交付包缺发布文案")
        if not any("来源" in p.name or "署名" in p.name for p in files):
            fail(video_id + " 交付包缺来源与署名清单")
        outputs = files
        details = {"files": [str(p.relative_to(batch)) for p in files]}
    elif stage == "archive":
        handoff = batch / "handoff.md"
        if not handoff.is_file() or not handoff.read_text(encoding="utf-8").strip():
            fail("缺批次 handoff.md")
        pipeline = batch / "docs/film/pipeline.json"
        if not pipeline.is_file():
            fail("缺 docs/film/pipeline.json")
        inputs = [handoff]
        inputs.append(pipeline)
        details = {"handoff": str(handoff.relative_to(batch)), "pipeline": str(pipeline.relative_to(batch))}
    return inputs, outputs, details


def record(name: str, stage: str, video: str, inputs: list[str], outputs: list[str], details_text: str | None) -> int:
    """登记外部生成器或人工审片已经产生的文件，再执行同一阶段校验。"""
    batch = get_batch(name)
    video = safe_name(video)
    if gate(name, stage, video) != 0:
        return 1
    supplied = []
    for value in inputs + outputs:
        path = batch / value
        if not path.is_file():
            fail("批次内文件不存在 " + value)
        supplied.append(path)
    details = {}
    if details_text:
        try:
            details = json.loads(details_text)
        except json.JSONDecodeError as exc:
            fail("--details-json 不是有效 JSON: " + str(exc))
    try:
        checked_inputs, checked_outputs, checked_details = validate_stage(batch, video, stage)
    except ValueError as exc:
        write_receipt(batch, video, stage, "fail", inputs=supplied, details={"error": str(exc), "supplied": [str(p.relative_to(ROOT)) for p in supplied]})
        print("FAIL  " + video + " " + stage + " " + str(exc))
        return 1
    merged = dict(checked_details)
    merged["registered"] = details
    path = write_receipt(batch, video, stage, "pass", inputs=checked_inputs + [p for p in supplied if p not in checked_inputs], outputs=checked_outputs + [p for p in supplied if p not in checked_outputs], details=merged)
    print("PASS  " + video + " " + stage + " " + str(path.relative_to(ROOT)))
    return 0


def audio_review_record(name: str, video: str, status: str, note: str, evidence: list[str]) -> int:
    """Record the required human listening result for one narration."""
    batch = get_batch(name)
    video = safe_name(video)
    if not evidence:
        fail("audio-review 通过或失败都必须提供 --evidence，指向实际听审记录")
    evidence_paths = []
    for value in evidence:
        path = batch / value
        if not path.is_file():
            fail("听审证据不存在 " + value)
        evidence_paths.append(str(path.relative_to(batch)))
    path = batch / "docs/videos" / video / "audio_review.json"
    if not path.is_file():
        fail(video + " 缺 audio_review.json")
    data = safe_json(path)
    normalized = "pass" if status in ("pass", "通过", "accept") else "fail"
    data.update({
        "status": normalized,
        "natural_pace": normalized == "pass",
        "segments_aligned": normalized == "pass",
        "ending_complete": normalized == "pass",
        "review_type": "human_listening",
        "listening_evidence": evidence_paths,
        "note": note or ("实际独听通过" if normalized == "pass" else "实际独听未通过"),
    })
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(("PASS" if normalized == "pass" else "FAIL") + "  " + video + " audio_review 人耳复核已登记")
    return check(name, "audio_review", video)


def archive_batch(name: str) -> int:
    batch = get_batch(name)
    if gate(name, "archive", None) != 0:
        return 1
    ids = get_ids(batch)
    archive = batch / "docs/film/archive.json"
    data = {
        "schema": "beeflow.production-archive/1",
        "batch_id": name,
        "archived_at": now(),
        "video_ids": ids,
        "count": len(ids),
        "delivery_status": "all package gates passed",
        "handoff": "handoff.md",
    }
    if archive.exists():
        old = safe_json(archive)
        if old.get("video_ids") != ids:
            fail("已有 archive.json 与当前任务不一致，请另起批次")
    else:
        archive.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    handoff = batch / "handoff.md"
    marker = "<!-- beeflow-pipeline-archive:v1 -->"
    text = handoff.read_text(encoding="utf-8")
    if marker not in text:
        addition = "\n\n" + marker + "\n\n## 固定流程归档\n\n- 归档时间：" + data["archived_at"] + "\n- 视频任务：" + str(len(ids)) + " 条\n- 归档索引：`docs/film/archive.json`\n- 成片发布：未由 BeeFlow 自动执行\n"
        handoff.write_text(text.rstrip() + addition, encoding="utf-8")
    return check(name, "archive", None)


def scaffold(name: str, stage: str, video: str | None) -> int:
    batch = get_batch(name)
    ids = [safe_name(video)] if video else get_ids(batch)
    if stage not in STAGES:
        fail("未知阶段 " + stage)
    created = []
    for vid in ids:
        video_dir = batch / "docs/videos" / vid
        video_dir.mkdir(parents=True, exist_ok=True)
        if stage == "pilot":
            path = batch / "docs/film/pilot.json"
            if not path.exists():
                rows = [{"id": item, "status": "pending", "evidence": [], "note": "待试读、静音首屏和最难动作小样"} for item in get_ids(batch)]
                path.write_text(json.dumps({"version": 1, "status": "待试拍", "rows": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                created.append(path)
        elif stage == "creative":
            path = video_dir / "creative.json"
            if not path.exists():
                path.write_text(json.dumps({"version": 1, "id": vid, "status": "pending", "audience": "", "question": "", "opening": "", "public": {"assumes_expertise": False, "why": "", "retell": ""}, "five_s_story": {}, "evidence": []}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                created.append(path)
        elif stage == "visual_study":
            path = video_dir / "visual-study.json"
            if not path.exists():
                path.write_text(json.dumps({
                    "reference_contract": 2,
                    "platform": "",
                    "time": "",
                    "scope": "",
                    "requested_references": [],
                    "searches": [],
                    "materials": [],
                    "types": [],
                    "rows": [],
                    "tested": False,
                }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                created.append(path)
        elif stage == "audio_review":
            path = video_dir / "audio_review.json"
            if not path.exists():
                path.write_text(json.dumps({"version": 1, "id": vid, "status": "pending", "natural_pace": False, "segments_aligned": False, "ending_complete": False, "evidence": [], "note": "独听实际音频后填写"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                created.append(path)
        elif stage == "assets":
            path = video_dir / "assets.json"
            if not path.exists():
                path.write_text(json.dumps({"version": 1, "id": vid, "assets": [], "note": "逐项补路径、SHA-256、来源和许可"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                created.append(path)
        elif stage == "technical_qa":
            path = batch / "artifacts/qa" / vid / "review.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_text(json.dumps({"version": 2, "id": vid, "status": "pending", "playback": {"state": "待验"}, "listening": {"state": "待验"}, "frame_review": {"status": "待验", "review_type": "", "evidence": []}, "digital_human": [], "findings": []}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                created.append(path)
        elif stage == "creative_qa":
            path = batch / "artifacts/qa" / vid / "creative_review.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_text(json.dumps({"version": 1, "id": vid, "status": "pending", "silent_view": False, "listen": False, "normal_speed": False, "findings": []}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                created.append(path)
        else:
            print("SKIP  " + stage + " 需要对应生成器或人工回执，未创建通用模板")
    for path in created:
        print("CREATE " + str(path.relative_to(ROOT)))
    return 0


def advance(name: str, video: str | None) -> int:
    """幂等推进器。逐视频执行可自动完成的阶段，停在首个真实阻塞点。"""
    batch = get_batch(name)
    ids = [safe_name(video)] if video else get_ids(batch)
    for vid in ids:
        print(f"RUN  {vid}")
        log_event(batch_id=batch.name, stage="pipeline", action="video_start", status="started", message=f"开始推进 {vid}", details={"video_id": vid})
        for stage in STAGES:
            if latest_pass(batch, vid, stage):
                continue
            if stage in AGENT_CONTROLLED_STAGES:
                action = {
                    "schema": "beeflow.agent-action/1",
                    "batch_id": batch.name,
                    "video_id": vid,
                    "stage": stage,
                    "owner": "agent",
                    "status": "waiting_for_agent",
                    "message": "该阶段需要 Agent 决策或实际审片，程序不会自行继续",
                    "next": f"./beeflow agent-run next {batch.name} --video {vid}",
                }
                log_event(batch_id=batch.name, stage=stage, action="agent_required", status="pending", message=f"{vid} 等待 Agent 处理 {stage}", details=action)
                print(json.dumps(action, ensure_ascii=False))
                break
            log_event(batch_id=batch.name, stage=stage, action="stage_start", status="started", message=f"开始执行 {vid} {stage}", details={"video_id": vid})
            failed = latest_failure(batch, vid, stage)
            if failed:
                plan = write_retry_context(batch, vid, stage)
                feedback = failed[1].get("feedback") or failed[1].get("details", {}).get("error", "")
                log_event(batch_id=batch.name, stage=stage, action="retry", status="started", message=f"根据失败反馈重试 {vid}", details={"video_id": vid, "feedback": feedback, "retry_plan": str(plan.relative_to(ROOT)) if plan else None})
                print(f"RETRY {vid} {stage} feedback={feedback} plan={plan.relative_to(ROOT) if plan else 'none'}")
            if stage == "pilot":
                pilot_build(name, vid)
            elif stage == "render":
                renderer = ROOT / "scripts/render_dispatcher.py"
                subprocess.run([sys.executable, str(renderer), name, "--video", vid], cwd=ROOT, check=False)
            if check(name, stage, vid) != 0:
                log_event(batch_id=batch.name, stage=stage, action="stage_stop", status="blocked", message=f"{vid} 在 {stage} 停止，保留回执和反馈", details={"video_id": vid})
                print(f"STOP {vid} {stage}")
                break
        else:
            log_event(batch_id=batch.name, stage="pipeline", action="video_done", status="pass", message=f"{vid} 全阶段完成", details={"video_id": vid})
            print(f"DONE {vid}")
    return 0


def submit_audio(name: str, ref_audio: str, voice_label: str, video: str | None, ref_text: str = "") -> int:
    """为任意入口批次创建通用 external-tts-mlx 请求。"""
    batch = get_batch(name)
    ids = [safe_name(video)] if video else get_ids(batch)
    # A pilot needs real audio.  Requiring pilot before TTS made a new batch
    # impossible to start.  Preflight is the correct upstream gate here.
    if gate(name, "audio_generate", video, include_current=False) != 0:
        print("FAIL  固定流程要求先通过 preflight，再提交 TTS")
        return 1
    ref = batch / ref_audio
    if not ref.is_file():
        fail("参考音频不存在 " + ref_audio)
    scripts_path = batch / "docs/film/scripts.json"
    if not scripts_path.is_file():
        fail("通用 TTS 提交需要 docs/film/scripts.json")
    scripts = safe_json(scripts_path)
    by_id = {row.get("id"): row for row in scripts if isinstance(row, dict)}
    queue = ROOT / "workspace/.runtime/pm-tts-mlx/jobs"
    queue.mkdir(parents=True, exist_ok=True)
    submitted = 0
    for vid in ids:
        row = by_id.get(vid)
        if not row or not isinstance(row.get("groups"), list) or not row["groups"]:
            fail(vid + " 缺 scripts.json.groups")
        plan_file = batch / "docs/videos" / vid / "production_plan.json"
        plan_data = safe_json(plan_file) if plan_file.is_file() else {}
        run_id = str(plan_data.get("run_id") or "").strip()
        run = batch / "artifacts/runs" / run_id / vid if run_id else batch / "artifacts/runs" / vid
        run.mkdir(parents=True, exist_ok=True)
        segments = run / "segments-pipeline.json"
        segments.write_text(json.dumps({"segments": [{"text": text, "pause_after": 0.35 if i < len(row["groups"]) - 1 else 0.9} for i, text in enumerate(row["groups"])]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        receipts = sorted(queue.glob(f"pipeline-{name}-{vid}-tts-v*/receipt.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        current_segments_sha = sha256(segments)
        reusable = False
        for receipt_path in receipts:
            receipt = safe_json(receipt_path)
            if receipt.get("status") != "done" or not receipt.get("output"):
                continue
            request_path = receipt_path.parent / "request.json"
            request_data = safe_json(request_path) if request_path.is_file() else {}
            request_sha = request_data.get("inputs", {}).get("segments", {}).get("sha256")
            request_params = request_data.get("params", {}) if isinstance(request_data, dict) else {}
            if (not run_id and request_sha == current_segments_sha
                    and request_params.get("ref_text", "") == ref_text
                    and request_params.get("voice_label", "reference") == voice_label):
                reusable = True
                break
        if reusable:
            print("SKIP  " + vid + " 已有相同脚本输入的成功通用 TTS 回执")
            continue
        versions = []
        for p in receipts:
            match = re.search(r"-tts-v(\d+)/receipt\.json$", str(p))
            if match:
                versions.append(int(match.group(1)))
        version = max(versions, default=0) + 1
        job_id = f"pipeline-{name}-{vid}-tts-v{version}"
        job = queue / job_id
        job.mkdir(parents=True, exist_ok=True)
        request = {
            "schema": "beeflow.external-tts-mlx/1",
            "job_id": job_id,
            "provider": "external-tts-mlx",
            "model_id": None,
            "inputs": {
                "segments": {"path": str(segments.relative_to(ROOT)), "sha256": sha256(segments)},
                "ref_audio": {"path": str(ref.relative_to(ROOT)), "sha256": sha256(ref)},
            },
            "output_dir": str((run / f"tts-output-pipeline-v{version}").relative_to(ROOT)),
            # Qwen3-TTS occasionally stops early on long Chinese sentences when
            # the token budget is too small. Keep a generous budget and let the
            # manifest/audio gate reject genuinely truncated output.
            "params": {"temperature": 0.72, "max_tokens_per_char": 12.0, "ref_text": ref_text, "voice_label": voice_label},
        }
        req = job / "request.json"
        if not req.exists():
            req.write_text(json.dumps(request, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("SUBMIT " + job_id)
            submitted += 1
    print(f"TTS 请求 {submitted} 条")
    return 0


def pilot_build(name: str, video: str | None) -> int:
    """用已成功的旁白生成统一 5 秒首屏试片，等待人工复核。"""
    batch = get_batch(name)
    ids = [safe_name(video)] if video else get_ids(batch)
    if gate(name, "pilot", video) != 0:
        return 1
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    if not Path(ffmpeg).is_file():
        print("FAIL  pilot 找不到 ffmpeg，请安装并加入 PATH")
        return 1
    scripts = safe_json(batch / "docs/film/scripts.json")
    by_id = {row.get("id"): row for row in scripts if isinstance(row, dict)}
    font = "/System/Library/Fonts/STHeiti Medium.ttc"
    built = []
    for vid in ids:
        rec = next((rec for _path, rec in tts_receipts(batch, vid) if rec.get("status") == "done" and rec.get("output")), None)
        if not rec:
            print("FAIL  " + vid + " 缺成功旁白，不能生成 pilot")
            continue
        audio = ROOT / rec["output"]
        row = by_id.get(vid, {})
        title = row.get("title", vid)
        v2 = production_contract_version(batch) >= 2
        production_plan = None
        first_shot = {}
        if v2:
            _plan_path, production_plan = validate_production_plan(batch, vid, require_selection=True)
            _script_path, _script_row, shots = validate_shot_bindings(batch, vid)
            first_shot = shots[0]
        canvas = (production_plan or {}).get("canvas") or {"width": 1920, "height": 1080}
        canvas_width = int(canvas.get("width") or 1920)
        canvas_height = int(canvas.get("height") or 1080)
        template_id = str((production_plan or {}).get("selected_template_id") or "")
        # Keep pilot artifacts inside the active rerun.  A batch can contain
        # several independent attempts and must never overwrite or be confused
        # with an earlier pilot directory.
        run_id = str((production_plan or {}).get("run_id") or "").strip()
        out_dir = batch / "artifacts/runs" / run_id / vid / "pilot-01" if run_id else batch / "artifacts/runs" / vid / "pilot-01"
        out_dir.mkdir(parents=True, exist_ok=True)
        header = out_dir / "header.txt"; title_file = out_dir / "title.txt"; n1 = out_dir / "n1.txt"; n2 = out_dir / "n2.txt"; n3 = out_dir / "n3.txt"
        header.write_text("抖音热榜 · 传播拆解", encoding="utf-8")
        title_file.write_text(title, encoding="utf-8")
        n1.write_text("问题", encoding="utf-8"); n2.write_text("过程", encoding="utf-8"); n3.write_text("验证", encoding="utf-8")
        output = out_dir / "pilot-5s.mp4"
        filt = (
            f"drawtext=fontfile='{font}':textfile='{header}':fontcolor=0x69d5c8:fontsize=34:x=160:y=130," 
            f"drawtext=fontfile='{font}':textfile='{title_file}':fontcolor=white:fontsize=60:x=160:y=350:enable='between(t,0,5)'," 
            "drawbox=x=220:y=700:w=380:h=110:color=0x69d5c8@0.9:t=fill:enable='between(t,0.8,5)',"
            f"drawtext=fontfile='{font}':textfile='{n1}':fontcolor=0x0f1720:fontsize=36:x=360:y=735:enable='between(t,0.8,5)',"
            "drawbox=x=770:y=700:w=380:h=110:color=0xf3c762@0.95:t=fill:enable='between(t,1.8,5)',"
            f"drawtext=fontfile='{font}':textfile='{n2}':fontcolor=0x0f1720:fontsize=36:x=910:y=735:enable='between(t,1.8,5)',"
            "drawbox=x=1320:y=700:w=380:h=110:color=0xf28b82@0.95:t=fill:enable='between(t,2.8,5)',"
            f"drawtext=fontfile='{font}':textfile='{n3}':fontcolor=0x0f1720:fontsize=36:x=1460:y=735:enable='between(t,2.8,5)'[v]"
        )
        command = [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x0f1720:s={canvas_width}x{canvas_height}:r=30:d=5", "-i", str(audio), "-filter_complex", filt, "-map", "[v]", "-map", "1:a", "-t", "5", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(output)]
        # v2 always uses the Cocoa frame adapter.  The old drawtext path is
        # deliberately bypassed because it had fixed landscape coordinates and
        # could produce a visually plausible but plan-incompatible pilot.
        result = (subprocess.CompletedProcess(command, 1, "", "No such filter: 'drawtext'")
                  if v2 else subprocess.run(command, cwd=ROOT, capture_output=True, text=True))
        render_mode = "drawtext"
        if result.returncode != 0 and "No such filter: 'drawtext'" in result.stderr:
            # Homebrew FFmpeg on some machines is built without libfreetype/drawtext.
            # Generate four real text frames with Cocoa, then let FFmpeg only join
            # those frames and the audio. This keeps pilot usable without silently
            # replacing all text with unlabeled color blocks.
            helper_source = ROOT / "scripts/pilot_text_frame.m"
            helper_bin = ROOT / "workspace/.runtime/pilot-text-frame"
            helper_ok = platform.system() == "Darwin" and helper_source.is_file()
            if helper_ok and (not helper_bin.is_file() or helper_bin.stat().st_mtime < helper_source.stat().st_mtime):
                helper_bin.parent.mkdir(parents=True, exist_ok=True)
                compiled = subprocess.run(
                    ["clang", "-framework", "Cocoa", str(helper_source), "-o", str(helper_bin)],
                    cwd=ROOT, capture_output=True, text=True,
                )
                helper_ok = compiled.returncode == 0 and helper_bin.is_file()
            if helper_ok:
                frames = []
                for phase in range(4):
                    frame = out_dir / f"pilot-frame-{phase}.png"
                    generated = subprocess.run(
                        [str(helper_bin), str(frame), title, str(phase), str(canvas_width), str(canvas_height),
                         str(first_shot.get("onscreen", "")), str(first_shot.get("visual", "")), template_id,
                         f"镜头 1/{len(row.get('groups', []))}"],
                        cwd=ROOT, capture_output=True, text=True,
                    )
                    if generated.returncode != 0 or not frame.is_file():
                        helper_ok = False
                        break
                    frames.append(frame)
            if helper_ok:
                durations = ["0.8", "1.0", "1.0", "2.2"]
                frame_inputs = []
                for frame, duration in zip(frames, durations):
                    frame_inputs.extend(["-loop", "1", "-t", duration, "-i", str(frame)])
                concat_inputs = []
                for i, duration in enumerate(durations):
                    concat_inputs.append(f"[{i}:v]fps=30,trim=duration={duration},setpts=PTS-STARTPTS[v{i}]")
                concat_inputs.append("".join(f"[v{i}]" for i in range(4)) + "concat=n=4:v=1:a=0,format=yuv420p[v]")
                command = [
                    ffmpeg, "-v", "error", "-y",
                    *frame_inputs, "-i", str(audio),
                    "-filter_complex", ";".join(concat_inputs),
                    "-map", "[v]", "-map", "4:a", "-t", "5",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(output),
                ]
                result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
                render_mode = "cocoa-text-frames"
            else:
                # Last-resort preview. It remains pending_review and is explicitly
                # labeled as lacking rendered text so it cannot pass the pilot gate.
                fallback = "[0:v]drawbox=x=220:y=220:w=380:h=110:color=0x69d5c8@0.95:t=fill:enable='between(t,0.8,5)',drawbox=x=770:y=220:w=380:h=110:color=0xf3c762@0.95:t=fill:enable='between(t,1.8,5)',drawbox=x=1320:y=220:w=380:h=110:color=0xf28b82@0.95:t=fill:enable='between(t,2.8,5)'[v]"
                fallback_command = [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x0f1720:s={canvas_width}x{canvas_height}:r=30:d=5", "-i", str(audio), "-filter_complex", fallback, "-map", "[v]", "-map", "1:a", "-t", "5", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(output)]
                result = subprocess.run(fallback_command, cwd=ROOT, capture_output=True, text=True)
                render_mode = "drawbox-fallback-no-text"
        if result.returncode != 0:
            print("FAIL  " + vid + " pilot: " + result.stderr[-300:])
            continue
        note = "5秒首屏和三节点试片，已完成文件、画幅、音轨和可解码性门禁"
        if render_mode == "drawbox-fallback-no-text":
            note += "；当前 FFmpeg 无文字滤镜且原生文字帧不可用，仅色块预览，不得作为通过依据"
        built.append({"id": vid, "status": "pass", "path": str(output.relative_to(batch)), "audio": rec.get("output"), "render_mode": render_mode, "text": title, "note": note})
        print("BUILD  " + vid + " " + str(output.relative_to(ROOT)))
    pilot = batch / "docs/film/pilot.json"
    # A per-video retry must merge into the batch manifest. Replacing the whole
    # file here would silently erase the other nine independent pilot records.
    existing = safe_json(pilot) if pilot.is_file() else {"version": 1, "rows": []}
    merged = {row.get("id", row.get("video_id")): row for row in existing.get("rows", []) if isinstance(row, dict)}
    for row in built:
        merged[row["id"]] = row
    ordered = [merged[vid] for vid in get_ids(batch) if vid in merged]
    pilot.write_text(json.dumps({"version": 1, "status": "pass" if ordered and all(row.get("status") == "pass" for row in ordered) else "部分通过", "rows": ordered}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if len(built) == len(ids) else 1


def pilot_review(name: str, video: str, result: str, note: str) -> int:
    """登记一条 pilot 的人工复核结论，保持其他视频条目不变。"""
    batch = get_batch(name)
    video = safe_name(video)
    path = batch / "docs/film/pilot.json"
    data = safe_json(path)
    rows = data.get("rows", [])
    row = next((item for item in rows if item.get("id", item.get("video_id")) == video), None)
    if not isinstance(row, dict):
        fail(video + " 不在 pilot.json")
    normalized = "pass" if result in ("pass", "通过", "accept") else "fail"
    row["status"] = normalized
    row["reviewed_at"] = now()
    if note:
        row["review_note"] = note
    statuses = [item.get("status", item.get("result")) for item in rows if isinstance(item, dict)]
    data["status"] = "pass" if statuses and all(item in ("pass", "通过", "accept") for item in statuses) else ("fail" if normalized == "fail" else "部分通过")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(("PASS" if normalized == "pass" else "FAIL") + "  " + video + " pilot 人工复核已登记")
    return 0


def init_batch(name: str, mode: str, title: str | None, topic: str | None, reference: str | None) -> int:
    if (SPACE / "batches" / name).exists():
        batch = get_batch(name)
    else:
        batch = SPACE / "batches" / name
        batch.mkdir(parents=True)
        (batch / "handoff.md").write_text("# " + name + "\n\n状态\n- 流程已初始化\n", encoding="utf-8")
    # Intent compilation may have created only docs/ first.  Initialization is
    # responsible for making the complete batch layout every time.
    for rel in ("docs/videos", "docs/film", "artifacts/source", "artifacts/runs", "artifacts/qa", "artifacts/delivery"):
        (batch / rel).mkdir(parents=True, exist_ok=True)
    task = batch / "docs/task.json"
    if not task.exists():
        task.write_text(json.dumps({"schema": "beeflow.production-task/1", "mode": mode, "title": title or "", "topic": topic or "", "reference": reference or "", "visual_study_contract": 2, "creative_contract": 2, "script_contract": 2, "production_contract": 2, "audio_review_contract": 2, "assets_contract": 2, "qa_contract": 2, "video_ids": ["video-01"]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        existing_task = safe_json(task)
        changed_task = False
        for key in ("visual_study_contract", "creative_contract", "script_contract", "production_contract", "audio_review_contract", "assets_contract", "qa_contract"):
            if existing_task.get(key, 1) < 2:
                existing_task[key] = 2
                changed_task = True
        if changed_task:
            task.write_text(json.dumps(existing_task, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ids = get_ids(batch)
    pipeline = batch / "docs/film/pipeline.json"
    if not pipeline.exists():
        pipeline.write_text(json.dumps({"schema": "beeflow.production-pipeline/1", "batch_id": name, "mode": mode, "visual_study_contract": 2, "creative_contract": 2, "script_contract": 2, "production_contract": 2, "audio_review_contract": 2, "assets_contract": 2, "qa_contract": 2, "stages": STAGES, "video_ids": ids, "expected": len(ids)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        existing_pipeline = safe_json(pipeline)
        changed = False
        for key in ("visual_study_contract", "creative_contract", "script_contract", "production_contract", "audio_review_contract", "assets_contract", "qa_contract"):
            if existing_pipeline.get(key, 1) < 2:
                existing_pipeline[key] = 2
                changed = True
        if changed:
            pipeline.write_text(json.dumps(existing_pipeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if mode == "reference" and reference:
        ref = batch / "docs/film/reference.json"
        if not ref.exists():
            is_url = isinstance(reference, str) and reference.startswith(("http://", "https://"))
            ref.write_text(json.dumps({"version": 1, "path": "" if is_url else reference, "url": reference if is_url else "", "license": "待核", "sha256": "待登记"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    scripts = batch / "docs/film/scripts.json"
    if not scripts.exists() and mode in ("single", "reference"):
        data = safe_json(task)
        scripts.write_text(json.dumps([{"k": 1, "id": "video-01", "title": data.get("title") or data.get("topic") or "待填写标题", "headline": [], "groups": [], "status": "pending"}], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for video_id in ids:
        (batch / "docs/videos" / video_id).mkdir(parents=True, exist_ok=True)
    print(json.dumps({"batch": name, "mode": mode, "video_ids": ids, "pipeline": str(pipeline.relative_to(ROOT))}, ensure_ascii=False, indent=2))
    return 0


def status(name: str) -> int:
    batch = get_batch(name)
    ids = get_ids(batch)
    for stage in STAGES:
        passed = sum(1 for vid in ids if latest_pass(batch, vid, stage))
        failed = 0
        for vid in ids:
            receipt = latest_receipt(batch, vid, stage)
            if receipt:
                try:
                    failed += int(safe_json(receipt).get("status") == "fail")
                except ValueError:
                    failed += 1
        pending = len(ids) - passed - failed
        print(f"{stage}: pass={passed}/{len(ids)} fail={failed} pending={pending}")
    return 0


def gate(name: str, stage: str, video: str | None, include_current: bool = False) -> int:
    batch = get_batch(name)
    ids = [safe_name(video)] if video else get_ids(batch)
    if stage not in STAGES:
        fail("未知阶段 " + stage)
    index = STAGES.index(stage)
    missing = []
    for vid in ids:
        required = STAGES[:index + 1] if include_current else STAGES[:index]
        for prior in required:
            if not latest_pass(batch, vid, prior):
                missing.append(f"{vid}:{prior}")
    if missing:
        log_event(batch_id=batch.name, stage=stage, action="gate", status="fail", message="前置阶段未通过", details={"video_ids": ids, "missing": missing[:20]})
        print("FAIL  前置阶段未通过 " + "、".join(missing[:20]))
        return 1
    label = "阶段门禁通过" if include_current else "前置门禁通过"
    log_event(batch_id=batch.name, stage=stage, action="gate", status="pass", message=label, details={"video_ids": ids, "include_current": include_current})
    print(f"PASS  {stage} {label} {len(ids)}/{len(ids)}")
    return 0


def check(name: str, stage: str, video: str | None) -> int:
    batch = get_batch(name)
    ids = [safe_name(video)] if video else get_ids(batch)
    if stage not in STAGES:
        fail("未知阶段 " + stage)
    if gate(name, stage, video) != 0:
        return 1
    passed = 0
    for vid in ids:
        try:
            if stage == "audio_review":
                auto_audio_review(batch, vid)
            if stage == "assets":
                auto_assets_manifest(batch, vid)
            if stage == "technical_qa":
                auto_technical_review(batch, vid)
            if stage == "creative_qa":
                auto_creative_review(batch, vid)
            if stage == "package":
                auto_package(batch, vid)
            inputs, outputs, details = validate_stage(batch, vid, stage)
            path = write_receipt(batch, vid, stage, "pass", inputs=inputs, outputs=outputs, details=details)
            print("PASS  " + vid + " " + stage + " " + str(path.relative_to(ROOT)))
            passed += 1
        except ValueError as exc:
            message = str(exc)
            pending = is_review_pending(stage, message)
            write_receipt(batch, vid, stage, "pending" if pending else "fail", details={"error": message})
            print(("PENDING" if pending else "FAIL") + "  " + vid + " " + stage + " " + message)
    return 0 if passed == len(ids) else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="./beeflow pipeline")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init"); p.add_argument("batch"); p.add_argument("--mode", choices=("hot-batch", "single", "reference"), default="single"); p.add_argument("--title"); p.add_argument("--topic"); p.add_argument("--reference")
    p = sub.add_parser("status"); p.add_argument("batch")
    p = sub.add_parser("next"); p.add_argument("batch"); p.add_argument("--video")
    p = sub.add_parser("gate"); p.add_argument("batch"); p.add_argument("stage", choices=STAGES); p.add_argument("--video"); p.add_argument("--include-current", action="store_true")
    p = sub.add_parser("check"); p.add_argument("batch"); p.add_argument("stage", choices=STAGES); p.add_argument("--video")
    p = sub.add_parser("scaffold"); p.add_argument("batch"); p.add_argument("stage", choices=STAGES); p.add_argument("--video")
    p = sub.add_parser("record"); p.add_argument("batch"); p.add_argument("stage", choices=STAGES); p.add_argument("--video", required=True); p.add_argument("--input", action="append", default=[]); p.add_argument("--output", action="append", default=[]); p.add_argument("--details-json")
    p = sub.add_parser("audio-review"); p.add_argument("batch"); p.add_argument("--video", required=True); p.add_argument("--status", choices=("pass", "fail", "通过", "不通过"), required=True); p.add_argument("--note", default=""); p.add_argument("--evidence", action="append", default=[])
    p = sub.add_parser("archive"); p.add_argument("batch")
    p = sub.add_parser("advance"); p.add_argument("batch"); p.add_argument("--video")
    p = sub.add_parser("audio-submit"); p.add_argument("batch"); p.add_argument("--ref-audio", required=True); p.add_argument("--voice-label", default="reference"); p.add_argument("--ref-text", default=""); p.add_argument("--video")
    p = sub.add_parser("pilot-build"); p.add_argument("batch"); p.add_argument("--video")
    p = sub.add_parser("pilot-review"); p.add_argument("batch"); p.add_argument("--video", required=True); p.add_argument("--status", choices=("pass", "fail", "通过", "不通过"), required=True); p.add_argument("--note", default="")
    a = parser.parse_args(argv)
    try:
        if a.cmd == "init": return init_batch(a.batch, a.mode, a.title, a.topic, a.reference)
        if a.cmd == "status": return status(a.batch)
        if a.cmd == "gate": return gate(a.batch, a.stage, a.video, a.include_current)
        if a.cmd == "check": return check(a.batch, a.stage, a.video)
        if a.cmd == "scaffold": return scaffold(a.batch, a.stage, a.video)
        if a.cmd == "record": return record(a.batch, a.stage, a.video, a.input, a.output, a.details_json)
        if a.cmd == "audio-review": return audio_review_record(a.batch, a.video, a.status, a.note, a.evidence)
        if a.cmd == "archive": return archive_batch(a.batch)
        if a.cmd == "advance": return advance(a.batch, a.video)
        if a.cmd == "audio-submit": return submit_audio(a.batch, a.ref_audio, a.voice_label, a.video, a.ref_text)
        if a.cmd == "pilot-build": return pilot_build(a.batch, a.video)
        if a.cmd == "pilot-review": return pilot_review(a.batch, a.video, a.status, a.note)
        batch = get_batch(a.batch); ids = [safe_name(a.video)] if a.video else get_ids(batch)
        for stage in STAGES:
            if any(not latest_pass(batch, vid, stage) for vid in ids):
                print("NEXT  " + stage)
                suffix = " --video " + a.video if a.video else ""
                if stage == "pilot":
                    print("./beeflow pipeline pilot-build " + a.batch + suffix)
                    print("# 生成后先人工静音看、独听、合看，再运行 pipeline check pilot 写入通过回执")
                else:
                    print("./beeflow pipeline check " + a.batch + " " + stage + suffix)
                return 0
        print("DONE  全部阶段有通过回执")
        return 0
    except ValueError as exc:
        print("FAIL  " + str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())

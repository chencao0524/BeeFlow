#!/usr/bin/env python3
"""Local read-only dashboard for a BeeFlow batch and its execution log."""
from __future__ import annotations

import argparse
import json
import mimetypes
import shutil
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "workspace"
STAGES = [
    "topic_evidence", "creative", "visual_study", "script", "preflight",
    "audio_generate", "audio_review", "pilot", "assets", "render",
    "technical_qa", "creative_qa", "package", "archive",
]


def safe_batch(name: str) -> Path:
    if not name or "/" in name or "\\" in name or ".." in name:
        raise ValueError("批次名必须是单层目录")
    path = SPACE / "batches" / name
    if not path.is_dir():
        raise ValueError("批次不存在 " + name)
    return path


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def latest_receipt(batch: Path, video: str, stage: str):
    root = batch / "artifacts" / "pipeline" / video / stage
    files = sorted(root.glob("*/receipt.json"), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    return read_json(files[0], None) if files else None


def effective_stage_status(batch: Path, video: str, stage: str, receipt: dict | None) -> str:
    """Mirror the pipeline's stale-receipt rules in the read-only dashboard.

    A historical ``pass`` must not remain green after the production contract,
    plan, script or manifest changed.  The previous dashboard displayed the
    raw receipt and therefore made old downstream passes look current.
    """
    if not isinstance(receipt, dict):
        return "pending"
    if receipt.get("status") != "pass":
        return str(receipt.get("status") or "pending")
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        from production_pipeline import latest_pass as pipeline_latest_pass
        if pipeline_latest_pass(batch, video, stage) is None:
            return "pending"
    except Exception:
        # A dashboard read must remain available while a receipt is being
        # repaired.  Unknown validity is pending, never a green pass.
        return "pending"
    return "pass"


def deliverable_paths(batch: Path, video: str) -> list[str]:
    root = batch / "artifacts/delivery"
    if not root.is_dir():
        return []
    out = []
    for path in sorted(root.rglob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
        rel_delivery = path.relative_to(root)
        synthetic = str(rel_delivery.with_suffix(""))
        if video == synthetic or video in path.parts or path.parent.name == video:
            out.append(str(path.relative_to(batch)))
    return out[:12]


CONTENT_STAGES = {"topic_evidence", "creative", "visual_study", "script", "preflight"}


def production_plan_data(batch: Path, video: str, script_rows: dict, topic_rows: dict) -> dict:
    """Read the recorded model decision for one video.

    New batches should write docs/videos/<video>/production_plan.json. Older
    batches receive a derived view from their script and visual-study records.
    """
    path = batch / "docs/videos" / video / "production_plan.json"
    if path.is_file():
        data = read_json(path, {})
        if isinstance(data, dict):
            return data
    script = script_rows.get(video, {})
    study = read_json(batch / "docs/视觉研究.json", {})
    row = next((x for x in study.get("rows", []) if x.get("video_id") == video), {})
    return {
        "schema": "beeflow.production-plan/derived",
        "status": "derived_from_existing_records",
        "format": script.get("direction", "") or row.get("type", ""),
        "ppt": "未记录",
        "digital_human": "未记录",
        "gpu_generation": "未记录",
        "template": ", ".join(script.get("library_ids", [])),
        "voice": "未记录",
        "assets": "未记录",
        "music_sound": "未记录",
        "storyboard": "已记录在 docs/film/scripts.json",
        "reference_breakdown": [],
        "conclusion": "仅展示已有脚本和视觉研究字段，不能视为完整制作决策。",
    }


def stage_content(batch: Path, video: str, stage: str, script_rows: dict, topic_rows: dict) -> dict | None:
    """Return a compact, human-readable view for the planning stages.

    The dashboard intentionally exposes planning content only. Technical stages
    keep their payloads in receipts and remain status/progress-only here.
    """
    if stage == "topic_evidence":
        row = topic_rows.get(video, {})
        if not row:
            return None
        return {
            "summary": f"#{row.get('rank', '?')} · {row.get('term', '')} · {row.get('value', '')}",
            "items": [
                f"平台：{row.get('platform', '')}｜榜单：{row.get('scope', '')}｜日期：{row.get('at', '')}",
                f"普通问题：{row.get('public_question', '')}",
                f"选题理由：{row.get('selection_reason', '')}",
                f"事实边界：{row.get('fact_check_required', '')}",
                f"来源：{row.get('url', '')}",
            ],
        }
    if stage == "creative":
        row = read_json(batch / "docs/videos" / video / "creative.json", {})
        if not row:
            return None
        public = row.get("public", {})
        story = row.get("five_s_story", {})
        return {
            "summary": row.get("opening", ""),
            "items": [
                f"受众：{row.get('audience', '')}",
                f"核心问题：{row.get('question', '')}",
                f"大众复述：{public.get('retell', '')}",
                f"停留点：{story.get('stop', {}).get('unexpected_point', '')}",
                f"中段答案：{story.get('stay', {}).get('answer_reveal', '')}",
                f"收尾与分享：{story.get('send', {}).get('retell', '')}",
            ],
        }
    if stage == "visual_study":
        study = read_json(batch / "docs/视觉研究.json", {})
        row = next((x for x in study.get("rows", []) if x.get("video_id") == video), None)
        if not row:
            return None
        plan = production_plan_data(batch, video, script_rows, topic_rows)
        return {
            "summary": f"{row.get('type', '')}｜{row.get('choice', '')}",
            "items": [
                f"覆盖：{row.get('coverage', '')}",
                f"镜头方法：{row.get('shot', '')}",
                f"已验证：{row.get('test', '')}",
                f"观察状态：{row.get('observed', '')}",
                f"证据：{row.get('proof', '')}",
            ] + [
                f"参考价值：{ref.get('source', ref.get('url', ref.get('id', '')))}｜{ref.get('value', ref.get('lesson', ''))}｜用途：{ref.get('use', ref.get('usage', ''))}｜状态：{ref.get('status', ref.get('observed_status', ''))}"
                for ref in plan.get("reference_breakdown", []) if isinstance(ref, dict)
            ],
        }
    if stage == "script":
        row = script_rows.get(video, {})
        if not row:
            return None
        groups = row.get("groups", [])
        items = [f"{i + 1}. {text}" for i, text in enumerate(groups)]
        items += [f"视觉方向：{row.get('direction', '')}", f"收尾约束：{row.get('endguard', '')}"]
        return {"summary": "；".join(row.get("headline", [])), "items": items}
    if stage == "preflight":
        data = read_json(batch / "docs/film/preflight.json", {})
        checks = data.get("checks", [])
        k = 1 if video == "video-01" else 2 if video == "video-02" else None
        row = next((x for x in checks if x.get("k") == k or video in x.get("signals", [])), None)
        if not row:
            return None
        return {
            "summary": row.get("frame", ""),
            "items": [
                f"需求：{row.get('need', '')}",
                f"前两秒：{row.get('at2', '')}",
                f"线索：{row.get('clue', '')}",
                f"兑现：{row.get('payoff', '')}",
                f"解释：{row.get('explain', '')}",
                f"收尾：{row.get('finish', '')}",
                f"质感方案：{row.get('quality', '')}",
                f"风险边界：{row.get('risks', '')}",
            ],
        }
    return None


def snapshot(batch_name: str) -> dict:
    batch = safe_batch(batch_name)
    pipeline = read_json(batch / "docs/film/pipeline.json", {})
    ids = pipeline.get("video_ids") or [x.get("id") for x in read_json(batch / "docs/热点选题池.json", {}).get("candidates", [])]
    script_rows = {x.get("id"): x for x in read_json(batch / "docs/film/scripts.json", []) if isinstance(x, dict)}
    topic_rows = {x.get("id"): x for x in read_json(batch / "docs/热点选题池.json", {}).get("candidates", []) if isinstance(x, dict)}
    if not ids:
        legacy_root = batch / "artifacts/delivery"
        legacy_mp4 = sorted(legacy_root.rglob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True) if legacy_root.is_dir() else []
        for item in legacy_mp4[:12]:
            rel = item.relative_to(legacy_root)
            synthetic = str(rel.with_suffix(""))
            ids.append(synthetic)
            script_rows[synthetic] = {"title": item.stem}
    videos = []
    for vid in ids:
        stages = []
        current = "done"
        upstream_open: str | None = None
        for stage in STAGES:
            rec = latest_receipt(batch, vid, stage)
            raw_status = effective_stage_status(batch, vid, stage, rec)
            status = raw_status
            blocked_by = upstream_open
            if upstream_open:
                status = "blocked"
            stages.append({"stage": stage, "status": status, "receipt": rec,
                           "raw_status": raw_status,
                           "blocked_by": blocked_by,
                           "content": stage_content(batch, vid, stage, script_rows, topic_rows)
                           if stage in CONTENT_STAGES else None})
            if current == "done" and status not in ("pass", "通过", "accept"):
                current = stage
            if upstream_open is None and status not in ("pass", "通过", "accept"):
                upstream_open = stage
        title = script_rows.get(vid, {}).get("title") or topic_rows.get(vid, {}).get("term") or vid
        videos.append({"id": vid, "title": title, "current": current, "stages": stages,
                       "deliverables": deliverable_paths(batch, vid),
                       "production_plan": production_plan_data(batch, vid, script_rows, topic_rows)})
    log_path = batch / "logs" / "execution.jsonl"
    events = []
    if log_path.is_file():
        for line in log_path.read_text(encoding="utf-8").splitlines()[-500:]:
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(item, dict):
                events.append(item)
    return {
        "batch_id": batch_name,
        "updated_at": max((p.stat().st_mtime for p in [log_path] if p.exists()), default=0),
        "stages": STAGES,
        "videos": videos,
        "events": events,
    }


def batch_list_snapshot() -> list[dict]:
    rows = []
    root = SPACE / "batches"
    for path in sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True):
        # Ignore temporary test/scaffold directories that have no batch
        # handoff or pipeline contract.
        if not (path / "handoff.md").is_file() and not (path / "docs/film/pipeline.json").is_file():
            continue
        pipeline = read_json(path / "docs/film/pipeline.json", {})
        scripts = read_json(path / "docs/film/scripts.json", [])
        topics = read_json(path / "docs/热点选题池.json", {})
        ids = pipeline.get("video_ids") or [x.get("id") for x in scripts if isinstance(x, dict)]
        titles = {x.get("id"): x.get("title") for x in scripts if isinstance(x, dict)}
        if not ids:
            ids = [x.get("id") for x in topics.get("candidates", []) if isinstance(x, dict)]
            titles.update({x.get("id"): x.get("term") for x in topics.get("candidates", []) if isinstance(x, dict)})
        ids = [vid for vid in ids if vid]
        if not ids:
            # Legacy batches may predate the fixed pipeline contract. Keep
            # completed deliverables discoverable by indexing their MP4 files.
            legacy_mp4 = sorted((path / "artifacts/delivery").rglob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
            for item in legacy_mp4[:12]:
                rel = item.relative_to(path / "artifacts/delivery")
                synthetic = str(rel.with_suffix(""))
                ids.append(synthetic)
                titles[synthetic] = item.stem
            if legacy_mp4:
                pipeline["mode"] = pipeline.get("mode") or "legacy-delivery"
        if not ids:
            continue
        log_path = path / "logs/execution.jsonl"
        rows.append({
            "batch_id": path.name,
            "mode": pipeline.get("mode") or topics.get("mode", ""),
            "count": len(ids),
            "videos": [{"id": vid, "title": titles.get(vid) or vid} for vid in ids],
            "updated_at": log_path.stat().st_mtime if log_path.exists() else path.stat().st_mtime,
        })
    return rows


HTML = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BeeFlow 执行看板</title>
<style>
:root{color-scheme:dark;--bg:#0b1020;--panel:#121a2d;--line:#273451;--muted:#91a0bb;--text:#edf2ff;--ok:#42d392;--bad:#ff6b7a;--wait:#f2c66d;--blue:#6ea8fe}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px -apple-system,BlinkMacSystemFont,"SF Pro Text","PingFang SC",sans-serif}header{padding:20px 28px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:center;gap:16px}h1{font-size:20px;margin:0}#meta{color:var(--muted)}.home{display:inline-block;margin-bottom:8px;color:var(--blue);text-decoration:none;font-size:13px}.home:hover{text-decoration:underline}main{padding:20px 28px;display:grid;gap:18px}.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px;overflow:auto}.summary{display:flex;gap:12px;flex-wrap:wrap}.pill{padding:8px 12px;border:1px solid var(--line);border-radius:999px;color:var(--muted)}.pill b{color:var(--text);margin-right:4px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:16px}.video h2{font-size:16px;margin:0 0 10px}.current{color:var(--blue)}table{border-collapse:collapse;width:100%;min-width:850px}th,td{border-bottom:1px solid var(--line);padding:8px;text-align:left;white-space:nowrap}th{color:var(--muted);font-weight:500}.ok{color:var(--ok)}.bad{color:var(--bad)}.wait{color:var(--wait)}.log{height:360px;overflow:auto;background:#080c17;border-radius:8px;padding:10px;font:12px ui-monospace,SFMono-Regular,Menlo,monospace}.line{padding:3px 0;border-bottom:1px solid #161f34}.line.ok{color:#9ee6bf}.line.bad{color:#ff9aa4}.line.wait{color:#f4d58f}.small{color:var(--muted);font-size:12px}.content{margin-top:12px;border-top:1px solid var(--line);padding-top:10px}.content summary{cursor:pointer;color:var(--blue);font-weight:600}.content .lead{margin:8px 0;color:#fff;line-height:1.55}.content ul{margin:6px 0 0 18px;padding:0;color:#c4cde0;line-height:1.55}.content li{margin:3px 0;white-space:normal}.technical-note{margin-top:10px;color:var(--muted);font-size:12px}.deliverables{margin-top:10px;padding:8px 10px;background:#0b1222;border-radius:8px}.deliverables a{color:var(--blue);text-decoration:none;display:block;margin:4px 0;white-space:normal}.workflow{margin-top:12px;border-top:1px solid var(--line);padding-top:10px}.workflow>summary{cursor:pointer;color:var(--blue);font-weight:700;font-size:15px}.workflow-section{margin:9px 0;padding:9px 10px;background:#0b1222;border-radius:8px}.workflow-section summary{cursor:pointer;color:#b9cfff;font-weight:600}.workflow-decision{margin-top:9px;padding-top:9px;border-top:1px solid var(--line)}.runtime-warning{margin:8px 0;padding:10px 12px;border:1px solid #9d7028;background:#2a2110;border-radius:8px;color:#f2d38a;line-height:1.5}.runtime-ok{margin:8px 0;padding:10px 12px;border:1px solid #2a8b63;background:#0d2a20;border-radius:8px;color:#9ee6bf;line-height:1.5}.decision{margin-top:12px;border-top:1px solid var(--line);padding-top:10px}.decision summary{cursor:pointer;color:#f2c66d;font-weight:600}.decision-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;margin-top:9px}.decision-item{background:#101a31;border-radius:8px;padding:9px;line-height:1.5;white-space:normal}.decision-item b{display:block;color:var(--muted);font-size:12px;margin-bottom:3px}.decision-refs{margin:10px 0 0;padding-left:20px;color:#c4cde0;line-height:1.55}.decision-refs li{margin:5px 0;white-space:normal}.output-links{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.output-link{appearance:none;border:1px solid #354b76;background:#101a31;color:#b9cfff;border-radius:8px;padding:9px 12px;font:inherit;cursor:pointer;text-align:left}.output-link:hover{background:#172746;border-color:#6ea8fe}.workflow-title{color:var(--muted);font-size:12px;margin-bottom:8px}.modal-backdrop{position:fixed;inset:0;z-index:20;display:none;align-items:center;justify-content:center;padding:20px;background:rgba(3,7,18,.78)}.modal-backdrop.open{display:flex}.modal-card{width:min(900px,calc(100vw - 40px));max-height:min(82vh,760px);overflow:auto;background:#121a2d;border:1px solid #41577f;border-radius:14px;box-shadow:0 24px 80px rgba(0,0,0,.5);padding:20px}.modal-head{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-bottom:12px}.modal-head h3{margin:0;color:#edf2ff;font-size:18px}.modal-close{border:0;background:transparent;color:#91a0bb;font-size:24px;cursor:pointer}.modal-body{line-height:1.65;color:#c4cde0}.modal-body .lead{color:#fff;margin:0 0 10px}.modal-body ul,.modal-body ol{padding-left:22px}.modal-body li{margin:6px 0;white-space:normal}.modal-body .decision-grid{margin-top:0}
</style></head><body><header><div><a class="home" href="/">← 返回制作批次主页</a><h1>BeeFlow 执行看板</h1><div id="meta"></div></div><div class="small">每 120 秒自动刷新 · 只读</div></header><main><section class="panel summary" id="summary"></section><section class="panel"><h2>视频任务</h2><div class="grid" id="videos"></div></section><section class="panel"><h2>执行日志</h2><div class="log" id="logs"></div></section></main><div id="modal" class="modal-backdrop" role="dialog" aria-modal="true" onclick="if(event.target===this)closeModal()"><div class="modal-card"><div class="modal-head"><h3 id="modal-title"></h3><button class="modal-close" type="button" onclick="closeModal()" aria-label="关闭">×</button></div><div id="modal-body" class="modal-body"></div></div></div>
<script>
const batch=location.pathname.split('/').filter(Boolean).pop();
const labels={topic_evidence:'热点证据',creative:'创意',visual_study:'参考研究',script:'脚本',preflight:'整体检查',audio_generate:'旁白生成',audio_review:'音频复核',pilot:'试拍',assets:'素材',render:'渲染',technical_qa:'技术审片',creative_qa:'创意回归',package:'打包',archive:'归档'};
function cls(s){return ['pass','通过','accept'].includes(s)?'ok':s==='fail'||s==='blocked'?'bad':'wait'}
function text(s){return ['pass','通过','accept'].includes(s)?'通过':s==='fail'?'失败':s==='blocked'?'阻塞':s==='pending'?'待处理':s==='started'?'执行中':s||'待处理'}
function esc(s){return String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))}
function deliverableHtml(v){
  if(!v.deliverables||!v.deliverables.length) return '';
  const links=v.deliverables.map(p=>`<a href="/media?batch=${encodeURIComponent(batch)}&path=${encodeURIComponent(p)}" target="_blank">▶ ${esc(p.split('/').pop())}</a>`).join('');
  return `<div class="deliverables"><div class="small">可回看成片</div>${links}</div>`;
}
function valueText(v){if(v===undefined||v===null||v==='')return '未记录';if(Array.isArray(v))return v.join('、');if(typeof v==='object')return Object.entries(v).map(([k,x])=>`${k}：${valueText(x)}`).join('｜');return String(v)}
let modalSeq=0;
const modalStore={};
function modalButton(title,body,label){const id='modal-'+(++modalSeq);modalStore[id]={title,body};return `<button class="output-link" type="button" data-modal-id="${id}" onclick="openModal(this.dataset.modalId)">${esc(label||('查看'+title+'产出'))}</button>`}
function openModal(id){const item=modalStore[id];if(!item)return;document.getElementById('modal-title').textContent=item.title;document.getElementById('modal-body').innerHTML=item.body;document.getElementById('modal').classList.add('open');document.body.style.overflow='hidden'}
function closeModal(){document.getElementById('modal').classList.remove('open');document.body.style.overflow=''}
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeModal()});
function stageBody(x){return `<div class="lead">${esc(x.content.summary||'')}</div><ul>${(x.content.items||[]).map(i=>`<li>${esc(i)}</li>`).join('')}</ul>`}
function stageButton(x){return modalButton(labels[x.stage]||x.stage,stageBody(x),labels[x.stage]||x.stage)}
function decisionInner(v){const p=v.production_plan||{};const items=[['最终表现形式',p.format],['PPT / 课件',p.ppt],['数字人出镜',p.digital_human],['GPU 生图 / 生视频',p.gpu_generation],['模板与经验库',p.template],['配音与音频',p.voice],['图片 / 视频素材',p.assets],['音乐 / 音效',p.music_sound],['脚本与分镜',p.storyboard]];const cells=items.map(([k,x])=>`<div class="decision-item"><b>${esc(k)}</b>${esc(valueText(x))}</div>`).join('');const refValue=p.reference_breakdown;const refsList=Array.isArray(refValue)?refValue:(refValue&&typeof refValue==='object'?[refValue]:[]);const traceList=Array.isArray(p.analysis_trace)?p.analysis_trace:[];const refs=refsList.map(ref=>`<li><b>${esc(valueText(ref.source||ref.url||ref.id))}</b>价值：${esc(valueText(ref.value||ref.lesson))}。用途：${esc(valueText(ref.use||ref.usage))}。状态：${esc(valueText(ref.status||ref.observed_status))}</li>`).join('');const trace=traceList.map(row=>`<li><b>${esc(valueText(row.node))}</b>输入：${esc(valueText(row.input))}。发现：${esc(valueText(row.finding))}。结论：${esc(valueText(row.decision))}</li>`).join('');const decisionBody=`<div class="decision-grid">${cells}</div>${trace?`<div class="small">模型分析过程</div><ol class="decision-refs">${trace}</ol>`:''}${refs?`<div class="small">参考片与素材价值</div><ol class="decision-refs">${refs}</ol>`:''}<div class="lead">最终结论：${esc(valueText(p.conclusion))}</div>`;const preflight=v.stages.find(x=>x.stage==='preflight'&&x.content);const preflightBody=preflight?stageBody(preflight):'<div class="lead">整体检查尚未生成。</div>';return `<div class="workflow-decision"><div class="output-links">${modalButton('整体检查',preflightBody,'查看整体检查产出')} ${modalButton('制作决策与参考片价值拆解',decisionBody,'制作决策与参考片价值拆解')}</div></div>`}
function workflowHtml(v){const p=v.production_plan||{};const bound=p.method_runtime_bound===true;const runtime=bound?`<div class="runtime-ok">方法执行绑定：已绑定到 ${esc(valueText(p.renderer||'渲染入口'))}</div>`:`<div class="runtime-warning">方法执行绑定：未完成。当前只记录了 Codex/Agent 的方法判断，渲染入口 ${esc(valueText(p.renderer||'未记录'))} 尚未读取逐镜 Agent 决定。该视频不得视为旧青禾方法验收通过。</div>`;return `<div class="workflow"><div class="workflow-title">制作过程与最终决策</div>${runtime}${decisionInner(v)}</div>`}
async function refresh(){try{modalSeq=0;for(const key of Object.keys(modalStore))delete modalStore[key];const response=await fetch('/api/state?batch='+encodeURIComponent(batch),{cache:'no-store'});if(!response.ok)throw new Error(`接口 HTTP ${response.status}`);const d=await response.json();if(!d||!Array.isArray(d.videos))throw new Error('接口返回缺少 videos');document.getElementById('meta').textContent=`批次 ${d.batch_id} · ${new Date().toLocaleString()}`;let counts={pass:0,fail:0,pending:0};d.videos.forEach(v=>v.stages.forEach(x=>{if(x.status==='pass')counts.pass++;else if(x.status==='fail')counts.fail++;else counts.pending++}));document.getElementById('summary').innerHTML=`<span class="pill"><b>${d.videos.length}</b> 条视频</span><span class="pill ok"><b>${counts.pass}</b> 个阶段通过</span><span class="pill bad"><b>${counts.fail}</b> 个阶段失败</span><span class="pill wait"><b>${counts.pending}</b> 个阶段待处理</span><span class="pill"><b>${d.events.length}</b> 条日志</span>`;document.getElementById('videos').innerHTML=d.videos.length?d.videos.map(v=>{return `<div class="panel video"><h2>${esc(v.id)} · ${esc(v.title)} <span class="current">当前 ${esc(labels[v.current]||v.current)}</span></h2>${workflowHtml(v)}<table><tr>${v.stages.map(x=>`<th>${x.content?stageButton(x):esc(labels[x.stage]||x.stage)}</th>`).join('')}</tr><tr>${v.stages.map(x=>`<td class="${cls(x.status)}" title="${x.blocked_by?('前置阶段未通过：'+esc(labels[x.blocked_by]||x.blocked_by)):''}">${text(x.status)}</td>`).join('')}</tr></table>${deliverableHtml(v)}<div class="technical-note">技术节点只展示状态、进度和失败原因，详细回执仍保存在批次 artifacts/pipeline。</div></div>`}).join(''):'<div class="runtime-warning">接口已连接，但当前批次没有可展示的视频任务。请核对批次名称和 pipeline.json。</div>';const rows=d.events.slice(-300).reverse().map(e=>`<div class="line ${cls(e.status)}">${esc(e.at)} [${esc(e.stage||'')}] ${esc(e.action||'')} → ${esc(text(e.status))} ${esc(e.message||'')}</div>`).join('');const log=document.getElementById('logs');const stick=log.scrollTop<20;log.innerHTML=rows||'<div class="small">暂无执行日志</div>';if(stick)log.scrollTop=0}catch(e){const message=e&&e.message?e.message:String(e);document.getElementById('meta').textContent='看板接口读取失败 · '+message;document.getElementById('summary').innerHTML=`<div class="runtime-warning">看板后端未返回当前批次数据。${esc(message)}<br>请确认宿主机上的 <code>./beeflow dashboard --port 8787</code> 仍在运行，然后刷新页面。</div>`;document.getElementById('videos').innerHTML='';document.getElementById('logs').innerHTML='<div class="small">暂时无法读取执行日志</div>'}}
refresh();setInterval(refresh,120000);
</script></body></html>'''


INDEX_HTML = r'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BeeFlow 批次列表</title>
<style>
:root{color-scheme:dark;--bg:#0b1020;--panel:#121a2d;--line:#273451;--muted:#91a0bb;--text:#edf2ff;--blue:#6ea8fe}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px -apple-system,BlinkMacSystemFont,"SF Pro Text","PingFang SC",sans-serif}header{padding:24px 28px;border-bottom:1px solid var(--line)}h1{margin:0 0 6px;font-size:22px}.small{color:var(--muted)}main{padding:24px 28px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:16px}.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:18px}.card h2{font-size:17px;margin:0 0 8px}.card a{color:var(--blue);text-decoration:none}.card ul{margin:10px 0 0;padding-left:20px;color:#c4cde0;line-height:1.6}.meta{color:var(--muted);font-size:12px}
</style></head><body><header><h1>BeeFlow 制作批次</h1><div class="small">点击批次进入任务看板。任务页会实时刷新阶段状态和日志。</div></header><main><div class="grid" id="batches">读取中…</div></main>
<script>function esc(s){return String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))}async function load(){const d=await fetch('/api/batches').then(r=>r.json());document.getElementById('batches').innerHTML=d.map(b=>`<article class="card"><h2><a href="/${encodeURIComponent(b.batch_id)}">${esc(b.batch_id)}</a></h2><div class="meta">${esc(b.mode||'')} · ${b.count} 条视频 · ${new Date(b.updated_at*1000).toLocaleString()}</div><ul>${b.videos.map(v=>`<li>${esc(v.id)} · ${esc(v.title)}</li>`).join('')}</ul></article>`).join('')||'<p>暂无批次</p>'}load();setInterval(load,120000)</script></body></html>'''


class Handler(BaseHTTPRequestHandler):
    batch_name = ""

    def log_message(self, fmt, *args):
        print("[BeeFlow dashboard] " + (fmt % args), file=sys.stderr)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path == "/api/state":
                batch_name = self.batch_name or parse_qs(parsed.query).get("batch", [""])[0]
                body = json.dumps(snapshot(batch_name), ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
            elif path == "/api/batches":
                body = json.dumps(batch_list_snapshot(), ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
            elif path == "/media":
                query = parse_qs(parsed.query)
                batch_name = self.batch_name or query.get("batch", [""])[0]
                batch = safe_batch(batch_name)
                rel = unquote(query.get("path", [""])[0])
                raw = batch / rel
                media = raw.resolve()
                if not rel or raw.is_symlink() or (batch not in media.parents and media != batch) or media.suffix.lower() != ".mp4" or not media.is_file():
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(media.stat().st_size))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                with media.open("rb") as stream:
                    shutil.copyfileobj(stream, self.wfile, length=1024 * 1024)
                return
            elif not self.batch_name and (path == "/" or path == "/index.html"):
                body = INDEX_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
            elif not self.batch_name and path.count("/") == 1 and path.strip("/"):
                safe_batch(path.strip("/"))
                body = HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
            elif path == "/" or path == "/index.html" or path == "/" + self.batch_name:
                body = HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
            else:
                self.send_error(404)
                return
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except ValueError as exc:
            self.send_error(400, str(exc))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="./beeflow dashboard")
    parser.add_argument("batch", nargs="?", default="")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args(argv)
    if args.batch:
        safe_batch(args.batch)
    Handler.batch_name = args.batch
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(json.dumps({"dashboard":"BeeFlow","batch":args.batch,"url":f"http://{args.host}:{args.port}/{args.batch}","api":f"http://{args.host}:{args.port}/api/state"},ensure_ascii=False), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBeeFlow dashboard stopped")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

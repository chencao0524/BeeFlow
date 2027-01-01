# BeeFlow 工作区

当前工作区恢复到 12 月 29 日主线。新会话先读本页、`AGENTS.md` 和目标批次 `handoff.md`。

## 六个主线批次

| 批次 | 主题 | 交接 |
| --- | --- | --- |
| `20261229-douyin-time-01` | 同桌见面、月球摆钟 | [handoff](batches/20261229-douyin-time-01/handoff.md) |
| `20261229-douyin-wishes-01` | 妆容、萌宠、好运 | [handoff](batches/20261229-douyin-wishes-01/handoff.md) |
| `20261229-douyin-memory-02` | 热梗日历、年度画卷 | [handoff](batches/20261229-douyin-memory-02/handoff.md) |
| `20261229-douyin-color-01` | AI 海报配色重设计 | [handoff](batches/20261229-douyin-color-01/handoff.md) |
| `20261229-douyin-newyear-06` | 《一年前的电话》 | [handoff](batches/20261229-douyin-newyear-06/handoff.md) |
| `20261229-douyin-nanyue-01` | 《一粒米上的广州》 | [handoff](batches/20261229-douyin-nanyue-01/handoff.md) |

六个批次的原始素材、运行目录、成片、封面、逐镜稿、审片证据和发布记录均保留。继续工作时先读对应 handoff，不按日期猜测状态。

## 默认基线

- 原始 29 入口基线 `batches/20261227-qinghe-shorts-09/`
- 旧法入口 `../scripts/qinghe_legacy/native_render.py`
- 旧法直接渲染 `../scripts/render_qinghe_legacy_direct.py`
- 经验库 `docs/film-library/`
- 逐项检查 `../templates/短视频检查.md`
- 文案与分镜 `docs/短视频文案与分镜.md`
- 制作前整体检查 `docs/制作前整体检查.md`

## 保留能力

- `../beeflow film` 用于离线预检、逐帧审片、经验复用和交接
- `../beeflow qinghe` 用于旧版青禾入口
- `../beeflow douyin` 用于抖音本地只读查询
- `../scripts/external_ltx_mlx_worker.py`、`external_tts_mlx_worker.py`、`external_pm_tts_worker.py` 和 `icloud_archive_worker.py` 保留
- `docs/external-ltx-mlx-GPU逻辑适配-20261230.md` 与 `docs/icloud-archive-worker.md` 记录 worker 边界

## 恢复与删除记录

`docs/versioning/20270101-pre-restore-legacy.md` 记录了保护范围、删除范围和回退点。删除前完整代码保存在 Git 提交 `6255115` 和标签 `pre-restore-20270101`。

其他批次和历史文档仍在本机，当前不放入默认上下文。发布、上传、排期、删除和外部通知都需要本次任务的明确授权。

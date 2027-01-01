# BeeFlow 共享协作规则

本项目当前恢复到 12 月 29 日主线。新会话只需读取本文件、`workspace/README.md` 和对应批次的 `handoff.md`。

## 文件与版本

1. 文档和制品放在 `workspace/`。批次统一使用 `workspace/batches/<批次ID>/`，其中包含 `docs/`、`artifacts/` 和 `handoff.md`。
2. 保留原始素材、旧版本、用户修改和失败样本。重跑使用新的运行目录，不覆盖六个主线批次。
3. 不把凭据、Cookie、访问令牌或带签名临时链接写入共享记录。
4. 每轮有进展、暂停或交付时更新批次 `handoff.md` 和 `workspace/README.md`。

## 当前主线

- 青禾短视频默认使用原始 29 入口，基线是 `workspace/batches/20261227-qinghe-shorts-09/`。
- 新片先复制基线工程到新的批次运行目录，再执行旧版 `studio.py`、`live.py`、`perform.py`、`master.py` 及对应计划、配音、封面和品牌层。
- `scripts/render_qinghe_legacy_direct.py`、`scripts/qinghe_legacy/` 和 `qinghe-legacy-direct-v1.2` 保留为旧法复用入口。
- 外部 GPU、TTS 和 iCloud worker 保留。worker 只负责模型推理或归档，不负责创意和审片。
- 后续自动流水线、请求路由、热点批量框架和执行看板不属于当前主线。

## 创作与审片

- 先保留用户原稿、选定标题、开场原话、核心画面和结尾，再补齐详细逐镜脚本。
- 短片策划默认复核 Five-S Story。剧情对白、电话或多人对谈追加 dialogue-screen-review。
- 试拍前完成受众、问题、首帧、前 2 秒、前 5 秒、中段推进、结尾回收和分享理由检查。
- 成片执行 `./beeflow film inspect`，逐帧看画面，独听声音，静音看动作，再按原速合看。技术检查不能替代人工声画复核。
- 技术返修后重新检查首帧、前 2 秒、前 5 秒、关键转折、互动引导和最后一句。
- 外部图片、视频、音乐、音效、音色和字体下载即登记来源、许可、SHA-256、用途和署名要求。许可不清不进入发行。
- 每条交付独立封面、发布文案、来源清单和必要的三比例封面。未获明确授权不上传、发布、置顶或发送消息。

## 发布与交接

- 抖音和视频号的提交、定时、公开、审核和 AI 内容声明分别回读。提交动作不能当作发布成功。
- 暂停批次保持暂停。删除作品时只删除用户明确指定的派生制品，原始素材默认保留。
- 跨项目复用先查 `workspace/docs/film-library/`，复用编号、限制和实测证据写回批次。

## 当前恢复记录

见 `workspace/docs/versioning/20270101-pre-restore-legacy.md`。六个 12 月 29 日批次是当前主线，其他批次保留在本机但不进入默认制作上下文。

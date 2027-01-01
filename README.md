# BeeFlow

当前项目恢复到 2026 年 12 月 29 日旧主线。进入项目先读 [AGENTS.md](AGENTS.md)、[工作区索引](workspace/README.md)，再读目标批次的 `handoff.md`。

## 当前入口

- `./beeflow film ...` 用于离线分镜、素材复用、预检、逐帧审片和交接
- `./beeflow qinghe ...` 使用旧版青禾入口
- `./beeflow douyin ...` 只读抖音本地快照和按需查询
- `scripts/external_*`、`scripts/start_host_workers.sh` 和 `scripts/icloud_archive_worker.py` 保留为独立 worker

新运行必须复制旧批次到新的 `workspace/batches/<批次ID>/artifacts/runs/<run-id>/`，不能覆盖主线批次。当前项目范围和删除记录见 [项目范围记录](workspace/docs/versioning/20270101-project-scope.md)。

## 素材库

- [素材橱窗](workspace/docs/film-library/showcase.html)
- [素材库说明](workspace/docs/film-library/README.md)
- [方法包说明](workspace/docs/methods/README.md)

制作前保留原稿、逐镜脚本、素材来源、许可和失败样本。短片策划复核 Five-S Story，涉及对白时追加 dialogue-screen-review。成片逐帧看画面、独听声音，再按原速合看。未获明确授权不上传、发布或发送外部消息。

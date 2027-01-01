# v1.2 基线复刻

唯一基线是 `workspace/batches/20261227-qinghe-shorts-09`。先运行 `baseline_replica.py` 建立复制/引用清单，再运行 `baseline_replay.py` 复核代表片。

- 源代码、配置、逐镜计划、出镜计划、封面源文件、QA 与发布证据复制到新运行目录。
- 生成视频、音频、缓存和交付压缩包保留在旧批次，只记录绝对路径、大小和 SHA-256。
- 旧批次、`qinghe-legacy-direct-01/02/03/04` 和 v1.1 包不覆盖。
- 代表片为 category-02 的 k=1 `box`，旧母版通过 ffprobe 验证为 1080×1920、H.264、AAC 48kHz 双声道，封面源为 1254×1254。

这份复刻报告证明旧版证据可追溯，不把新直出渲染器生成的文件当作旧版成片等价物。

- BeeFlow 内品牌层与青禾声音资产按 SHA-256 记录在新批次 `external-inputs.json`，不重复复制。
- 旧批次中发现的 78 条其他批次引用记录在 `cross-batch-references.json`，全部是历史证据或发布回读，禁止新运行隐式解析。

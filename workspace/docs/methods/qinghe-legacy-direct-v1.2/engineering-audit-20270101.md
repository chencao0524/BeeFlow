# 青禾旧法 v1.2.0 工程审计

## 审计结论

本版本以 `workspace/batches/20261227-qinghe-shorts-09` 为唯一旧版青禾实证源。旧批次只读，完整文件清单和哈希存放在 `workspace/batches/20270101-qinghe-legacy-replica-01/`。v1.1 是此前按运行时样本做的初始工程抽取，已标记为 superseded，保留用于审计对照，不再作为新任务入口。

| 检查项 | 结果 | 证据 |
| --- | --- | --- |
| 唯一基线锁定 | 通过 | `20261227-qinghe-shorts-09`，只读声明和 `file-inventory.json` |
| 文件盘点与哈希 | 通过 | 6,916 个文件全部 SHA-256，692 个复制、6,224 个引用 |
| 核心旧脚本 | 通过 | category-02/category-03 的 `studio.py`、`live.py`、`master.py` 等已复制入项目引擎并逐模块比对 |
| 逐镜和出镜证据 | 通过 | `docs/category02/scripts.json`、`host-board.json`、运行目录 `plan.json`、`positions.json`、`performances.json` |
| 封面、音频、渲染、质检与发布证据 | 通过 | `cover1.png`、`s1.wav`、`timeline1.json`、`output/master1/box.mp4`、`docs/release09/manifest.csv` |
| 代表片回放 | 通过 | `baseline-replay-category-02-k1.json`，旧母版 ffprobe 通过，封面尺寸 1254×1254 |
| 不依赖 BeeMedia | 通过 | 项目引擎静态扫描和独立运行合同测试 |
| 原生依赖导入 | 待宿主机验证 | 沙箱缺少 `cv2`，只报告阻断，不伪造渲染通过 |

## 复制与引用策略

源代码、配置、素材原件和文本证据复制。生成视频、音频、缓存和交付包不重复占用空间，只记录绝对路径、字节数和 SHA-256。需要实际迁移时可显式使用 `baseline_replica.py --copy-media`，默认不复制。

## 运行边界

Agent 负责当前片的选题判断、逐句画面、逐镜计划、出镜理由、布局、封面与实际声画审片。BeeFlow 负责方法锁定、运行目录、确定性绘制、品牌层、封装、哈希和门禁。外部 worker 只负责模型推理产物。`<topic>look.py` 和旧版试拍脚本属于运行实例，不被误当成项目通用模块。

## 未声称的内容

本审计没有把新直出渲染器产物当成旧版成片等价复现，也没有在沙箱执行新的原生渲染或发布。宿主机复渲染必须使用新的版本化运行目录并留下回执。

# 青禾旧法 v1.1.0 工程审计

## 审计结论

本次采用同一方法族版本升级，不创建第二套青禾方法。v1.0.0 保留给已有批次，v1.1.0 将旧版真实逐帧核心引擎归入 BeeFlow 项目级目录，并把运行数据和主题脚本留在独立批次运行目录。

| 检查项 | 结果 | 证据 |
| --- | --- | --- |
| 旧版本可追溯 | 通过 | `workspace/docs/methods/qinghe-legacy-direct-v1/`，旧批次锁定仍指向 1.0.0 |
| 项目级核心引擎 | 通过 | `scripts/qinghe_legacy/engine/` |
| 新版本入口 | 通过 | `scripts/qinghe_legacy/native_render.py` |
| 不依赖 BeeMedia | 通过 | 引擎静态扫描无 `BeeMedia`，无历史批次相对路径兜底 |
| 不读取固定历史音频库 | 通过 | `mix_new.py` 只接受 `QINGHE_AUDIO_LIBRARY`，未设置时直接失败 |
| 运行目录隔离 | 通过 | `QINGHE_RUNTIME`、`QINGHE_SOURCE`、`QINGHE_STORY_FILE` 合同测试 |
| 旧版主题脚本边界 | 通过 | `*look.py` 只从当前 runtime/source 加载 |
| 方法和 profile 登记 | 通过 | `./beeflow method check` 两项均通过 |
| 单元测试 | 通过 | 全量 200 项通过，专项 Qinghe 7 项通过 |
| 原生依赖导入 | 待宿主机验证 | 当前沙箱缺少 `cv2`，入口明确返回阻断，不伪造可渲染状态 |

## 保留的运行时边界

- Agent 负责脚本、逐镜画面、配色、出镜理由、出镜计划、封面方案和实际声画审片。
- BeeFlow 负责方法锁定、运行合同、确定性逐帧绘制、品牌层、封装、哈希和门禁。
- 外部 worker 只负责模型推理类产物，不能替代逐镜脚本和成片验收。
- `coatlook.py`、`parrotlook.py`、`edgelook.py`、`glowlook.py` 等仍是运行时实例，不复制进项目级方法包。

## 审计范围外

本轮没有生成新批次、没有覆盖旧制品、没有执行发布。下一次新批次必须先锁定 `qinghe-legacy-direct-v1.1`，再在宿主机用 `QINGHE_PROBE_IMPORT=1` 完成原生依赖探测，之后才可以试拍和正式渲染。

## 真实制作流模拟结果

本轮对历史运行目录做了只读模拟，没有回写旧批次。完整 JSON 结果已存档在
`workspace/docs/methods/qinghe-legacy-direct-v1.1/simulation-20270101.json`：

```bash
python3 scripts/qinghe_legacy/simulate_flow.py \
  --runtime workspace/batches/20261231-douyin-yongle-bell-01/artifacts/runs/qinghe-legacy-bell-01 \
  --story-file workspace/batches/20261231-douyin-yongle-bell-01/docs/category02/scripts.json \
  --k 1 --output /tmp/qinghe-flow-simulation-v2.json
```

结果为 `RC=2`。逐句时间线、项目级逐帧引擎和历史母版文件已有证据。以下项目被严格合同阻断：

| 阶段 | 发现 | v1.1 处理 |
| --- | --- | --- |
| Agent 决策 | 缺少 `agent_decision.json`、`shot_plan.json` | 严格入口要求 approved、runtime_bound=true 和逐镜字段 |
| TTS | 缺少 `voice_receipt.json` | 新增 `scripts/qinghe_legacy/voice_receipt.py`，把外部 worker 结果绑定回当前运行目录 |
| 出镜 | 缺少 `host_scene_plan.json` | 出镜或不出镜都要有明确计划，不允许固定窗体偷偷覆盖画面 |
| 混音 | 缺少 `mix_plan.json` | 新引擎要求当前 Agent 给出 cue、拟音事件和选择理由，不再只按 k 号套旧表 |
| 封面 | 缺少 `cover_plan.json` | 旧版 `jacket*.py` 属于逐主题运行时脚本，项目层用回执固定三比例、hero_rect 和源哈希 |
| pilot 与首帧 | 缺少 `pilot.json`、`first_frame_vs_cover.json` | 新增首帧关系回执工具，禁止把独立封面冒充正片首帧 |
| 交付 | 缺少发布材料和完整 release manifest | 必须把正片、封面、字幕、发布稿、来源署名和哈希一起交付 |

这说明旧版的核心方法已经复制进 v1.1 的程序入口和合同，但历史运行目录本身
不能自动变成 v1.1 新运行。旧版每条片独有的 `coatlook.py`、`jacket.py`、
`release_bell.py` 等没有回写进旧文件，也没有被误当成通用模板。新片必须由
Agent 生成当前主题的运行时文件，再由 v1.1 程序逐项验收。

`native_render.py --mode check` 仍然是无原生依赖的只读基础检查。`review` 和
`render` 会自动启用严格合同，缺关键决定或回执时直接阻断。当前沙箱缺少 `cv2`，
实际原生绘制仍需宿主机探测通过后执行。

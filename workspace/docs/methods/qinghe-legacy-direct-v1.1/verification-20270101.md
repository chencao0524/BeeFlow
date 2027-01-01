# 青禾旧法 v1.1.0 验证记录

## 已完成

- 保留 `qinghe-legacy-direct-v1` 1.0.0 作为历史版本，目录和旧批次锁定不改写。
- 新增 `qinghe-legacy-direct-v1.1` 1.1.0 及同版本 profile。
- 将旧版真实逐帧核心模块复制到 `scripts/qinghe_legacy/engine/`，入口改为 `scripts/qinghe_legacy/native_render.py`。
- 运行路径统一由 `QINGHE_RUNTIME`、`QINGHE_SOURCE`、`QINGHE_STORY_FILE`、`QINGHE_PORTRAIT_DIR` 和可选 `QINGHE_AUDIO_LIBRARY` 绑定。
- 移除历史批次音频库和 BeeMedia 相对路径兜底。主题 `*look.py` 保留为运行时模块，不写入方法包。
- `./beeflow method check method qinghe-legacy-direct-v1.1` 通过。
- `./beeflow method check profile qinghe-legacy-direct-v1.1` 通过。
- 项目级引擎全部通过 `py_compile`。
- 运行合同测试通过，确认新入口不自动导入历史批次。

## 当前限制

当前 Codex 沙箱的 Python 缺少 `cv2`，因此这里只完成了静态编译、目录合同和无导入的运行检查。宿主机或旧版原生绘制环境需要再执行：

```bash
QINGHE_PROBE_IMPORT=1 python3 scripts/qinghe_legacy/native_render.py \
  --runtime <runtime> \
  --story-file <story.json> \
  --k <k> --topic-module <topic>look --mode check
```

导入探测通过后才进入 `review` 和 `render`。这不是方法包依赖外部工程，属于旧版原生绘制所需的本机 Python 依赖。渲染前仍必须在批次内生成 `agent_decision.json`、逐镜脚本、出镜计划、封面计划和完整回执。

## 尚未执行

- 未生成新批次视频。
- 未改写或覆盖旧批次成片、素材和回执。
- 未发布任何内容。

## 回归结果

- `python3 -m unittest discover -s tests -p 'test_*.py'`：200 项通过。
- 为恢复既有路由测试，补回 `scripts/request_router.py` 的 `execution_policy.deterministic_cli_first=true`。这与当前 CLI 固定流程原则一致，未改变制作内容判断。
- 沙箱静态合同检查：通过。
- 沙箱导入探测：明确返回缺少 `cv2`，没有误报为可渲染。

## 程序化真实流模拟

- 新增 `scripts/qinghe_legacy/contract_check.py`，校验 Agent 决策、逐镜脚本、TTS 回执、24fps 时间线、出镜计划和混音方案。
- `native_render.py --mode check` 通过历史目录的基础合同。
- 同一目录执行 `native_render.py --mode review` 被严格合同正确阻断，原因是缺少 `agent_decision.json`、`shot_plan.json`、`voice_receipt.json`、`host_scene_plan.json` 和 `mix_plan.json`。
- 新增 `scripts/qinghe_legacy/simulate_flow.py`，对旧版每一阶段输出 pass/blocked、旧证据、当前入口和缺失项。
- 新增 `scripts/qinghe_legacy/voice_receipt.py`、`mix_plan.py` 和 `first_frame_cover.py`，分别固定外部 TTS、混音设计、首帧与独立封面之间的回执边界。
- 工程副本 `scripts/qinghe_legacy/engine/mix_new.py` 已改为读取当前运行目录的 `mix_plan.json`，不再静默按故事编号套旧拟音表。
- 旧批次 `source/` 文件未修改，以上改动只发生在 BeeFlow 项目级新入口和 v1.1 方法包。

## 新增回归

- `python3 -m unittest tests.test_qinghe_legacy_engine tests.test_method_registry`：7 项通过。
- `python3 -m unittest tests.test_qinghe_legacy_engine`：7 项通过，含严格运行合同完整 fixture 和历史目录阻断模拟。
- 历史永乐运行目录的真实流模拟：按预期阻断，未伪造为通过。
- 模拟回执归档：`simulation-20270101.json`。

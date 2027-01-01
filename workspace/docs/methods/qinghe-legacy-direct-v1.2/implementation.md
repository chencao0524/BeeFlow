
> v1.2 基线声明：本方法以 `workspace/batches/20261227-qinghe-shorts-09` 为唯一旧版实证来源。该批次只读，复刻清单与哈希见 `workspace/batches/20270101-qinghe-legacy-replica-01/file-inventory.json`。

# 青禾旧法 v1.2.0 实现边界

这一版仍属于 `qinghe-legacy-direct` 方法族。它修复的是工程归属和运行时路径，保留旧版的逐帧画面、场景级布局、独立海报、品牌层、分轨混音和回执要求。

## 项目级引擎

核心引擎位于 `scripts/qinghe_legacy/engine/`，包含旧版直出链需要的确定性绘制和母版模块。它不导入 BeeMedia、BeeModel 或任何 `Developer` 目录下的其他项目。模型、旁白和数字人源片仍由当前批次或外部 worker 提供，核心引擎只读取已登记的运行目录。

运行入口是 `scripts/qinghe_legacy/native_render.py`。它通过环境合同绑定以下路径：

- `QINGHE_RUNTIME`。当前视频的独立运行目录
- `QINGHE_SOURCE`。该运行目录的 `source/`
- `QINGHE_STORY_FILE`。当前故事配置
- `QINGHE_PORTRAIT_DIR`。人物原图目录
- `QINGHE_AUDIO_LIBRARY`。可选的已登记音乐和拟音库

主题 `*look.py`、`plan.json`、旁白时间线、人物源片和素材属于运行时实例。它们由 Agent 在当前批次生成，不能写回方法包，也不能通过历史批次路径兜底。`coatlook.py`、`parrotlook.py`、`edgelook.py`、`glowlook.py` 等只保留为历史案例或当前运行文件。

## 运行合同

新运行目录必须至少包含：

```text
<runtime>/source/<topic>look.py
<runtime>/source/plan.json
<runtime>/source/en<k>.json
<runtime>/source/agent_decision.json
<runtime>/source/shot_plan.json
<runtime>/source/host_scene_plan.json
<runtime>/source/voice_receipt.json
<runtime>/source/mix_plan.json
<runtime>/work/live/timeline<k>.json
<runtime>/work/live/s<k>.wav
```

故事配置通过 `--story-file` 显式传入。入口默认只做合同检查，不会自动读取历史批次。实际渲染前先用 `--mode check`，再用 `--mode review` 生成 pilot，最后用 `--mode render` 扩拍。`review` 和 `render` 会自动启用严格运行合同，缺少 Agent 决策、TTS 回执、出镜计划或混音方案时直接阻断。

示例：

```bash
python3 scripts/qinghe_legacy/native_render.py \
  --runtime workspace/batches/<batch>/artifacts/runs/<run> \
  --story-file workspace/batches/<batch>/docs/category02/scripts.json \
  --k 1 --topic-module belllook --mode check
```

当前沙箱的 Python 若缺少 `cv2` 等原生绘制依赖，合同检查仍可执行。宿主机或专用运行环境执行 `QINGHE_PROBE_IMPORT=1 ... --mode check`，通过后才允许试拍和渲染。这个依赖属于本地渲染环境，方法包不把虚拟环境复制进项目。

## 版本和历史锁定

`qinghe-legacy-direct-v1` 保留为 v1.0.0 历史版本，旧批次的 `method-lock.json` 继续指向它。`qinghe-legacy-direct-v1.1` 保留为已废止的初始抽取版本。新批次锁定 `qinghe-legacy-direct-v1.2` 的 1.2.0。升级方法时继续新增版本，不能回写旧版本或批次中的运行源码。

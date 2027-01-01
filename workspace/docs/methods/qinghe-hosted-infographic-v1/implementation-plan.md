# 青禾信息图方法落地方案

## 目标

让当前 BeeFlow 的青禾视频达到已验收旧作的制作效果。方法必须真实驱动画面、声音、数字人、封面和发布材料，不能只把方法名称写进 production_plan.json。

## Agent 主导模式

1～8 步统一由 Agent 负责统筹、判断、调用和复核，BeeFlow 程序与外部 worker 作为 Agent 的固定工具。详细边界见 `agent-run-mode.md`。

## 目标执行边界

### Agent / Codex 负责

- 热点和同类参考研究
- 受众切口、标题、Five-S 创意和事实边界
- 逐句旁白与逐镜脚本
- 真实模板、品牌层、主播、配色、素材、音乐和音效选择
- 每个镜头的构图、动画、节奏、转场、数字人出镜理由和进出时点
- 独听、静音看、原速合看、口型、表演、遮挡和创意回归
- 返工意见处理和新的 Agent 决定文件

### BeeFlow 程序负责

- 意图识别、批次目录和幂等推进
- 脚本结构校验、旁白与逐镜数量校验
- 模板复制、素材登记、SHA-256 和许可记录
- 读取 agent_decision.json 并调用渲染器
- 生成 TTS/A2V job、轮询回执、合成、封面、发布材料
- ffprobe、解码、帧检查、回执、日志和硬门禁
- 只有前置阶段通过时才允许进入下一阶段

### 外部 worker 负责

- external-tts-mlx 生成旁白 WAV
- external-ltx-mlx 生成需要口型和表演的数字人片段
- worker 只执行模型任务，不决定创意、模板、镜头或验收结论

## 必须迁移的旧青禾能力

旧批次实际使用的入口是 `live.py`、`studio.py`、`perform.py`、`master.py` 和 `timeline*.json`。迁移时保留这些能力的行为，不直接复制 BeeMedia 工程依赖。

1. 逐句 cue 时间线。每段 spoken 必须绑定对应的 onscreen、visual、动作和起止帧。
2. 动态信息图绘制。标题、标签、卡片、线条、图标、数字、背景光影和进度条按帧变化。
3. 模板和品牌层。模板 ID、品牌水印、青禾标识、装饰层、封面和安全区要真实进入渲染输入。
4. 出镜计划。出镜段必须记录 spoken、audio_start、audio_end、位置、尺寸、进出场、遮挡结论和下一镜接法。位置必须由该镜 `avoid_regions` 计算，允许在中段出镜，没有安全区时取消本段，不得固定贴在成片上。
5. 音频一次混入。数字人片段复用对应时间区间，主旁白只进入最终音轨一次。
6. 试拍与返工。先做最难台词和最复杂布局的小样，实际看和听通过后才能扩展全片。
7. 结尾回收。最后一句、最后一个动作、音乐尾音和品牌层必须共同收束，不能硬切。

## 新的结构化决定文件

每条视频必须生成 `docs/videos/<video>/agent_decision.json`，至少包含：

- `status`，必须为 `approved`
- `runtime_bound`，必须为 `true`
- `method_profile`
- `selected_template_id`、`template_workdir`、`brand_layers`
- `presenter`、`voice`、`palette`
- `shot_bindings[]`
  - `shot`
  - `spoken`
  - `onscreen`
  - `visual`
  - `layout`
  - `animation`
  - `transition`
  - `host`
  - `music`
  - `sfx`
  - `start`、`end`
- `host_segments[]`
  - `shot`
  - `job`
  - `audio_start`、`audio_end`
  - `x`、`y`、`width`、`height`
  - `entry`、`exit`
  - `occlusion_check`
  - `avoid_regions`
  - `purpose`
- `cover_plan`
- `release_materials`
- `qa_plan`

渲染器必须读取该文件。只读取 production_plan.json 或脚本中的固定 CARD_TEXT 不算绑定。

## 渲染器改造顺序

1. 从旧青禾批次提取通用绘制和时间线能力，放入 BeeFlow 自有 `scripts/qinghe/`，去掉对 BeeMedia 工程目录的运行时依赖。
2. 让新渲染器读取 `agent_decision.json`，禁止固定 CARD_TEXT、固定镜头编号和固定数字人坐标成为主输入。
3. 用 `timeline` 计算每个镜头的实际帧范围、停顿、进出场和音频区间。
4. 用真实模板工程和品牌层生成背景、卡片、装饰、水印和安全区。
5. 按 host_segments 调用外部 LTX worker，回执写回对应镜头。
6. 以旁白时间线合成，保证每段旁白只混入一次。
7. 生成三种独立封面和平台发布材料。封面先生成无文字海报底图，再按画幅排版，人物自然融入，不使用数字人窗体或视频截帧。
8. 写出 `render_manifest.json`，包含 `agent_decision_sha256`、模板编号、逐镜绑定、A2V 回执和实际输出指纹。

## 门禁顺序

`script -> preflight -> audio_generate -> audio_review -> pilot -> assets -> render -> technical_qa -> creative_qa -> package -> archive`

任何阶段失败或待复核，后续阶段均为 blocked。旧回执不能跨版本继承。新的 render 必须同时满足脚本逐镜一致、模板真实选用、Agent 决定已绑定和机器文件健康。

Agent 的实际复核结果通过 `./beeflow agent-run review` 登记到批次内的 `docs/videos/<video>/agent_reviews/`，门禁会优先消费这些文件。这样审片证据和程序回执分开保存，程序不会把旧的机器预检当作新的 Agent 结论。

## 当前批次的处理顺序

1. 修复 video-01 的 7 段旁白与 6 镜头不一致。
2. 修复 video-02 第 1 镜 spoken 漂移。
3. 重新选择并复制真实模板，更新 resource_selection.json 和模板试拍证据。
4. 由 Agent 生成两条新的 approved agent_decision.json。
5. 用迁移后的青禾方法渲染新的 v4 运行目录，保留 v3 作为失败对照。
6. 做完整音频复核、逐帧技术审片和创意回归，全部通过后才打包归档。

## 不采用的做法

- 不把 method_profile 写入计划后就视为方法已执行。
- 不允许渲染器临时补镜头、改写 spoken 或使用固定卡片代替逐镜决定。
- 不把 ffprobe、关键帧抽查或文件存在当成口型、表演和创意通过。
- 不用手工修改 status 或 method_runtime_bound 绕过门禁。

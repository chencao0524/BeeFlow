# Agent 主导模式

## 结论

青禾视频的 1～8 步可以全部由 Agent 负责统筹和推进。Agent 读取每一步产出，做判断，调用对应 CLI 或 worker，处理失败反馈，决定重试或进入下一步。用户不需要逐节点驱动。

## Agent 负责的完整闭环

1. 研究热点、参考片和素材库
2. 形成选题、创意和事实边界
3. 写旁白、逐镜脚本和时间线
4. 选择真实模板、品牌层、主播、配色、素材和声音
5. 提交 TTS、A2V、渲染和封面任务
6. 读取实际产出并做独听、静音看、原速合看
7. 根据失败意见返工，最多执行约定的返工循环
8. 通过门禁后打包、归档并更新交接

## Agent 调用的固定能力

- `topic-fetch` 负责抓取和保存榜单证据
- `film visual-study` 负责保存参考研究和素材许可记录
- `film preflight` 负责结构门禁
- `submit-audio` 负责提交旁白任务
- `external-tts-mlx` 负责生成 WAV
- `external-ltx-mlx` 负责数字人 A2V
- `qinghe-method-render` 负责读取 agent_decision.json 并合成画面
- `film inspect`、视频理解和本地 ffprobe 负责复核证据
- `pipeline gate` 负责阻止跳过阶段
- `package` 和 `archive` 负责交付和存档

## 边界

Agent 是流程负责人和审片负责人。BeeFlow 程序执行确定性文件操作、时间线合成、哈希、日志和门禁。外部 worker 执行模型推理。任何 worker 回执或机器检查都不能代替 Agent 的创意判断和实际声画审片。

## 无人值守要求

Agent 每次调用 CLI 后都读取结构化回执。失败时必须把反馈写入 retry context，应用修正后以新运行目录重试。前置阶段未通过时禁止调用后续能力。最终只有 Agent 审片证据和机器证据同时通过，才能归档。

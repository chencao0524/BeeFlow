# Agent 主导重构方案

## 重构目标

BeeFlow 只固化程序可靠性。Agent 负责从自然语言意图到最终审片的完整制作闭环。当前程序仍有一部分入口把 `advance`、固定渲染器和机器预检当成制作主流程，需要调整为 Agent 主循环调用工具。

## 当前问题

| 位置 | 当前行为 | 问题 |
|---|---|---|
| `beeflow pipeline advance` | 程序按阶段循环并尝试调用 pilot、render、check | 看起来像程序在做制作，Agent 决策可能没有进入运行时 |
| `request_router.py` | CLI 先执行确定性能力，遇到 Agent 节点停止 | 缺少 Agent 读取回执、判断、继续或返工的统一协议 |
| `render_hot_batch.py` | 通用文字帧渲染器可以从脚本直接合成 | 可能绕过 Agent 的逐镜视觉决定 |
| `production_pipeline.py` | 机器预检写回状态，部分旧回执仍可能被读取 | 需要统一区分机器证据、Agent 复核和阶段放行 |
| `execution_dashboard.py` | 展示阶段状态和内容 | 需要显示执行归属、Agent 决定是否进入渲染和阻塞来源 |
| `topic_run.py --advance` | 创建批次后直接进入程序推进 | 不符合 Agent 主导的连续闭环 |

## 目标架构

### Agent 主循环

Agent 负责以下动作：

1. 解析用户意图并选择能力组合。
2. 调用 CLI 创建批次和程序输入契约。
3. 研究热点、参考片、素材和方法。
4. 写入创意、脚本、模板选择和 `agent_decision.json`。
5. 调用 TTS、A2V、渲染和封面能力。
6. 读取所有结构化回执和实际媒体产出。
7. 使用视频、音频和图像理解能力审片。
8. 把失败意见写入 retry context，返工并建立新运行目录。
9. 所有门禁通过后调用打包和归档。

### BeeFlow 程序层

BeeFlow 不做创意判断。它只负责：

- 请求和阶段契约
- 文件路径、批次隔离、版本和 SHA-256
- 素材许可记录
- worker job、轮询和失败回执
- 时间线合成和确定性渲染
- 机器证据、日志和看板
- 阶段依赖、旧回执失效和硬门禁
- 失败反馈的保留和重试上下文

### 外部 worker

外部 worker 只执行模型推理。它们不选择主题、模板、镜头，也不判断质量。

## 需要重构的入口

### 1. 增加 Agent 协议层

新增 `agent-run` 能力，提供以下确定性接口：

- `agent-run start <batch>`，读取当前状态并返回首个待处理节点
- `agent-run decision <batch> --video <id> --file agent_decision.json`，校验 Agent 决定并登记
- `agent-run review <batch> --video <id> --file agent_review.json`，校验 Agent 复核证据并登记
- `agent-run retry <batch> --video <id> --stage <stage>`，生成包含失败意见的 retry context
- `agent-run next <batch>`，只返回下一步，不替 Agent 做决定

该接口不调用模型。当前 Codex、agy 或 Claude 会话作为 Agent 调用这些接口。

复核文件统一写入 `docs/videos/<video>/agent_reviews/<stage>.json`。`audio_review`、`pilot`、`technical_qa` 和 `creative_qa` 的阶段校验优先读取这些 Agent 文件，再保留旧路径作为兼容入口。程序只验证字段、证据路径和阶段依赖，不替 Agent 生成结论。

### 2. 收窄 `pipeline advance`

`advance` 保留为恢复和状态检查入口，不再把它当成创意制作器。遇到以下节点必须停止并返回 Agent action request：

- topic 选择
- creative
- visual study
- script
- preflight 创意判断
- audio review
- pilot review
- technical QA
- creative QA
- method runtime binding

只有在 Agent 决定已经登记后，程序才执行确定性工作。

### 3. 统一渲染分发

所有渲染都通过一个 dispatcher。dispatcher 根据 `production_plan.json` 和 `agent_decision.json` 选择方法渲染器，禁止直接调用旧的通用文字帧渲染器作为最终成片入口。青禾方法必须读取逐镜决定、真实模板、品牌层和 host_segments。

### 4. 统一审片证据

Agent 复核文件至少要记录：

- 实际视频文件和 SHA-256
- 独听证据
- 静音观看证据
- 原速合看证据
- 口型、表演、遮挡、节奏和结尾结论
- 最早问题的时间、帧号、原表现和修法
- 是否需要返工以及下一轮必须处理的反馈

机器检查只能作为辅助证据。

### 5. 统一看板

看板显示：

- Agent 或程序的执行归属
- `agent_decision.json` 是否已批准并运行时绑定
- 当前首个未通过节点
- 后续节点的阻塞来源
- 参考研究、创意、脚本和制作决策的可观察内容
- 技术节点的状态、进度和失败原因

## 迁移顺序

1. 先完成 Agent 协议和渲染 dispatcher。
2. 将旧青禾 `live.py`、`studio.py`、`perform.py`、`master.py` 的行为迁移到 BeeFlow 自有方法目录。
3. 将青禾渲染器改为只消费 `agent_decision.json`。
4. 将 `advance` 改为 Agent action request 模式。
5. 对当前 v3 批次修复脚本和真实模板绑定。
6. 用新运行目录生成 v4。
7. 完整声画审片、技术审片和创意回归通过后再打包。

## 验收标准

- Agent 可以独立完成 1～8 步，不需要用户逐节点驱动。
- 程序无法在缺 Agent 决定或缺 Agent 审片时放行。
- 同一脚本、模板、旁白和出镜决定可以被重现。
- 失败意见会进入下一次运行上下文。
- 任何旧回执、固定卡片或机器检查都不能替代 Agent 的实际判断。

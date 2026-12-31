# BeeFlow 制作方法包

这里登记可复用的制作方法、组合配置和验收边界。方法包是项目级规则，批次是一次实际运行，案例是带证据的结果。三者分开保存，避免把某个批次的临时决定误当成长期规则。

## 三层结构

| 层 | 保存内容 | 变化方式 |
| --- | --- | --- |
| 方法包 `methods/` | 稳定流程、输入输出、职责边界、硬门禁、已知失败 | 通过新版本升级，不修改旧批次 |
| 配置 `profiles/` | 把方法、模板、声音、worker 和审片组合成一种可执行路线 | 选用时写入批次锁定文件 |
| 批次 `workspace/batches/<id>/` | 原稿、参数、素材、日志、回执和成片 | 每次运行保留独立版本和证据 |

## 当前登记的方法

| method_id | 适用场景 | 核心能力 | 状态 |
| --- | --- | --- | --- |
| `qinghe-digital-human-v1` | 青禾主持或数字人辅助信息图 | 句段音频驱动的整段表演、出镜安全区、口型与原速合看 | ready |
| `gpu-video-v1` | 本地 GPU 或云端视频生成 | worker 合同、GPU/CPU 分工、供应商可切换和产物追溯 | ready |
| `lecture-ppt-v1` | 课件视频与可编辑 PPT | 原文锁定、groups/sections/pages/shots、音频时间锚点 | ready |

## 复用规则

1. 先用 `./beeflow method list` 查看可用方法和配置。
2. 由 Agent 根据内容选择 profile，不能在生产中临时拼接一套未登记的流程。
3. 开始批次前用 `./beeflow method lock --profile <profile-id> --batch <batch-id>` 写入 `workspace/batches/<batch-id>/docs/method-lock.json`。
4. 运行前由 `./beeflow method check <method-id>` 检查方法包和依赖文档是否完整。
5. 批次只引用锁定的版本和哈希。改进方法时创建新版本，旧批次不回写。
6. 成片验收后在批次 handoff 中记录实际复用的方法、偏离项和证据路径。失败样本也保留，不能只沉淀成功经验。

## 职责边界

- Agent 负责理解文稿、判断受众、选择方法配置、提炼创意和组织脚本。
- BeeFlow CLI 负责方法登记、版本锁定、输入输出校验、时间线、门禁、重试和证据写入。
- 外部 worker 负责 GPU 推理或特定模型运行。worker 不负责选题、脚本和最终验收。
- CPU 负责文件整理、解码、裁切、叠加、FFmpeg 合成和结构化检查。GPU 负责模型推理类生图、生视频和需要模型计算的表演生成。

方法包不保存凭据、Cookie、签名链接或宿主机私有绝对路径。运行时路径由批次和环境配置解析。

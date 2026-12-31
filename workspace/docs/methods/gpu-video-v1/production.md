# GPU 视频方法

1. Agent 先判断镜头是否真的需要模型生成。可用本地素材和 CPU 完成的剪辑，不进入 GPU worker。
2. BeeFlow 生成标准 job，输入只引用批次内文件或已登记的外部文件，并写入 SHA-256。A2V job 必须包含 `audio`，首帧、提示词和音频都不可缺。
3. worker 在外部运行时只负责推理。模型权重、Python 环境和 Metal/CUDA 设备留在外部运行时，BeeFlow 只接收 job 和回执。
4. 本地 GPU、远端 GPU 和云端 API 统一返回 provider、model、version、device、参数、输入哈希、输出哈希和失败状态。切换供应商不改变分镜和验收合同。
5. CPU 负责解码、裁切、叠加、转码、音轨整理和结构化检查。GPU 负责模型推理类生图、生视频、超分或 A2V，只有在 profile 明确列出时才调用。
6. 先生成最难镜头的小样，检查运动和主体连续性，再批量扩展。失败 job 保留，重试使用新 run 目录，不能覆盖原输出。

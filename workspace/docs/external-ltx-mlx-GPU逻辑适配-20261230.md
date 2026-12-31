# external-ltx-mlx GPU 逻辑适配

日期为 2026-12-30。本文面向新作，默认模型推理走宿主机 MLX GPU。CPU 代码保留为历史复现和对照，不作为新作的自动降级路径。

## 总原则

CPU 擅长且不依赖具体模型的工作继续留在 BeeFlow。生图、生视频、TTS、ASR、视觉理解和放大等模型能力从 BeeFlow 核心中剥离，分别实现本地 GPU provider 和云端 API provider。切换本地模型或云端 API 时，BeeFlow 只替换 provider，不改变批次、验收、制品和归档流程。

## 结论

BeeFlow 的 CPU 实现并不是一套需要全部搬到 GPU 的新模型。它包含两类逻辑：

1. LTX 2.5 的基础能力，包括文本编码、权重读取、VAE 编解码、Transformer 去噪、噪声调度和 MP4 输出。这些能力已经由 BeeModel 的 `ltx_pipelines_mlx` 提供，优先复用外部 MLX pipeline。
2. BeeFlow 自己增加的条件控制，包括 `Shot` 的起止锚点、干净 token 锁定、动作底片编码和每步 `GAIN` 混合。这些属于需要重新验证的 GPU 适配逻辑，不能直接把 Torch CPU 张量代码复制过去。

当前 worker 已经正确走第二类之外的 GPU 基础路径。它通过 MLX `generate` 入口生成 `prompt + first`，并在启动时拒绝没有 Metal GPU 的宿主机。新作不应再把 `scripts/film_ltx.py` 当成主渲染入口。

## CPU 特殊逻辑清单

| CPU 代码 | 作用 | GPU 处理建议 | 当前状态 |
| --- | --- | --- | --- |
| `scripts/film_ltx_cpu/context.py` | Gemma 文本编码和 connector | 使用外部 pipeline 的 MLX Gemma 和 connector | 不迁移源码 |
| `scripts/film_ltx_cpu/ops.py` | safetensors 读取、FP32 矩阵乘、Accelerate kernel | 使用外部 MLX loader 和 Metal kernel | 不迁移源码 |
| `scripts/film_ltx_cpu/vae.py` | guide 编码、latent 解码和像素转换 | 使用外部 MLX VAE。motion 适配时再调用其视频编码接口 | 部分复用，待验证 |
| `scripts/film_ltx_cpu/diffusion.py:SIGMAS` | 八步 distilled schedule | 使用外部 `DistilledPipeline` 的 schedule | 不手工复制 |
| `diffusion.py:Shot` | 起始和末帧的 clean token 锁定 | 优先使用外部 `images`、keyframe conditioning | `first` 已由 worker 覆盖 |
| `film_ltx.py:GAIN` | 每个去噪步把预测 latent 与 motion guide latent 混合 | 需要 MLX conditioning 或 pipeline hook | 尚未适配 |
| `film_ltx.py:encode_guide` | 将运动底片编码成 LTX latent | 使用 MLX VAE video encoder 或 IC-LoRA control encoder | 尚未适配 |
| `film_ltx.py` 的 `ffmpeg` sink | 输出 MP4 | 继续由 FFmpeg 或硬件编码器处理 | 记录编码器后再优化 |

## 当前 GPU 覆盖范围

### 已覆盖

`prompt + first` 走以下路径：

```text
BeeFlow job
  → external_ltx_mlx_worker.py
  → external_ltx_mlx_cli.py
  → ltx_pipelines_mlx.cli generate
  → Metal GPU
```

worker 会先探测 `mx.metal.is_available()` 和 `Device(gpu, 0)`。设备不可用时任务失败，不会切回 `film_ltx.py`。

### 待覆盖

#### `first-last`

外部 LTX CLI 已支持重复 `--image`，可以把起始图片固定在像素帧 0，把结束图片固定在最后一帧。建议先做这个适配，因为它不需要复制 CPU 的 `Shot` 实现。

候选调用形式如下：

```text
generate
  --image first.png 0 1.0
  --image last.png <last_pixel_frame> 1.0
```

需要用同一组素材跑对照，检查末帧是否真正落到指定图像，不能只依据 CLI 成功返回。

#### `motion-first`

当前 CPU 逻辑把 motion plate 逐帧送入 VAE，得到 guide latent，再在每个 denoise step 使用：

```text
x0[采样区间] = lerp(x0[采样区间], guide, GAIN[step])
```

这不是普通的首帧图片条件。外部 MLX CLI 有 `ic-lora --video-conditioning` 能力，但它要求适配的 IC-LoRA 权重和训练时约定的控制视频类型。现有 motion plate 是否符合该控制类型需要实测，不能直接把 `motion` 文件传给 IC-LoRA 就宣称等价。

适配顺序建议如下：

1. 先用现成 IC-LoRA control path 做最小试片，记录控制权重、输入格式、画面动作和失败样本。
2. 若 IC-LoRA 不能保持现有 motion 语义，再实现一个 MLX `MotionGuideConditioning`，将视频 VAE latent 和 `GAIN` 调度接入 `DistilledPipeline` 的 denoise loop。
3. 只在逐帧对照证明运动方向、节奏、主体数量和首尾连续性之后，开放为 BeeFlow 的 `motion` GPU provider。

#### `motion-first-last`

该模式要同时验证视频控制和首尾锚点，放在 motion 适配之后。不能将 `first-last` 的成功外推到这个组合。

## 适配时不应搬运的内容

- 不搬 `film_ltx_cpu/ops.py` 的 Accelerate C++ kernel
- 不搬 CPU safetensors mmap 和手写 FP32 GEMM
- 不复制 CPU Gemma 编码器和 connector
- 不自行复制基础 LTX schedule，避免和外部 pipeline 版本漂移
- 不把 CPU 版本的 `GAIN` 数值直接当作 GPU 版本的合格参数
- 不把 `ic-lora` 控制视频的结果当作原 motion guide 算法的等价证明

## GPU 适配的验收门槛

每个适配模式都要保留独立 job 和 receipt，至少记录：

- provider 和 pipeline 版本
- MLX 版本、GPU 型号和设备信息
- 模型、LoRA 和控制视频的 SHA-256
- 输入模式、帧数、帧率、宽高和 seed
- 实际控制参数和每步 schedule
- 输出视频编码器、输出 SHA-256 和完整解码结果

视觉验收需要逐帧查看：

- 首帧和末帧是否分别命中指定条件
- motion 的主体数量、动作方向、速度和接触关系
- GPU 适配版与 CPU 历史版的差异是否来自模型路径而不是条件丢失
- 输出是否在中间帧出现跳变、复制、静止或背景漂移

## 新作执行规则

| 需求 | 当前选择 |
| --- | --- |
| 纯文本或首帧图片 | `external-ltx-mlx` GPU worker |
| 首尾图片约束 | 完成 `first-last` GPU 适配后使用，当前先做独立试片 |
| motion 运动底片 | 当前暂缓 GPU provider，不自动回退 CPU，先做 IC-LoRA 和 MLX hook 对照 |
| 没有可用 GPU provider | 返回 `provider_unavailable`，保留计划和输入，不生成 CPU 替代品 |

这样可以保证“新作走 GPU”的目标真实成立，同时保留 BeeFlow 现有算法的可追溯性。CPU 实现只作为研究资料和历史对照，不会在新作中隐式接管渲染。

## CPU 特殊逻辑是否值得迁移到 GPU

不需要把所有特殊逻辑都改写成 GPU 版本。判断标准是它是否参与大规模 latent 计算，以及是否会在每个 denoise step 重复执行。

| 逻辑 | 处理方式 | 是否需要 GPU 适配 |
| --- | --- | --- |
| 批次清单、路径、SHA-256、状态机 | 留在 BeeFlow CPU 侧 | 不需要 |
| FFmpeg 取帧、时间戳和画幅检查 | 留在 worker 的 CPU 侧 | 不需要。它是一次性输入预处理 |
| prompt 文件读取和参数构造 | 留在 CPU 侧，再传给 MLX | 不需要 |
| `SIGMAS`、`GAIN` 这类少量常量 | 留在控制层或转成 MLX 标量 | 不需要单独迁移 |
| 起止帧条件的选择 | 使用外部 pipeline 的 image/keyframe API | 不复制 CPU `Shot` |
| VAE 编码 motion guide | 由 GPU pipeline 或 GPU VAE 完成 | 需要 GPU 路径 |
| 每步 `lerp` motion latent 混合 | 如果保留该算法，必须在 MLX latent 上执行 | 需要 GPU hook |
| Gemma、connector、Transformer、VAE 解码 | 使用外部 MLX pipeline | 不迁移 CPU 实现，直接复用 GPU 实现 |
| MP4 编码和哈希 | 先保留 CPU，单独记录编码器 | 暂不需要迁移 |

因此，真正需要决定的只有 motion guide。它的输入抽帧、尺寸检查和文件校验可以留在 CPU。motion latent 的编码和每个去噪步骤的约束如果继续保留，就必须进入 GPU pipeline。其余 CPU 特殊逻辑可以保留为 BeeFlow 的控制代码，不会抵消 GPU 推理的意义。

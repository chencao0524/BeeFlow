# BeeFlow 制作流程程序化 TODO

建立日期：2026-12-30

这份清单把《执行门禁与防漏清单》《制作前整体检查》《热点批量生产》《批次流程》《短视频文案与分镜》《逐帧技术审片》里的要求拆成独立阶段。每一步都要能按单条视频或整批运行，并保存输入摘要、输出摘要、运行编号和状态回执。

## 已确定的阶段顺序

```text
topic_evidence
creative
visual_study
script
preflight
pilot
audio_generate
audio_review
assets
render
technical_qa
creative_qa
package
archive
```

## TODO

- [x] 统一批次和视频任务的阶段契约
- [x] 初始化单条、热点批量和参考视频批次
- [x] 记录每个阶段的输入和输出 SHA-256
- [x] 查询整批或单条视频状态
- [x] 阻止跳过前置阶段
- [x] 对热点候选数和独立任务数做硬门禁
- [x] 校验已有创意复核、脚本和 preflight 回执
- [x] 识别外部 TTS worker 的重试版本，不把 v1 失败误算成整条失败
- [x] 视觉参考研究独立检查和回执
- [x] 试读、试拍和最难动作小样的独立检查模板
- [x] 配音生成与人耳复核分开登记
- [x] 单条、热点批量和参考视频共用 TTS 提交入口
- [x] 素材来源、许可和资源清单门禁
- [x] 独立注册画面生成结果和运行参数的回执目录
- [x] 独立注册时间线合成结果的回执目录
- [x] 技术审片回执校验，包含数字人硬门禁字段
- [x] 创意回归回执校验
- [x] 封面、发布文案、来源清单和哈希的交付门禁
- [x] 批次 handoff 和批次归档索引自动更新
- [x] 把每一步接入独立 CLI 命令
- [x] 自然语言请求编译为 `hotboard`、`reference`、`topic`、`lecture` 意图
- [x] `topic-run fetch` 默认生成 web.run 抓榜请求，`topic-run import-web` 回写并保存原始快照，不再只读取手工 topics-file
- [x] v2 视觉研究门禁要求用户链接、主动平台搜索、素材许可和镜头绑定
- [x] 新批次固定创意、逐镜脚本、配音复核、素材、技术审片契约版本
- [x] 建立程序与 Agent 边界表并存档到 `docs/流程边界与程序化审计-20261231.md`
- [x] 建立 `./beeflow request` 高层能力路由，按自然语言生成能力链和 `request-plan.json`
- [x] 将素材库模板选择、资源试拍、逐镜脚本和计划画幅绑定到 v2 生产契约
- [x] 阻止 pilot/旁白文件冒充真实画面资产，要求 `resource_selection.json` 与 `selected_library_ids`
- [x] render 阶段读取并核对计划画幅，拒绝脚本计划与成片尺寸不一致

## 统一回执

每个阶段在下列目录建立独立运行目录，旧回执不覆盖。

```text
artifacts/pipeline/<video-id>/<stage>/<run-id>/receipt.json
```

回执至少包含：

- `schema`
- `batch_id`
- `video_id`
- `stage`
- `status`
- `started_at`
- `finished_at`
- `input_paths`
- `input_sha256`
- `output_paths`
- `output_sha256`
- `details`

## 当前批次的边界

`20261231-douyin-hot-topic-01` 保留为当前实测批次。它已经有热点证据、创意复核、脚本、preflight 和 GPU TTS 结果，但没有因此自动变成成片。视觉研究、试拍、配音人耳复核、画面、合成、技术审片、创意回归和交付仍必须分别通过。

当前的 `archive` 只负责批次内 `handoff.md` 和 `docs/film/archive.json`。跨批次经验库仍需按 `film learn` 的登记规范单独复核，不会由归档命令自动把未确认的方法写入全局经验。

## 不是 CLI 缺失，而是每批必须实际完成的内容

- 视觉研究中的观察和本机最难动作试验仍要按真实素材完成，结构校验不能代替观看。
- 配音自然度、句末落点和章节停顿仍要人耳确认。
- 外部生图、生视频、TTS、云端 API 或本地 worker 仍由对应后端实际执行，BeeFlow 只负责统一输入、门禁和回执。
- 技术审片和创意回归必须针对最终 MP4 留实评证据。
- 只有交付门禁通过后才能运行 `pipeline archive`。


## 2026-12-31 三项硬门禁落地记录

- [x] 模板必须真实选用：模板编号来自 ready 素材橱窗，工程复制到当前批次，登记来源、许可、试拍和哈希。
- [x] 脚本必须驱动画面：逐镜 `spoken/visual/onscreen` 与 TTS segment 一一绑定，渲染产出 `render_manifest.json`，门禁逐项比对。
- [x] 画幅必须与计划一致：pilot、render、技术审查读取 `production_plan.canvas`，成片由 ffprobe 实测核对。
- [x] 失败回归测试：镜头数量不一致、spoken 漂移、模板工程缺失和 manifest 绑定不一致均阻断流水线。

## 2026-12-31 方法包与复用锁定

- [x] 建立 `workspace/docs/methods/catalog.json` 方法注册表。
- [x] 建立青禾数字人、GPU 视频、课件与 PPT 三个版本化方法包。
- [x] 建立 `qinghe-hosted-infographic-v1`、`gpu-a2v-ffmpeg-v1`、`lecture-ppt-pm-v1` 三个组合 profile。
- [x] 增加 `./beeflow method list/show/check/lock`，模型负责选 profile，CLI 负责校验与冻结版本。
- [x] 为微博数字人批次和 PM 课件批次写入 `docs/method-lock.json`，记录方法、profile、catalog 哈希。
- [x] 新增 2 项方法注册单元测试，全量测试共 185 项通过。

# 从渠道洞察到批量视频

确定视觉体验后、定稿前按[分类型搜片与逐帧拆片](film-library/visual-reference-study/SKILL.md)记录每种体验的参考与原创取舍。试片后补实测证据、适用边界，沿用原经验库。

[技术审片与回执](film-library/frame-media-review/SKILL.md)随素材、试片、成片和封面流转，返修另建编号。

开工、修片与交付都要[先查方法再归档](film-library/README.md)。其他项目的试验和复用反馈走[统一交接](film-library/handoff.md)，由 BeeFlow 校验、接收并在工作区登记。跨项目收单不需要重建分镜、重新生成影片或发布。

## 建立批次

批次 ID 使用 YYYYMMDD-渠道-主题-序号，例如 `20261222-douyin-coffee-01`。跨渠道对比可用 multi，并在样本和视频清单中分别标注渠道。接续已有任务时复用原批次。

在 BeeFlow 根目录执行以下示例，先替换批次 ID。若目录已存在，命令会停止创建，保留原文件。

```sh
batch=workspace/batches/20261222-douyin-coffee-01
mkdir -p workspace/batches &&
mkdir "$batch" &&
mkdir -p "$batch/docs" "$batch/artifacts/source" "$batch/artifacts/runs" "$batch/artifacts/delivery" &&
cp workspace/templates/handoff.md "$batch/handoff.md" &&
cp workspace/templates/manifest.csv "$batch/manifest.csv"
```

填写 handoff.md 并在 [工作区索引](../README.md) 登记。下文路径相对该批次目录。只做洞察或创意时可停在对应阶段。

## 记录过程

| 阶段 | 文件或目录 | 记录重点 |
| --- | --- | --- |
| 样本 | artifacts/source/ 和 docs/samples.csv | 为样本分配 ID，记录渠道、作品 ID 或公开链接、采集时间、统计窗口、原始指标、使用授权和本地路径。缺失值留空 |
| 洞察 | docs/insights.md | 为洞察分配 ID，引用样本 ID，写清样本量、筛选条件、指标分母、局限与假设。跨渠道比较先核对指标定义 |
| 创意 | docs/creative.md | 为创意分配 ID，关联洞察，写明受众、最想知道答案的问题或让人停下来的发现、叙事和要测试的变量 |
| 脚本 | docs/scripts/ | 先按[开场要求](../../AGENTS.md#跨平台短视频逐项验收)写第一句、首帧、紧接的线索与兑现镜头。有吸引力的问题开头就问。无合适问题时写具体发现或动作。每个版本保留独立文件，列出镜头时长、画面、旁白、字幕、素材 ID 和提示词 |
| 生成 | artifacts/runs/<运行ID>/ | 保存生成配置、模型版本、可用时的随机种子、日志、中间素材和候选视频。每次重跑使用新 ID |
| 质检与交付 | docs/qa.md 和 artifacts/delivery/ | 按视频 ID 核对画幅、时长、画面连续性、音画同步、字幕与素材授权。记录结果和未检项，交付目录仅放通过验收的版本 |

## 批量追踪

[视频清单](../templates/manifest.csv) 每行对应一次视频生成尝试。使用批次相对路径，重试追加行，保留失败原因。可通过视频 ID 和运行 ID 定位具体版本。先核对成功、失败、待检和通过数量，再更新交接。未经核验的结果标为待检。

热点批量任务另外执行[热点批量生产硬门禁](热点批量生产.md)。`./beeflow hot-batch check <批次ID>` 必须确认候选数、独立任务数和榜单证据一一对应，`./beeflow hot-batch status <批次ID>` 只按实际成片统计完成数。

## 固定制作流程 CLI

所有自然语言生产请求先经高层能力路由：

```sh
./beeflow request --text "最近3天抖音热点，选5个主题并制作视频，最后做技术审查"
./beeflow request --text "给你这段文案做课件视频，参考 https://example.com/video/123" --execute
```

路由器输出 `docs/request-plan.json`，明确哪些步骤由 CLI 执行，哪些步骤等待模型判断或实际审看。低层命令可以独立运行，但不能跳过已识别的能力链。

热点选题先用参数化入口抓取原始榜单，再由模型筛选候选，禁止只在提示词里约定来源。自然语言请求先经过 `./beeflow topic --text ...` 编译为结构化意图。`--source` 省略时默认抖音。可选单源为 `douyin`、`wechat`（视频号）、`weibo`、`bilibili`（B站）和 `x`，使用 `all` 或 `全网` 时表示五个源全部纳入本批。`--count` 省略时，热点输入必须是模型按热度与 BeeFlow 适配程度筛出的 5–10 条，实际条数原样执行。传入 `--count N` 时严格执行 N 条。直接主题和参考视频属于普通单条任务，除非明确指定数量，不套用热点 5–10 条默认。`--days` 默认 1，表示当天，可指定任意正整数范围，例如 3、7、30、90。全网模式要求每条候选在输入文件中明确 `platform` 或 `source_key`，证据会按候选逐条保存平台、榜单口径、时间范围和来源链接。

```sh
./beeflow topic --text "最近3天抖音热点，做5条视频" --execute
./beeflow topic --text "参考这个视频做一条 https://example.com/video/123"
./beeflow topic --text "做2条关于冬日穿搭的视频"
./beeflow topic-run fetch --source douyin --days 3 --out <批次目录>/artifacts/source/raw-hot-board.json
./beeflow topic-run import-web --request <批次目录>/artifacts/source/raw-hot-board.web-run-request.json --response <批次目录>/artifacts/source/web-run-response.json --out <批次目录>/artifacts/source/raw-hot-board.json
./beeflow topic-run --batch <批次ID> --count 5 --topics-file <热点快照.json>
./beeflow topic-run --batch <批次ID> --topics-file <模型筛选后的5到10条.json>
./beeflow topic-run --batch <批次ID> --count 5 --source weibo --topics-file <微博快照.json>
./beeflow topic-run --batch <批次ID> --count 5 --source all --days 7 --topics-file <多源快照.json> --advance
./beeflow visual-study init <批次ID> --platform 抖音 --reference-url <用户给的参考链接>
./beeflow visual-study add-search <批次ID> --id search-01 --platform 抖音 --query "同类视觉体验" --url <平台搜索页> --result <候选作品页>
./beeflow visual-study add-material <批次ID> --id material-01 --kind self_generated --path-or-url <批次内文件> --license-status 自制 --usage "本片镜头" --status adopted
./beeflow visual-study add-row <批次ID> --video video-01 --row-json <视觉体验记录.json>
./beeflow visual-study check <批次ID>
```

`topics-file` 是本轮实际检索的证据输入，不是提示词。多源快照的每条候选至少包含 `term`、`platform`、`value`、`url` 和时间字段。使用 `--days N` 时（N 大于 1），快照顶层必须声明同值的 `range_days` 或 `days`。`--source all` 还要求顶层 `sources` 或 `source_snapshots` 明确列出五个源，即使某个平台没有入选候选。CLI 会拒绝未知平台、全网模式缺平台或来源覆盖、时间范围不一致以及单源批次混入其他平台的候选，然后才创建独立视频任务。

视觉研究也有固定 CLI。用户给了参考链接时先登记到 `requested_references`，随后必须由 Agent 在指定平台或同类平台实际检索更多作品，逐条写入 `searches`，再登记外部、本地或自制素材及许可到 `materials`，最后把每类体验绑定到具体视频的 `rows.search_ids` 和 `rows.material_ids`。`visual-study check` 会拒绝只有链接、只有截图、没有检索证据或没有素材许可的记录。

制作流程的阶段契约见[制作流程程序化 TODO](制作流程程序化TODO.md)。每个阶段既可以对整批执行，也可以传 `--video video-01` 只处理一条。单条通过一个阶段后可以立即继续该条的下一阶段，不需要等待整批。阶段检查不会替代生成器或人工审片，必须先有对应文件和实际证据，再由命令写入不可覆盖的阶段回执。

```sh
./beeflow pipeline init <批次ID> --mode hot-batch
./beeflow pipeline status <批次ID>
./beeflow pipeline next <批次ID>
./beeflow pipeline gate <批次ID> <阶段> [--video video-01]
./beeflow pipeline check <批次ID> <阶段> [--video video-01]
./beeflow pipeline scaffold <批次ID> <阶段> [--video video-01]
./beeflow pipeline record <批次ID> <阶段> --video video-01 --input <批次内文件> --output <批次内文件>
./beeflow pipeline audio-submit <批次ID> --ref-audio artifacts/source/reference.wav --voice-label pm-reference --ref-text "参考音频实际说的文字"
./beeflow pipeline pilot-build <批次ID> [--video video-01]
./beeflow pipeline pilot-review <批次ID> --video video-01 --status pass --note "静音、独听、合看均通过"
./beeflow pipeline advance <批次ID> [--video video-01]
./beeflow pipeline archive <批次ID>
```

`pipeline advance` 是幂等调度入口。它按视频逐条读取阶段回执，跳过已通过阶段，调用 pilot 和正式渲染入口，自动写入可机器验证的音频、素材、技术、创意结构和交付回执。遇到外部 worker 未完成、素材缺失或真实质量问题时，只停止对应视频并留下原因，不影响其他视频。重新运行会从最近的未通过阶段继续。

`pilot-build` 会先检查 `preflight`，再用成功旁白生成 5 秒首屏试拍。若 FFmpeg 包含 `drawtext`，直接使用文字滤镜；当前 macOS Homebrew FFmpeg 缺少该滤镜时，入口自动编译项目内的 `scripts/pilot_text_frame.m`，用 Cocoa 生成四张文字帧后再由 FFmpeg 合成。生成成功且文件、画幅、音轨、可解码性检查通过后，pilot 自动写入 `pass`，不再停在人工作为门禁。正式成片仍由后续技术审片和创意回归负责质量验收。如果系统既不是 macOS，也没有 Cocoa 编译器，才降级为仅色块的 `drawbox-fallback-no-text`，该结果明确不能作为通过依据。

旧的 `pending` 试拍回执会保留作历史记录。当前 `pilot-build` 生成成功后直接写入 `pass`，`pipeline status` 会分别显示 `pass`、`fail` 和 `pending`，只有 `pass` 能解除下一阶段门禁。

人工复核使用 `pilot-review` 登记。它只更新指定视频，单条通过即可继续该条的 `audio_generate`，整批状态仍由所有视频各自的回执决定。

阶段顺序是 `topic_evidence`、`creative`、`visual_study`、`script`、`preflight`、`audio_generate`、`audio_review`、`pilot`、`assets`、`render`、`technical_qa`、`creative_qa`、`package`、`archive`。pilot 需要真实旁白，因此先生成并独听音频，再做试拍。每次检查把回执保存到 `artifacts/pipeline/<video-id>/<stage>/<run-id>/receipt.json`，不覆盖旧运行。

`record` 用于登记外部 worker、FFmpeg、模型生成器或人工审片已经产生的文件。它仍然执行同一个阶段校验，不能用一条“完成”文字绕过字段检查。

## 短片经验

每次立项、接续、改版和批量制作都执行[项目规则](../../AGENTS.md)里的视频流程。由本轮 Agent 主动查找和更新[经验库](film-library/index.html)。

| 时机 | 记录与核验 |
|---|---|
| 开工前 | 用 `film reuse` 查风格、环节、具体难点和失败条件，记录采用的编号或缺口。新分镜看 `film plan` 生成的 `reuse.md` |
| 暂无适用经验 | 自行设计小试验或检索外部技术资料，记录出处、日期和适用条件，在本批次用可用素材验证 |
| 制作中 | 当轮留下前后对照和实际配置，按[归档方法](film-library/README.md)用 `film learn` 入库。已有做法补复用结果，缺分类时 Agent 自行增补 |
| 每次出片 | 回读交付文件，记录用户指定镜头、接点和各版本的检查结果。新增或修正经验，注明沿用编号，重建和校验经验库。同步交接、清单与索引 |

共用水印等跨批次可复用素材存放于 [assets](../assets/)，原始输入、对照和输出回执留在各自批次。

## 课件视频的结构化流程

课件视频不走普通短片的“文案直接排画面”路径。先把原稿拆成连续的 `groups`，再生成章节、要点、页面、逐句 `shots` 和音频时间线。PPT 与视频共用 `lecture_plan.json`，页面要点、配图、数字人和翻页都绑定到句子编号或实际音频时间。

标准方法见[课件视频制作方法](课件视频制作方法.md)，自有脚本为 `scripts/lecture_plan.py`，模板为 `workspace/templates/lecture/lecture_plan.json`。排版前运行：

```sh
python3 scripts/lecture_plan_check.py <批次>/docs/pm-course/lecture_plan.json
```

通过结构校验后才进入 PPT 排版、音频驱动片段生成和视频合成。BeeFlow 自己保存脚本和计划，不依赖 BeeMedia 运行时。

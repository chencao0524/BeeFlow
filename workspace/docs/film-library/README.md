# BeeFlow 短片制作经验库

[逐帧技术审片](frame-media-review/SKILL.md)覆盖选材、运动试片、封面、成片与返修回验。用 `./beeflow film inspect --help` 查看本地命令。

[免费配乐、音效与音色来源](音频来源.md) · [素材来源与署名表](../../templates/film/素材来源与署名.md)

## 先看效果，再查做法

[视频生产架构与许可](../视频生产架构.md) · [HyperFrames 工程](showcase.html?g=视频模板&f=HyperFrames) · [Remotion 预览](showcase.html#local-remotion-player) · [Blender 纸艺](showcase.html#tool-blender-cycles) · [合成与回读](showcase.html#post-ffmpeg)

[素材橱窗](showcase.html)和[案例页](index.html)使用同一份记录。在电脑上直接用浏览器打开，不需要服务器。先按题材、色调、问题或编号搜索。可按[动效](showcase.html?g=动效)、[工具](showcase.html?g=Skill%20与工具)和[视频模板](showcase.html?g=视频模板)切换，或在配音、配乐中点试听。点一张卡看实帧、可用范围和相关案例。支持浏览器内暂存选项和复制编号。无痕模式或移动 HTML 文件后暂存可能丢失，正式选用写回计划。

[PPT 模板](showcase.html?g=PPT%20模板)可按[课件成稿](showcase.html?g=PPT%20模板&f=课件成稿)、「多彩精选」「媒介课」「原生 PPTX」「HTML 版式」「插画风格」「杂志风」「瑞士风」筛选。HTML 版式仅提供纯文本，插画风格含说明与示例图。原生模板可在详情中下载，主题提供预览、主题文件与版式说明。记录中保留上游出处、许可及文件校验值。仅 PPT 模板类允许带指纹的本地 PPTX 链接，入库时另查宏、嵌入对象和外部关系。不要执行第三方版式说明中的脚本。《媒介与传播的关系》有三份 10 页的多彩课件和一份 [13 页原稿板书版](../../batches/20261229-multi-lecture-01/artifacts/delivery/pm粉笔板书/打开课件.html)，均含逐页备注及上游许可。复制后再编辑，保留入库原件。

[PPT Master](showcase.html?g=PPT%20模板&f=PPT%20Master) 收录 [88 份示例 PPTX](showcase.html?g=PPT%20模板&f=示例%20PPTX)，其中 [18 份可作授课参考](showcase.html?g=PPT%20模板&f=授课参考)。另有 8 套版式原型、24 份 SVG 图表与表格、14 份讲述方法、1 个品牌资料索引。在详情里按页预览或另存原件。课件附带的图片、品牌及音频另核。见[登记与使用说明](../../batches/20261229-multi-lecture-01/docs/PPT-Master素材登记.md)。

```sh
./beeflow film reuse --assets 透视
./beeflow film reuse --assets --category 动效 --usable
./beeflow film reuse --assets hf-wall --json
./beeflow film reuse --build
./beeflow film reuse --check
```

例如在本地计划、checks、shots 或归档 JSON 增加 `"library_ids": ["hf-wall","voice-qinghe-a"]`。用新编号保存开拍预检或生成故事卡时，同目录的「资源选用.md」列出指定编号和按题材推荐的可试项目。指定工具或模板优先。使用素材前按本次渠道复核授权和实际文件。程序不下载、运行外部模板或启动渲染。已停用的 MotionGit 不参与自动推荐，保留项仍可回看。

### 怎么登记

音频卡示例见 [月历声音与图像](../../batches/20261228-douyin-glam-01/artifacts/runs/calendar02/assets/catalog.json)。duration 填秒数，peaks 为实际解码后 68 个等长区间的峰值，按全片最大值归一到 0–100 的整数。署名证据通过 links 关联批次记录，正文要求另见 [AGENTS.md](../../../AGENTS.md#素材来源署名与发布核对)。

1. 画面经验照下面的 `film learn` 流程登记。新案例和方法随构建自动进入视觉风格和制作经验。已有方法的反馈用 uses。试片用 sample，成片用 movie。待验证案例不进默认橱窗。
2. 可单独试用的资源在批次保留文件和清单。按 [登记示例](resources/motion-study.json) 给 resources 新增一个 JSON 数组或指向批次 JSON 数组的 catalog。只编辑数据源，不手改生成后的 HTML。每项需要 id、title、group、state、ready、tags、desc、use、license 和至少一种预览（poster、audio 或 font）。还可有 video、gif、image、style、version、links、source、digests。路径相对 workspace，不写临时凭证或带参数的来源地址。
3. 同一个效果可用 also 进入多个分类。独立工具、模板或实片通过 tools 指向同库编号，自动建立反向链接。有多个版本时把试装版和新下载版分开记录。网页只按实际素材提供播放或试听。自制原理示意与原作者演示分别标注。
4. 执行上方 build 和 check。检查本地资源、编号、摘要和交叉引用，打开新增卡，桌面和窄窗各试一次。换文件时保留旧版本和对应证据。用 `python3 -m unittest discover -s tests -p test_film_assets.py` 验证基础操作。

从其他项目来时，读[跨项目交接与复用](handoff.md)。在来源项目操作 `film handoff`，只在 BeeFlow 维护这里的一个案例库。浏览页可筛来源项目，检索用 `film reuse --project 项目名`。入库前后都能用 `film reuse --check` 在本机核对含回执的证据。

[浏览作品和手法](index.html) · [共织山河第五剪](index.html?case=shanhe-05) · [第五剪复盘](../../batches/20261222-douyin-crab-01/docs/共织山河-第五剪复盘.md) · [共享 Skill](beeflow-film-reuse/SKILL.md) · [批次工作法](../短片创作与复用.md)

[配乐来源与试配](../配乐来源与试配.md) · [保留原声加配乐](index.html#bed-minus-narration) · [换画面时守住音乐落点](index.html#score-lock)

把同一条经验放在一个地方，从多个角度找到它。比如[翻身时如何握线](index.html#hold-through-turn)，从皮影、动作、手指、风筝、脱手都能查到。它只记录一次，相关实帧仍在原批次。将来拍实景风筝，可以借用“合指后靠手腕带动、留出可见线尾”，风向、弧垂和抓法要现场重定。

[第六剪 · 锦缎成桥](index.html#brocade-to-architecture)从绸缎的动作入手，另有[七项旧方法的实片反馈](cases/shanhe-06.json)。用[看片页](../../batches/20261222-douyin-crab-01/artifacts/runs/river-film-06/qa/看搭桥.html)切到同一帧对照旧版。

跨项目实例见[《借一点红》还春版](cases/baietan-ripple.json)。船上持扇的手借用了 Test 的[握持方向](index.html#party-grip-axis)与[衣袖遮挡](index.html#party-sleeve-hold)两条经验。原卡下可以查看本片的调整，针对食指和扇柄接触的新发现单独记在[握力变化](index.html#match-grip-pressure)。

[掩笑与花窗](index.html?case=courtyard-previz)用团扇比较首图、整段运动与额外尾图，用漆面屏风和门后的木棉比较不同材质与遮挡处理。[同步看片](../../batches/20261226-wechat-previz-01/artifacts/delivery/预演对照.html)可切换同一帧。复用时参考[三维预演与本地视频](../三维预演与本地视频.md)。单拍机关、屏风等微缩布景，可参照[花窗故事卡](../../batches/20261226-wechat-previz-01/docs/花窗故事卡.json)将媒介设为 `miniature`，避免把人物近景的递扇经验带到道具上。

## 每一层各做什么

| 要找什么 | 去哪里 | 下次怎样用 |
|---|---|---|
| 片子、分镜、提示词、试验、程序与质检 | 工作区的 batches，按批次、运行和版本保存 | 回看实际用片和失败对照，判断能否复用素材 |
| 可迁移的做法 | [cases](cases/) 下每个版本一份 JSON，各条经验有独立编号 | 按制作环节、风格和具体问题交叉查，同一张卡能属于多个风格 |
| 给人翻看的实帧与证据 | [离线浏览页](index.html) | 直接打开，按手法筛选。点图看原尺寸，左右方向键切换。保留原工作区相对路径 |
| 给 Agent 的使用入口 | [项目规则](../../../AGENTS.md) 和 [SKILL.md](beeflow-film-reuse/SKILL.md) | 从根目录进入项目时沿共同规则读取。没有改动个人技能目录 |
| 每个新项目的选择 | 新运行目录的 `reuse.md` 与批次交接 | 记录推荐原因，制作人再注明实际取舍。旧版计划和评审记录保持原样 |

**按问题检索。** 人可以说“这次换成陶瓷，保留纸影戏里手带线的感觉”。Agent 先查接触和转场，再把陶瓷质感当作新问题。新题材没有足够证据时，先试一张造型和一次动作。

```bash
./beeflow film reuse
./beeflow film reuse 皮影 牵线
./beeflow film reuse --style 刺绣 --stage 造型
./beeflow film reuse --case shanhe-05 --json
./beeflow film reuse --brief workspace/templates/film/brief.json
```

多词以空格分隔，取交集。指定编号如 `./beeflow film reuse hold-through-turn` 可直接读卡。检索和匹配在本地进行。新运行的 `film plan` 会自动给出建议，旧运行用 `reuse --brief` 只读查询。对于没有故事卡的项目，按问题、作品或风格查就够了。

## 怎样分到合适的类别

- **环节**只填主要解决的问题。叙事负责动机、因果与收尾，造型负责构图、光线和材料，动作负责支撑、接触、表演，转场负责相邻镜头，声音负责语气和节拍，交付负责局部返工、版本与验片。
- **风格**可以多选。先用现有词，碰到新的制作方法再增加。只有不预设题材、角色和材质的做法才单列为「通用」。一种新风格不需要复制模板、再建一个 Skill。
- **检索词**放在 `tags`，可以包括用户常说的“假”“飘”“手上没绳子”等现象。**推荐条件**单独放在 `media` 和 `cues`。前者可选，使用[现有媒介编号](../../templates/film/media.json)。后者是明确的短语，如“提线”“针脚”。“青绿”适合搜索，单凭它无法区别绣品和壁画。
- 计划通过媒介或镜头文字匹配，一镜每环节最多一条，合计最多三条。明确写到握扇、鱼眼等动作时，先找命中对应短语的经验。多条命中时，依次优先考虑媒介也相符、命中短语更多和用户认可的经验。只匹配媒介的经验用来补缺，同等条件优先保留用户认可的做法。
- 转场看出镜描述，声音看 `audio`，交付看可选的 `delivery`，通用经验只列一次。纯器乐和口播分别路由。关键词只能提示相关性，先按本次委托取舍。新经验不会改写提示词、锁定帧、旧计划或审核状态。
- 交付范围以本次委托和[项目规则](../../../AGENTS.md)为准。故事卡填「保留水印和题签」时推荐字标对齐和文化标识，填「有水印和无水印各一份」时才增加相应分版建议。按 `two-prints` 查原案例仍可读到完整制作记录。其他项目自行确定署名。

## 做到一半就能存

执行任务的 Agent 负责查找、补证据和分类。这个库在项目工作时更新，不会在后台监控目录。检索与归档命令都在本地执行。需要网上资料时，Agent 另行检索。

1. **先查相同问题。** 新片、续做、改版、单镜修复、批量任务都要查。查看原图、上次失败的条件和后续复用结果。把采用的编号、调整理由或缺口写进当前批次。没有可借鉴的经验就用自有素材做小试，或查技术资料和原始案例。记录来源网址、检索日期、可借用的做法和限制，在本项目本地验证。讨论和假设可先写批次草稿。
2. **有效果就保存。** 保存一张实帧、一段试拍或一份前后对照，写清这个变量怎么改、为何可用、何时失效。节省时间的结论须有同范围的前后耗时、试拍轮数或资源统计。只有猜测时写待验证。程序、种子、提示词、模型、运行配置和后期改动按实记录。保留失败版本，材料留在原批次。
3. **按证据归档。** 在本批次的运行目录下从[试验模板](../../templates/film/lesson.json)填写 `qa/lesson.json`。`sample` 指向实帧或试拍，出片时替换为 `movie`，两者选一个。`refs`、`proof`、`image` 均为批次内相对路径。可复用的品牌素材统一放在 `workspace/assets/`，用 `assets` 按标题和相对该目录的文件路径列出。素材授权范围留在批次，账号凭据、个人信息及临时签名链接不写入经验卡。
4. **检验分类与落库。** 由 Agent 在项目根目录运行下列命令。批次 ID 和运行 ID 取自当前任务。新证据用新编号。`--dry-run` 检查归类和文件，不写入。第二条会计算 SHA-256、补批次与日期、验证证据、写入 `cases` 并更新离线页面。案例和手法分别使用稳定、唯一的小写字母数字短横线编号。重复编号不会覆盖原件。

   `learn` 与 `handoff` 共用查重逻辑，逐条对照库中记录和本次已检查的手法。规范化后同题名、同做法或近乎照搬的步骤会被拦下。仅有标签或话题相近时，列出最多三条供比对。旧法用于新镜头时把效果、调整或反例写入 `uses`。独立方法需写清条件和做法的区别。

```bash
./beeflow film learn "$batch_id" "artifacts/runs/$run_id/qa/lesson.json" --dry-run
./beeflow film learn "$batch_id" "artifacts/runs/$run_id/qa/lesson.json"
```

以[本次角标归档输入](../../batches/20261222-douyin-crab-01/artifacts/runs/river-watermark-01/qa/lesson.json)为例。前期查到 `two-prints` 和 `repair-range`，仍需验证中文的高度。对照四档位置，完成缩放和明暗复核。输入只给出“水印、角标、双语标”等问题词，命令归到「交付 / 品牌角标」，生成[正式记录](cases/beemedia-v2.json)和[可查的经验](index.html#bilingual-alignment)。

- **怎样自动归类。** 精确匹配已复核卡片的标签，至少两个相同词，或同媒介加一个相同词。按相同词数量和媒介排序。只在最高分候选分类一致时填写缺少的 `stage` 和 `styles`。遇到新风格、歧义或只有通用经验，执行 Agent 依据实帧给出分类。新风格随入库自动出现在筛选器。试拍方向用 `cues` 标注，避免仅凭泛词决定镜头。
- **怎样避免重复。** 旧方法在新片里的结果写进 `uses`，按手法编号记录 `outcome`（沿用、调整、不适用）、`note`（适用的前提与结果）、`proof`（本批次证据）。见[第五剪的两次复用](cases/shanhe-05.json)。原卡保留编号，后续依据会显示在详情页和编号检索里，分镜建议带上最近两条结果。只有复用反馈时可省去 `cards`，以实帧为 `sample`，或另补 `poster`。同条件下没有新增结论，在交接记下沿用编号就够了。
- **什么算验证。** 「用户认可」只记录用户明确肯定的范围。「选用发布」只说明选用情况。「制作复核」需要本机复核依据。三者都不能推出传播效果。未指定状态时为「待验证」，不进入页面和默认推荐。检索待验证卡可加 `--trials`。转为已复核时更新实际依据和批次交接。旧内容与新证据冲突时，写清各自条件和变更原因。

## 每次出片后

从最终交付文件看关键动作与接点，回查用户点名的时间和多版本差异。对照选用的方法记结果。对新做法及时入库。更新批次交接、作品清单和工作区索引。旧项目的品牌、素材、配乐和发布许可不会自动转给下一部。

```bash
./beeflow film reuse --build
./beeflow film reuse --check
```

[完整案例模板](../../templates/film/experience.json)和[第五剪](cases/shanhe-05.json)适合整理一整部片。修改既有 JSON 或[页面模板](viewer.html.in)后用 `--build` 重建离线页。`--check` 只读核对字段、重号、复用关系、引用文件非空、各案例主证据 SHA-256 和页面同步。再拿相近和不同的题材各试一次，确认有用的方法能查到，旧片特有的处理不会进入新片指令。

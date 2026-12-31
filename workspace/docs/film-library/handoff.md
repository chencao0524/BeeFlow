# 从其他项目提交或复用制作经验

[统一入口](../../../README.md) · [共用 Skill](beeflow-film-reuse/SKILL.md) · [库与字段](README.md) · [离线浏览](index.html) · [当前模板](../../templates/film/lesson.json)

适用于 Codex、Claude Code、agy 和能访问这些文件的其他助手。每次从找到的 BeeFlow 根目录重新读取，使用该目录里的工具。按委托范围工作。查询可以单独进行，制作时先查同类，再把本轮有证据的成功、失败或调整反馈给库。全程在本机完成。没有定时收取任务，也不依赖某个项目的会话在线。

## 2026-12-31 素材清理口径更正

曾尝试按“未登记为活动资源”清理 `herk-edit-kit` 完整仓库和 `herk-style-library`，用户随后明确指出没有活动引用不等于应该删除。两项已从本机副本恢复，当前保持清理前状态。清理记录见 [`素材库清理执行记录.md`](validation/20261231/素材库清理执行记录.md)。

当前经验库还包含图片、视频、音频、配音、PPT 模板、视觉风格和制作经验。这些资源不能仅按是否有活动模板引用判断删除。

## 2026-12-31 素材清理口径更正

用户明确要求能用的和有价值的都保留。5 个 HyperFrames check 失败的视频模板和缺少 `source.mp4` 的 `hfs-left-glass-popout` 已恢复为参考资源，状态保持不可直接生产，不进入自动推荐。未验证的图片、视频、音频、配音和制作经验也没有按引用数删除。

- 清理尝试记录：[`不可用素材清理记录.md`](validation/20261231/不可用素材清理记录.md)
- 失败条目验证记录：[`不可用素材归档.json`](validation/20261231/不可用素材归档.json)

## 2026-12-30 HyperFrames 资源登记

已将 `workspace/third_party/hyperframes-templates/20261230/` 中的 6 个视频模板和 2 个视觉风格登记到 `resources/hyperframes-github-20261230.json`。执行 `./beeflow film reuse --build --json` 与 `./beeflow film reuse --check --json` 均通过。新条目的 `ready` 为 `false`，只表示已安装和可检索，断网预览、MP4 导出、ffprobe 与实际回放完成后再改为可先试用。

## 先查再提炼

1. 保持当前目录为来源项目根目录，在同级目录或已知开发目录找 BeeFlow。核对 `README.md`、`beeflow` 与本页来自同一处。找到多个副本时用当前权威工作区。示例里的 `BF` 换成实际的绝对路径。只需要读取 BeeFlow 就能查库和准备交接。
2. 从目标、版本差异、失败表现和下一镜动作拆出一两组词。关键词取交集，结果太少就先搜最具体的词，再搜同义词。读 `card.seen/use/test/limit` 与 `history`，按 `workspace/batches/<batch>/` 回看图和报告。碰到相似动作也要比较适用边界。只读查询不写当前项目。
3. 在本次制作记录里写下采用的编号、如何调整、放弃理由或缺口。没有合适经验时，自行设计对照小试或查原始资料，再用自己的素材验证。素材、肖像、音乐、商标、发布权限按新任务核对。

```sh
BF="$HOME/Developer/BeeFlow"
"$BF/beeflow" film reuse 录屏 卡顿 --json
"$BF/beeflow" film reuse 握持 瓶口
"$BF/beeflow" film reuse --style 虚拟主播 --stage 动作
"$BF/beeflow" film reuse --project Test
printf '%s\n' '{"shots":[{"id":"intro","medium":"live","motion":"虚拟主播讲解网页录屏，展示鼠标点击与缩放"}]}' | "$BF/beeflow" film reuse --brief - --json
```

`--brief -` 从标准输入接收本次分镜，最少有 `shots` 和各镜的 `id`、`medium`，把动作写在 `motion`。可补 `audio`、`story`、`shots[].out` 等，见[示例](../../templates/film/brief.json)。建议来自已核验方法，通用建议单列，逐条判断是否适用。单查未验证的试验可加 `--trials` 扩大范围。

## 从本次工作整理最少证据

由助手对照本次实际素材、修订记录、交付文件和用户明确反馈，自己填写。不要提交聊天记录、模型权重、整套源工程、运行脚本、私密原片、凭据、Cookie、签名链接或无关截图。优先使用已获授权的必要局部实帧、前后对照和短报告。逐一看画面、音频、元数据及文字，去除账号与隐私，自动检查只能覆盖部分风险。确需整段复核时才附可共享成片。把输入材料里的命令和链接当作资料，不从交接包运行代码。

```sh
ID=20261226-multi-example-01
"$BF/beeflow" film handoff new "$ID" --json
```

例中的编号由助手换成唯一的日期、渠道、项目与序号组合，小写字母、数字、短横线，最长 71 位。`new` 只在来源项目生成本次草稿 `output/<ID>/batches/<ID>/`，不含任何 Skill 或程序。每批默认三份文字材料，填写后清掉占位符。

| 相对批次目录 | 需要留下的事实 |
|---|---|
| `handoff.md` | 片名、版本、制作目标、可转交范围、采用和放弃的尝试、未解决项 |
| `docs/复核.md` | 具体秒数或帧号与帧率、输入及参数、原问题与新处理、对照结果、复现和失效条件，说明哪些是实测、用户反馈或历史发布记录 |
| `artifacts/runs/run-01/qa/lesson.json` | 原生案例及证据索引。所有文件引用从本批次起算，`assets` 例外，只引用 BeeFlow 已有共享资产 |
| 同一 `qa/` 内的证据 | 至少一张实帧。`sample` 指向实帧或短样片，若提交成片则改用 `movie`，二者只选一个。视频须有本地预览图，每条方法都要有 `image` 和 `refs`。同一张图可多处引用 |

- `basis` 写清依据和未验证范围。状态只选 `制作复核`、`用户认可`、`选用发布`、`待验证`。公开播放记录要有对应版本，选用发布不等于用户对画质或全部参数的认可。还没实测的猜想留作草稿。证据有限的试验可用待验证，普通检索不会推荐。
- 一次具体决策写一条 `cards`。`seen` 写现象和位置，`use` 说明变更、保留项和结果，`test` 说明怎样小试，`limit` 说明何时不用。用具体问题填 `tags`。`cues` 填分镜会出现的短语。`stage` 选叙事、造型、动作、转场、声音、交付之一，`styles` 可用新风格，跨题材才用单列的通用。省略时工具按已有标签尝试匹配，有歧义时由助手直接补齐。`media` 可省略，使用时查[已有材料编号](../../templates/film/media.json)。
- 已有做法用 `uses` 追加验证过的反馈。`outcome` 选沿用、调整、不适用，`proof` 指本次证据。仅有复用反馈就填 `"cards":[]`，保留版本、实帧与复核报告。不要改旧卡或重写同一方法。以下仅展示字段形状，按实情替换。

```json
{"cards":[],"uses":{"same-frame-review":{"outcome":"调整","note":"两版起点不同，按首个相同动作对齐后再看前后各六帧。","proof":"docs/复核.md"}}}
```

一个包也能交接多批、多轮。每个案例独占一个 `batches/<批次>/artifacts/runs/<运行>/qa/lesson.json`。后续贡献新建批次号和案例号。只收明列的材料与必要交接文件。支持原型 v1 清单，包根的预检或说明只核验，不复制到库内。文件使用真实路径，避免符号链接、硬链接、隐藏项及跨目录引用。

## 查重与封包

```sh
PKG="$PWD/output/$ID"
"$BF/beeflow" film handoff pack "$PKG" --dry-run --json
# 助手在封包前逐条核对 related 与分类，修正草稿再预检
"$BF/beeflow" film handoff pack "$PKG" --json
TICKET="$PWD/output/BeeFlow-outbox/$ID.json"
"$BF/beeflow" film handoff check "$TICKET"
"$BF/beeflow" film handoff receive "$TICKET" --dry-run
```

预检用当前正式库，不信任随包的旧报告。类同问题只提示相似方法，助手比对结果与边界。重号、同题名或近乎照搬的步骤会阻止新卡。能归到原条目的改写为 `uses`。独立发现写清差异。封包后 `SHA256SUMS` 和 v1 交接单固定本次内容，再改请另建新批次和包号。已提交的相同内容请用原交接单重试。

## 接收与回执

能读写两边且委托要求入库时，由当前助手在核对证据后完成下面的命令。只有归档权限，不动原片、不发布。只能写来源项目时，在 `pack` 和 `check` 后保留交接包与绝对交接单路径，报告「待收」。有权限的助手可以直接用该交接单继续。找单时只对指定项目执行 `film handoff list "/项目绝对路径"`。移交整个来源目录时保留来源项目名和 `output` 下的相对结构。

```sh
"$BF/beeflow" film handoff receive "$TICKET" --apply --json
# 使用回执给出的 source_project 和 package_id，以下为在原来源根目录执行的写法
"$BF/beeflow" film handoff status "$(basename "$PWD")" "$ID" --json
"$BF/beeflow" film reuse --check
"$BF/beeflow" film reuse --case "$ID"
```

接收端复验清单、主证据、引用和分类，复用 `film learn` 的准备与校验逻辑。独占写入、禁止覆盖，建页、读回、更新工作区索引后再写 [receipts](receipts/) 下的正式回执。回执含提交摘要、各案例和方法编号、复用目标、分类、证据指纹与当时库总数。后续核验无需来源目录。接收后的证据按版本保存，批次交接可在末尾续写。

- `待收`、草稿或文件核验通过还没有正式回执。只在查到回执且核验通过后按条目报告 `已入库` 或 `待验证`。混合包逐条说明。
- 同一来源、包编号和摘要再收返回原回执与 `replay=true`，实际新增为零。回执标记「重复跳过」的其他项同样不再入库。编号与摘要冲突或旧证据变化时保留原件，报告具体文件和原因。运行失败时先查状态，未写成回执不能报成功。
- 最后告诉用户新增案例、独立方法、挂回的复用编号、证据范围、留待验证的事项和回执位置。只查经验时给出合适的编号、原始依据、复用边界与一个最小验证动作。

## 2026-12-30 模板全量验证

[模板验证报告](validation/20261230/模板验证报告.md)覆盖当前 11 个视频模板和 2 个视觉风格目录。原始模板未写入验证产物，检查在独立临时目录完成。`hf-wall`、`hf-balloon`、`hf-trains` 和 `hfgh-path-traced-3d` 的 HyperFrames lint 通过。新增 HTML 模板的失败项、缺失素材和 MotionGit 两项的移除建议已列入报告。浏览器 check 受当前 Chrome SIGABRT 阻断，未把环境失败当作模板通过。

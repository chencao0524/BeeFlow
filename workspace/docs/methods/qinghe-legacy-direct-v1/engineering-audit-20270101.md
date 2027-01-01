# 青禾旧法工程逐项核对

本审计以 `20261227-qinghe-shorts-09` 的 category-02 和 category-03 为旧版实证，以 BeeFlow 当前 `qinghe-legacy-direct-v1` 入口和 20261231 永乐大钟 v2 为当前实现对照。它只记录已看到的工程证据，不把方法名当成执行证据。

## 结论

旧版的质量差异来自一条完整的“脚本决定画面、工程按镜头执行、成片按段复核”链。当前包已经吸收了叙事优先、独立封面、场景避让和整句音频驱动原则，但此前仍有四处落差。

1. 旧版有逐镜 `plan.json` 和逐段 `host-board.json`。当前直出入口原先主要依赖 `LEGACY_PLANS`、固定镜头编号和两个固定坐标。入口现已支持 `host_scene_plan.json`，没有计划时会在清单中写 `compatibility-fallback`。
2. 旧版窗口几何包含中心、宽、高和圆角，且每段有裁切与人工调整说明。当前永乐 v2 只有两段出镜，宽度约 230～240，属于一次样片的局部方案，不能当成旧版默认尺寸。
3. 旧版 `approved.json` 与 `same_talk.py` 保存了 `shift`、分句偏移、干声峰值对照时刻、`jaw_lip`、置信度、源片哈希和裁剪片哈希。当前方法已把这些列为回执要求，但已有 v2 复核仍需逐段补齐表演回执才能达到同等证据强度。
4. 旧版封面由无字主视觉底片和 `jacket.py/jacket02.py` 两层组成。它可以有圆角主视觉卡片，但那是海报版式。当前 v2 的封面采用柔边人物融合，风格成立，却还没有完全复刻旧版的 `hero_rect`、三比例独立排版和来源回执链。

5. 旧版还有一组容易被忽略的交付和试片回执。`pilot.json` 记录首帧、1 秒、2 秒、近 5 秒和独听前 5 秒，`造型与配乐.md` 记录造型、禁用物件、配乐、拟音和电平差，`release.py` 重新核对三比例封面、字幕、双平台文案和整包哈希。当前方法已经把这些列入必需回执，但旧批次之外的新片仍需实际生成它们。
6. 旧版的 `continuity.py`、`camera_gate.py` 和 `closure_v2.py` 把模型输入、解码、闭唇候选和全脸复核分开保存。当前方法已经要求这些字段，不能用一个 worker receipt 替代完整表演回执。

## 旧工程证据

| 能力 | 旧入口与证据 | 对当前实现的要求 |
| --- | --- | --- |
| 逐镜脚本 | `source/plan.json`，每项有 `inF/outF/seed/prompt/size/head/tail/role` | 先保存 `shot_plan.json`，再提交 TTS、数字人和渲染 |
| 出镜布局 | `docs/category02/host-board.json` 30 段，位置示例 `[790,442,370,448,73]`、`[297,884,442,551,79]` | 每段保存帧区间、窗口几何、圆角、裁切锚点、避让区和下一镜接法 |
| 场景重排 | `source/positions.json` 与 `screen.py` 的 `host_slot()` | 主画面先给关键物件、标题和字幕留空间，出镜不是后贴覆盖 |
| 数字人生成 | `whole.py` 的 `job.json`，绑定 portrait、voice、excerpt、尺寸、帧数和模型哈希 | 每段生成任务必须可复现，输入和输出都写 SHA-256 |
| 口型复核 | `approved.json`、`same_talk.py`、`qa/check/*` | 保存 `frame_shift`、分句偏移、选中时刻、唇颚指标、置信度和观察说明 |
| 信息图渲染 | `studio.py`、`live.py`，按帧绘制卡片、图标、线条、动效和品牌层 | 不能用静态卡片代替旧版逐帧画面动作 |
| 封面底片 | `cover1.json`、`cover4.json`、`cover7.json`，每条有独立人物和主题物件提示 | 当集人物定妆、主题物件和情绪必须进入无字底片计划 |
| 封面排版 | `jacket.py`、`jacket02.py`，分别输出 9:16、3:4、4:3，并写 `hero_rect`、源哈希和输出哈希 | 封面要有 `cover_plan`，图片存在不能代替排版回执 |
| 母版封装 | `master.py`，检查帧率、画幅、音频、响度、解码和 SHA | 继续保留 ffprobe、xerror、实际回放和最终指纹 |

## 当前包已经补上的内容

- `method.json` 已登记到 `catalog.json`，方法检查可通过。
- `host_scene_plan.json` 模板已加入 `workspace/templates/film/`。
- `render_qinghe_legacy_direct.py` 支持读取逐段计划，实际清单会记录 `host_layout_mode`。
- 旧版圆角海报主视觉与播放器式数字人窗体的边界已写入封面规则。
- 出镜回执与封面回执的字段已写进方法包硬门禁。

## 仍需要在正式新片中验证的项目

- 真实新片是否使用了非兼容模式的 `host_scene_plan.json`。
- 每个数字人段是否生成了完整 `performance_receipt.json`，并完成静音看、独听、原速合看。
- 封面是否由无字底片和三比例独立排版生成，且保存 `cover_plan` 与裁切证据。
- Agent 的逐镜 `agent_decision.json` 是否真正驱动当前渲染入口，而不是只写入批次供查看。
- 每条新片是否使用不同的模板结构、人物造型、配色、音乐和封面主题物件，而不是只替换颜色。
- 是否生成并通过 `pilot.json`、`mix_report.json` 和 `release_manifest.json`。
- 是否保留数字人 job 的 seed、padding、模型哈希、解码哈希和闭唇复核事件。

在这些项目完成前，当前包可用于旧片复盘和小样试制，不能把任意固定卡片渲染结果宣称为“完整复刻旧版青禾方法”。

## 终检后仍保留的实现边界

- `render_qinghe_legacy_direct.py` 已能读取 `host_scene_plan.json`，但它的 `visual()` 和 `LEGACY_PLANS` 仍包含示例片的确定性画面。`agent_decision.json` 还没有成为所有画面内容的唯一输入。
- `qinghe_legacy_gate.py` 已经把 editorial、cast、pilot、mix、release 和表演回执纳入硬门禁。除封面和表演回执工具外，这些回执目前以模板加旧工程证据为主，尚未统一成一个自动生成器。
- 旧工程中每条片独有的 `coatlook.py`、`parrotlook.py`、`edgelook.py`、`glowlook.py` 等主题绘制脚本属于运行时实例，不需要原样并入方法包。它们保留在历史批次作为案例证据即可。方法包应沉淀的是 `shot_plan` 字段、场景渲染接口、素材登记、时间线、出镜安全区和验收回执，而不是把每个选题的画面代码做成固定模板。
- 当前永乐大钟 v2 的 `performance_receipt.json` 仍为 `pending_agent_review`。这表示方法包门禁已生效，当前成片还有逐段听看工作，不能用机器回执替代。

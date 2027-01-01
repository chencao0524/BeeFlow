
> v1.2 基线声明：本方法以 `workspace/batches/20261227-qinghe-shorts-09` 为唯一旧版实证来源。该批次只读，复刻清单与哈希见 `workspace/batches/20270101-qinghe-legacy-replica-01/file-inventory.json`。

# 青禾旧法独立直出

## 适用范围

用户明确要求沿用历史青禾成片方法，或当前通用流水线的模板驱动、数字人节奏和品牌层无法达到已验收青禾成片的质量时使用。该方法建立新运行目录，不覆盖原有运行和交付。

## 固定顺序

1. 先完成完整旁白和分段时间，再为每句设计画面。
2. 每条选择独立的色盘、图形结构、青禾形象和出镜节点。
3. 真实消费品牌层，片内保留蜂羽映境与青禾双水印。
4. 数字人只在有叙事作用的完整句段出镜，其他段落让信息图独立讲清楚。出镜可以发生在中段，时点、台词、动作和下一镜接法由逐镜脚本决定。
5. 每句字幕按可用宽度缩放，标题和数字人窗体不得互相遮挡。先按场景 `avoid_regions` 重排主画面，再决定人像位置，不能把人像固定贴在成片上。每个出镜段同时记录窗口宽高、圆角、裁切锚点和布局变体。
6. 按实际渲染帧数计算总时长。每条从已登记曲库选择独立 cue 和拟音，记录剪点、交叉淡入和干声与音乐的电平差，旁白与低音量模板音乐最终只混入一次，输出 48kHz AAC stereo。
7. 逐帧抽查开头、中段、转折、数字人段和结尾，单独听旁白，再原速合看。数字人段要按完整音频逐句核对口型、眼神、手势、进出场和遮挡，并保存每段的源片哈希、音频哈希、帧偏移、分句偏移、选中时刻和表演说明。
8. 封面独立于正片生成。先生成当集无字 1:1 主视觉，再由封面排版器分别输出 9:16、3:4、4:3。允许有明确设计意图的圆角主视觉卡片，不能把播放器控件、视频窗体或正片截帧直接当海报。
9. 首帧和独立封面分别留证。`pilot.json.first_frame` 必须来自最终正片第 0 帧，`cover_plan.json` 必须来自独立海报排版，并写入 `first_frame_vs_cover.json` 说明两者关系。默认不相同，不能用封面代替正片开场，也不能用正片首帧代替发布封面。

## 旧版工程的两个确定性输入

旧版的 `plan.json` 先为每个镜头写出 `inF/outF/seed/prompt/size/head/tail/role`，`host-board.json` 再为每个出镜段写出 `inF/outF/purpose/lines/position/next/adjustment`。新运行必须保存等价的 `shot_plan.json` 和 `host_scene_plan.json`，再进入渲染。只有旁白分段而没有这两份计划，不能复用旧版直出法。

封面必须有 `cover_plan.json` 或等价清单，记录底片提示或来源、人物定妆、主题物件、三种比例的 `hero_rect`、标题字段、色盘、品牌层、源文件哈希和输出哈希。图片存在而没有排版回执时，状态保持待验。

## 旧版还要求的运行回执

- `editorial.json`。保存陌生观众能否听懂、具体价值、事实边界、可能误解、收尾和分享理由。它和脚本一起进入 Agent 决定，不能只留标题。
- `cast_sheet` 或等价造型表。保存每条片的服装、发型、饰品、视线、道具、主题物件和禁用物件。需要核对数字人片段、封面底片和正片连续性，耳塞、耳罩、头戴麦和错误水印出现时直接退回。
- `pilot.json`。保存首帧、1 秒、2 秒、近 5 秒静音画面、独听前 5 秒、首个线索时间、音画说明和这些文件的哈希。没有 pilot 不能扩拍。
- `mix_report.json`。保存旁白、音乐、拟音的输入哈希、每段 cue、交叉淡入、干声与音乐电平差、尾音和最终混音哈希。旁白只能进入最终音轨一次。
- `release_manifest.json`。保存成片、9:16/3:4/4:3 封面、SRT、抖音标题描述话题置顶评论、视频号文案、来源署名、AI 声明待办和所有输出哈希。交付目录不能只放 mp4。

对应模板位于 `workspace/templates/film/qinghe-*.json`。模板只提供结构，内容必须由当前视频实际生成并回填，空值不能通过门禁。

## 数字人复现与逐字回看

每个数字人 job 还要保留 `seed`、`size`、`head`、`tail`、`latent_dims`、模型和 transformer 哈希、portrait/voice/excerpt 哈希、解码哈希和实际帧数。口型回执要能回到干声峰值对照时刻和闭唇事件。`closure_v2.py` 的坐标只能生成候选，最终必须按耳朵听、全脸看和原速合看确认，不能由嘴部坐标自动判定通过。

BeeFlow 自带的确定性回执工具是：

```bash
python3 scripts/qinghe_cover_manifest.py \
  --source <无字主视觉> \
  --output-dir <三种比例封面目录> \
  --title <标题层> --palette <色盘> \
  --hero-rect 9x16=x,y,w,h \
  --hero-rect 3x4=x,y,w,h \
  --hero-rect 4x3=x,y,w,h \
  --output <批次>/docs/videos/<video>/cover_plan.json
```

数字人片段完成后运行 `scripts/qinghe_performance_receipt.py` 生成逐段回执。它会绑定 worker 的输出哈希和 portrait 哈希，并把未完成的表演复核明确标为 `pending_agent_review`。只有 Agent 补齐帧偏移、分句偏移、选中时刻、唇颚指标、置信度和观察说明后，回执才能改成 `approved`。

## 运行示例

```bash
PY="$HOME/Developer/BeeModel/var/environments/media-gen-legacy/video/ltx-2-mlx/.venv/bin/python"
"$PY" scripts/qinghe_legacy/native_render.py --runtime <runtime> --story-file <story.json> --k 1 --topic-module <topic>look --mode check
"$PY" scripts/qinghe_legacy/native_render.py --runtime <runtime> --story-file <story.json> --k 2 --topic-module <topic>look --mode check
```

正式新片要先完成逐段计划和运行合同，再进入试拍：

```bash
python3 scripts/qinghe_legacy/native_render.py \
  --runtime workspace/batches/<batch>/artifacts/runs/<run> \
  --story-file workspace/batches/<batch>/docs/category02/scripts.json \
  --k 1 --topic-module <topic>look --mode review
```

`host_scene_plan.json` 仍是批次硬门禁和渲染回执输入，由批次工具绑定到 `agent_decision.json`。`native_render.py` 不会从历史批次自动补齐它。

这条入口不调用 `production_pipeline.py`、`render_qinghe_hot_rebuild_v3.py` 或 BeeMedia。旁白、数字人源片和模板音乐仍需要来自当前批次的已登记制品。

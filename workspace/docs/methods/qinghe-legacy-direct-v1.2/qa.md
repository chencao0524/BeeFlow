
> v1.2 基线声明：本方法以 `workspace/batches/20261227-qinghe-shorts-09` 为唯一旧版实证来源。该批次只读，复刻清单与哈希见 `workspace/batches/20270101-qinghe-legacy-replica-01/file-inventory.json`。

# 质量检查

## 必查项

- `pilot.json.first_frame` 必须能回到最终正片第 0 帧，且有帧号、时间和 SHA-256。
- `cover_plan.json` 必须有独立主视觉和 9:16、3:4、4:3 排版证据。
- `first_frame_vs_cover.json` 必须同时记录两者路径、哈希和关系，默认 `same_file=false`。
- 不得把海报、播放器控件或封面数字人卡片直接插入正片首帧。
- 只有用户明确要求封面帧即片头时，才允许 `same_file=true`，并附分镜和声画证据。

- 视觉上每句旁白都有对应画面推进，字幕没有被截断。
- 开场标题与数字人窗体分离，双品牌层完整。
- 每条视频的色盘、图形语言和数字人形象有明确差异。
- 视频流和旁白均可解码，输出为 1080×1920、24fps、48kHz AAC stereo。
- 数字人出镜位置、进入和退出节点与完整句段一致。
- 每个出镜段的实际人像矩形不与标题、主体证据、字幕、双品牌层和平台安全边距相交，检查结果引用 `placements.json` 和实际帧号。
- 每个出镜段都有 `host_scene_plan.json` 记录 `shot/start_frame/end_frame/job/position/size/radius/crop_anchor`。没有计划的结果必须标记为兼容回退，不得标记为旧法通过。
- 封面为独立海报构图。允许圆角主视觉卡片作为海报版式，不能出现播放器控件、视频窗体贴图或视频截帧痕迹。分别核对 9:16、3:4、4:3 的手机缩略图可读性，并核对 `cover_plan` 的来源哈希、`hero_rect` 和输出哈希。
- 每个数字人段都有表演回执，至少包含驱动音频哈希、源片哈希、`frame_shift`、分句偏移、选中对照时刻、唇颚指标、置信度和人工观察说明。
- 每条视频都有 `pilot.json`，包含首帧、1 秒、2 秒、近 5 秒、独听前 5 秒和首个线索时间。只要首屏、首句和第一个可见动作没有指向同一个问题，pilot 直接退回。
- 每条视频都有造型与声音回执，包含人物连续性、禁用物件、主题道具、配乐、拟音、分轨哈希和混音电平差。
- 每条视频都有 `release_manifest.json`，回读成片、三种比例封面、字幕和双平台发布材料的哈希、尺寸、时长与来源清单。
- 数字人 job 必须能从模型、portrait、voice、excerpt、seed、尺寸、padding 和解码哈希复现。缺少任一输入指纹时，生成结果只能标为待验。

## 硬门禁命令

```bash
python3 scripts/qinghe_legacy_gate.py \
  --host-plan <host_scene_plan.json> \
  --cover-plan <cover_plan.json> \
  --performance-receipt <performance_receipt.json> \
  --editorial <editorial.json> \
  --cast-sheet <cast_sheet.json> \
  --pilot <pilot.json> \
  --mix-report <mix_report.json> \
  --release-manifest <release_manifest.json>
```

命令返回非零时，状态保持 blocked。`pending_agent_review` 不能进入正式旧法通过。

在上述结构门禁之后，必须运行项目自己的最终文件门禁。它会再次回读全部回执，解析其指向的文件和 SHA-256，并用 `ffprobe` 检查最终 MP4 的真实视频流和音频流，不能只凭 JSON 字段通过：

```bash
./beeflow qinghe --runtime <runtime> --story-file <story.json> --k <k> \
  --method-profile qinghe-legacy-direct-v1.2 --mode final-check
```

`flow_check.py` 返回非零时，批次保持 blocked。`render_manifest`、`release_manifest`、封面、pilot、首帧或任何 SHA-256 不一致，都必须修复后重新检查。

正式渲染还要追加：

```bash
  --render-manifest <legacy_render_manifest.json> \
  --agent-decision <agent_decision.json>
```

门禁会比较两者的 SHA-256，防止渲染器使用旧决定文件。

v1.2 新运行还必须启用严格合同。它会检查逐镜 `shot_plan`、外部 TTS
回执、24fps 时间线、Agent 混音方案以及最终正片首帧和独立封面的关系：

```bash
python3 scripts/qinghe_legacy_gate.py --strict \
  --host-plan <host_scene_plan.json> \
  --cover-plan <cover_plan.json> \
  --performance-receipt <performance_receipt.json> \
  --editorial <editorial.json> --cast-sheet <cast_sheet.json> \
  --pilot <pilot.json> --mix-report <mix_report.json> \
  --release-manifest <release_manifest.json> \
  --render-manifest <render_manifest.json> \
  --agent-decision <agent_decision.json> \
  --shot-plan <shot_plan.json> --voice-receipt <voice_receipt.json> \
  --timeline <timeline1.json> --mix-plan <mix_plan.json> \
  --first-frame-vs-cover <first_frame_vs_cover.json>
```

旧版历史运行目录可以用 `--mode check` 做只读兼容检查。它缺少上述新
回执时必须保持 blocked，不能把历史制品补写成 v1.1 已通过。

## 口型边界

如果数字人源片没有独立音轨，成片只能确认其出镜位置和使用了同一段旁白作为驱动输入，不能仅凭嘴部运动把口型标记为通过。需要另行做逐句声画专项复核，或使用带音频的数字人源片重新封装。

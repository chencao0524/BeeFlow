# 青禾旧法独立直出

## 适用范围

用户明确要求沿用历史青禾成片方法，或当前通用流水线的模板驱动、数字人节奏和品牌层无法达到已验收青禾成片的质量时使用。该方法建立新运行目录，不覆盖原有运行和交付。

## 固定顺序

1. 先完成完整旁白和分段时间，再为每句设计画面。
2. 每条选择独立的色盘、图形结构、青禾形象和出镜节点。
3. 真实消费品牌层，片内保留蜂羽映境与青禾双水印。
4. 数字人只在有叙事作用的完整句段出镜，其他段落让信息图独立讲清楚。
5. 每句字幕按可用宽度缩放，标题和数字人窗体不得互相遮挡。
6. 按实际渲染帧数计算总时长，旁白与低音量模板音乐混音为 48kHz AAC stereo。
7. 逐帧抽查开头、中段、转折、数字人段和结尾，单独听旁白，再原速合看。

## 运行示例

```bash
PY="$HOME/Developer/BeeModel/var/environments/media-gen-legacy/video/ltx-2-mlx/.venv/bin/python"
"$PY" scripts/render_qinghe_legacy_direct.py <batch> --video video-01 --run-id qinghe-legacy-direct-<n>
"$PY" scripts/render_qinghe_legacy_direct.py <batch> --video video-02 --run-id qinghe-legacy-direct-<n>
```

这条入口不调用 `production_pipeline.py` 或 `render_qinghe_hot_rebuild_v3.py`。旁白、数字人源片和模板音乐仍需要来自当前批次的已登记制品。

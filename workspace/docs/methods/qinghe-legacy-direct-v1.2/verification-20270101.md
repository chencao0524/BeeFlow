# 青禾旧法 v1.2.0 验证记录

- `python3 scripts/method_registry.py check method qinghe-legacy-direct-v1.2` 通过。
- `python3 scripts/method_registry.py check profile qinghe-legacy-direct-v1.2` 通过。
- Qinghe 专项测试 8 项通过，全量测试 201 项通过。
- 旧批次 6,916 个文件完成哈希盘点，复制 692 个并逐个复核，引用 6,224 个。
- `category-02 / k=1 / box` 代表片证据完整，旧母版 ffprobe 通过，封面尺寸通过无 PIL 的 PNG 头读取。
- `native_render.py --mode check` 对旧运行目录通过基础文件检查，未导入或修改旧批次。
- `QINGHE_PROBE_IMPORT=1` 在沙箱明确阻断于缺少 `cv2`，原始输出见 `workspace/batches/20270101-qinghe-legacy-replica-01/host-import-probe.txt`。
- 旧目录执行严格新合同时会报告缺少 Agent 决策、逐镜计划、TTS 回执、出镜计划和混音方案。该差异被保留为历史版本证据，不伪造新合同回执。

当前沙箱缺少 `cv2`，因此没有声称原生绘制完成。宿主机验证命令：

```bash
QINGHE_PROBE_IMPORT=1 python3 scripts/qinghe_legacy/native_render.py \\
  --runtime <new-versioned-runtime> \\
  --story-file <story.json> --k <k> --topic-module <topic>look --mode check
```

通过导入探测后，才允许在新运行目录进入 pilot、render 和逐帧审片。旧批次和旧方法包不覆盖。

# BeeFlow iCloud 归档 worker

Codex 沙箱不能直接写入 macOS 的 iCloud Drive 文件提供者目录。BeeFlow 用一个宿主机 worker 接收工作区中的投递副本，再将它们归档到 iCloud。

## 启动

推荐用统一启动脚本，在宿主机终端执行并保持这个终端进程运行。它会同时启动 GPU 生成 worker 和 iCloud 归档 worker。

```sh
cd "$HOME/Developer/BeeFlow"
./scripts/start_host_workers.sh
```

统一脚本的日志位于 `workspace/.runtime/host-workers/`。它会防止同一 BeeFlow 目录重复启动，按 Ctrl-C 会同时停止两个 worker。

如果只需要 iCloud worker，也可以单独启动：

```sh
cd "$HOME/Developer/BeeFlow"
python3 scripts/icloud_archive_worker.py \
  --root "$PWD" \
  --poll 2
```

worker 默认监听：

```text
workspace/.runtime/icloud-outbox/
```

默认归档到：

```text
~/Library/Mobile Documents/com~apple~CloudDocs/BeeFlow归档/
```

## 投递制品

把制品的第二份复制到 outbox，并保留批次目录层级。比如：

```sh
batch="workspace/.runtime/icloud-outbox/20261230-multi-lecture-02/媒体与传播基础说课"
mkdir -p "$batch"
cp -p \
  "workspace/batches/20261230-multi-lecture-02/artifacts/delivery/媒体与传播基础说课/媒体与传播基础说课-粉笔板书-内容驱动19页-a2v-v2.mp4" \
  "$batch/"
```

worker 会把它放到：

```text
~/Library/Mobile Documents/com~apple~CloudDocs/BeeFlow归档/20261230-multi-lecture-02/媒体与传播基础说课/
```

worker 等待文件大小和修改时间稳定，使用临时文件完成复制，复制后核对 SHA-256，确认一致后才删除 outbox 副本。`workspace/batches/` 中的原始制品不会删除。

目标已经存在且 SHA-256 相同会去重并删除 outbox 副本。目标存在但 SHA-256 不同不会覆盖，投递文件会保留，并写入：

```text
workspace/.runtime/icloud-archive-worker/worker.log
```

`--keep-source` 可以保留 outbox 副本。`--once` 可处理当前队列后退出，适合临时验证。

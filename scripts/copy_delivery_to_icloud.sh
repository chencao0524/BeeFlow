#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
SRC="$ROOT/workspace/batches/20261230-multi-lecture-02/artifacts/delivery/媒体与传播基础说课/媒体与传播基础说课-粉笔板书-内容驱动19页-a2v-v2.mp4"
ICLOUD="$HOME/Library/Mobile Documents/com~apple~CloudDocs"
DEST="$ICLOUD/BeeFlow归档/20261230-multi-lecture-02/媒体与传播基础说课"
NAME=$(basename "$SRC")

if [ ! -f "$SRC" ]; then
  echo "源文件不存在: $SRC" >&2
  exit 1
fi
if [ ! -d "$ICLOUD" ]; then
  echo "iCloud Drive 目录不存在: $ICLOUD" >&2
  exit 1
fi

mkdir -p "$DEST"
cp -p "$SRC" "$DEST/$NAME"
shasum -a 256 "$SRC" > "$DEST/SHA256SUMS.txt"
if ! cmp -s "$SRC" "$DEST/$NAME"; then
  echo "复制校验失败: $DEST/$NAME" >&2
  exit 1
fi

echo "复制完成"
echo "目标: $DEST/$NAME"
echo "大小: $(stat -f '%z bytes' "$DEST/$NAME")"
echo "SHA-256: $(awk '{print $1}' "$DEST/SHA256SUMS.txt")"

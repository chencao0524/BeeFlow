#!/usr/bin/env bash
set -Eeuo pipefail

# Start both host-side workers from one terminal. Keep this process running.
# The actual GPU and iCloud workers write their own structured output to logs.

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
GPU_PYTHON="${BEEFLOW_LTX_PYTHON:-$HOME/Developer/BeeModel/var/environments/media-gen-legacy/video/ltx-2-mlx/.venv/bin/python}"
GPU_MODEL="${BEEFLOW_LTX_MODEL:-/Volumes/Model/models/ltx-2.5-mlx-q8-fixed}"
TTS_PYTHON="${BEEFLOW_PM_TTS_PYTHON:-$HOME/Developer/BeeModel/var/environments/media-gen-legacy/audio/tts2.venv/bin/python}"
TTS_MODEL="${BEEFLOW_PM_TTS_MODEL:-/Volumes/Model/models/hub/models--mlx-community--Qwen3-TTS-12Hz-1.7B-Base-8bit/snapshots/e7dd0585652209fa0d7783659aad4e8a324de11c}"
ICLOUD_ROOT="${BEEFLOW_ICLOUD_ROOT:-$HOME/Library/Mobile Documents/com~apple~CloudDocs}"
GPU_POLL="${BEEFLOW_GPU_WORKER_POLL:-1}"
TTS_POLL="${BEEFLOW_PM_TTS_WORKER_POLL:-1}"
ICLOUD_POLL="${BEEFLOW_ICLOUD_WORKER_POLL:-2}"
RUNTIME="$ROOT/workspace/.runtime/host-workers"
GPU_LOG="$RUNTIME/external-ltx-mlx.log"
TTS_LOG="$RUNTIME/external-tts-mlx.log"
ICLOUD_LOG="$RUNTIME/icloud-archive.log"
PID_FILE="$RUNTIME/pids"

if [[ ! -x "$GPU_PYTHON" ]]; then
  echo "找不到可执行的 GPU Python: $GPU_PYTHON" >&2
  echo "可用 BEEFLOW_LTX_PYTHON 覆盖路径" >&2
  exit 1
fi
if [[ ! -d "$GPU_MODEL" ]]; then
  echo "找不到 GPU 模型目录: $GPU_MODEL" >&2
  echo "可用 BEEFLOW_LTX_MODEL 覆盖路径" >&2
  exit 1
fi
if [[ ! -x "$TTS_PYTHON" ]]; then
  echo "找不到 PM TTS Python: $TTS_PYTHON" >&2
  echo "可用 BEEFLOW_PM_TTS_PYTHON 覆盖路径" >&2
  exit 1
fi
if [[ ! -d "$TTS_MODEL" ]]; then
  echo "找不到 PM TTS 模型目录: $TTS_MODEL" >&2
  echo "可用 BEEFLOW_PM_TTS_MODEL 覆盖路径" >&2
  exit 1
fi
if [[ ! -d "$ICLOUD_ROOT" ]]; then
  echo "找不到 iCloud Drive 目录: $ICLOUD_ROOT" >&2
  echo "可用 BEEFLOW_ICLOUD_ROOT 覆盖路径" >&2
  exit 1
fi

mkdir -p "$RUNTIME"

# Avoid starting a second pair from the same BeeFlow checkout.
LOCK="$RUNTIME/launcher.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  if [[ -f "$LOCK/pid" ]]; then
    old_pid=$(cat "$LOCK/pid" 2>/dev/null || true)
    if [[ "$old_pid" =~ ^[0-9]+$ ]] && kill -0 "$old_pid" 2>/dev/null; then
      echo "BeeFlow host workers 已在运行，launcher pid=$old_pid" >&2
      exit 1
    fi
  fi
  rm -rf "$LOCK"
  mkdir "$LOCK"
fi
printf '%s\n' "$$" > "$LOCK/pid"

GPU_PID=""
TTS_PID=""
ICLOUD_PID=""
STOPPING=0

stop_children() {
  local status=$?
  if [[ "$STOPPING" -eq 1 ]]; then
    return
  fi
  STOPPING=1
  trap - EXIT INT TERM
  for pid in "$GPU_PID" "$TTS_PID" "$ICLOUD_PID"; do
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill -TERM "$pid" 2>/dev/null || true
    fi
  done
  for pid in "$GPU_PID" "$TTS_PID" "$ICLOUD_PID"; do
    if [[ -n "$pid" ]]; then
      wait "$pid" 2>/dev/null || true
    fi
  done
  rm -f "$PID_FILE"
  rm -rf "$LOCK"
  exit "$status"
}

trap stop_children EXIT INT TERM

{
  printf 'launcher_pid=%s\n' "$$"
  printf 'root=%s\n' "$ROOT"
  printf 'gpu_python=%s\n' "$GPU_PYTHON"
  printf 'gpu_model=%s\n' "$GPU_MODEL"
  printf 'tts_python=%s\n' "$TTS_PYTHON"
  printf 'tts_model=%s\n' "$TTS_MODEL"
  printf 'icloud_root=%s\n' "$ICLOUD_ROOT"
  printf 'gpu_log=%s\n' "$GPU_LOG"
  printf 'tts_log=%s\n' "$TTS_LOG"
  printf 'icloud_log=%s\n' "$ICLOUD_LOG"
} | tee "$RUNTIME/launcher.env"

python3 "$ROOT/scripts/external_ltx_mlx_worker.py" \
  --root "$ROOT" \
  --python "$GPU_PYTHON" \
  --model "$GPU_MODEL" \
  --poll "$GPU_POLL" \
  >"$GPU_LOG" 2>&1 &
GPU_PID=$!

python3 "$ROOT/scripts/external_tts_mlx_worker.py" \
  --root "$ROOT" \
  --python "$TTS_PYTHON" \
  --model "$TTS_MODEL" \
  --poll "$TTS_POLL" \
  >"$TTS_LOG" 2>&1 &
TTS_PID=$!

python3 "$ROOT/scripts/icloud_archive_worker.py" \
  --root "$ROOT" \
  --icloud "$ICLOUD_ROOT" \
  --poll "$ICLOUD_POLL" \
  >"$ICLOUD_LOG" 2>&1 &
ICLOUD_PID=$!

printf 'gpu_pid=%s\ntts_pid=%s\nicloud_pid=%s\n' "$GPU_PID" "$TTS_PID" "$ICLOUD_PID" | tee "$PID_FILE"
echo "GPU、通用 TTS 和 iCloud worker 已启动，保持当前终端运行。"
echo "查看日志：tail -f '$GPU_LOG' '$TTS_LOG' '$ICLOUD_LOG'"
echo "按 Ctrl-C 会同时停止两个 worker。"

while :; do
  if ! kill -0 "$GPU_PID" 2>/dev/null; then
    wait "$GPU_PID" || gpu_status=$?
    gpu_status="${gpu_status:-0}"
    echo "GPU worker 已退出，status=$gpu_status" >&2
    exit "$gpu_status"
  fi
  if ! kill -0 "$TTS_PID" 2>/dev/null; then
    wait "$TTS_PID" || tts_status=$?
    tts_status="${tts_status:-0}"
    echo "PM TTS worker 已退出，status=$tts_status" >&2
    exit "$tts_status"
  fi
  if ! kill -0 "$ICLOUD_PID" 2>/dev/null; then
    wait "$ICLOUD_PID" || icloud_status=$?
    icloud_status="${icloud_status:-0}"
    echo "iCloud worker 已退出，status=$icloud_status" >&2
    exit "$icloud_status"
  fi
  sleep 1
done

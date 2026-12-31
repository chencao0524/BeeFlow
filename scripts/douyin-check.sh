#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
out=workspace/batches/20261222-douyin-access-01/artifacts
cli="$HOME/.local/bin/douyin-open-cli"
if [[ ! -x "$cli" ]]; then
  cli="$(command -v douyin-open-cli || true)"
  if [[ -z "$cli" ]]; then
    tmp="$(mktemp -d)"
    trap 'rm -f "$tmp/install.sh"; rmdir "$tmp" || true' EXIT
    curl -fsSL --proto '=https' --proto-redir '=https' --max-time 40 https://lf-aihub.douyinpic.com/obj/developer/douyin-open-cli/install.sh -o "$tmp/install.sh"
    sh "$tmp/install.sh"
    cli="$HOME/.local/bin/douyin-open-cli"
  fi
fi
"$cli" --version
echo '请在手机端核对账号和授权范围后扫码确认。不要转发登录信息。'
"$cli" auth login
python3 scripts/douyin-fields.py "$cli" "$out"

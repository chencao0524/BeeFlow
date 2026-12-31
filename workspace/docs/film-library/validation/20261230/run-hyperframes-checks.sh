#!/usr/bin/env bash
set -u

ROOT="${BEEFLOW_ROOT:-/Users/chencao/Developer/BeeFlow}"
HYPERFRAMES="${HYPERFRAMES_BIN:-/opt/homebrew/bin/hyperframes}"
OUT="${BEEFLOW_CHECK_OUT:-$ROOT/workspace/docs/film-library/validation/20261230/rerun-$(date +%Y%m%d-%H%M%S)}"
mkdir -p "$OUT"
export HYPERFRAMES_NO_TELEMETRY=1

checks=(
  'hfgh-nyt-chart|workspace/third_party/hyperframes-templates/20261230/localized/templates/frame-data-chart-nyt'
  'hfgh-decision-tree|workspace/third_party/hyperframes-templates/20261230/localized/templates/frame-decision-tree'
  'hfgh-glitch-title|workspace/third_party/hyperframes-templates/20261230/localized/templates/frame-glitch-title'
  'hfgh-vignelli|workspace/third_party/hyperframes-templates/20261230/localized/templates/frame-vignelli'
  'hfgh-electric-studio|workspace/third_party/hyperframes-templates/20261230/localized/templates/frame-electric-studio'
  'hf-wall|workspace/batches/20261228-multi-making-01/artifacts/runs/shot-lab-01/build/hf-v2/s2'
  'hf-balloon|workspace/batches/20261228-multi-making-01/artifacts/runs/shot-lab-01/build/hf-v1/s3'
  'hf-trains|workspace/batches/20261228-multi-making-01/artifacts/runs/shot-lab-01/build/hf-v1/s4'
)

printf 'id\texit\toutput\n' > "$OUT/summary.tsv"
for item in "${checks[@]}"; do
  id=${item%%|*}
  rel=${item#*|}
  dir="$ROOT/$rel"
  log="$OUT/$id.log"
  printf '\n[%s] %s\n' "$id" "$dir"
  if [[ ! -d "$dir" ]]; then
    printf 'missing directory\n' | tee "$log"
    printf '%s\t127\t%s\n' "$id" "$log" >> "$OUT/summary.tsv"
    continue
  fi
  set +e
  "$HYPERFRAMES" check "$dir" --no-browser-gpu --no-cache --json > "$log" 2>&1
  status=$?
  set -e
  printf 'exit=%s output=%s\n' "$status" "$log"
  printf '%s\t%s\t%s\n' "$id" "$status" "$log" >> "$OUT/summary.tsv"
done

printf '\nSummary\n'
cat "$OUT/summary.tsv"
printf '\nRaw output directory\n%s\n' "$OUT"

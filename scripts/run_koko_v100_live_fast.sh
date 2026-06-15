#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

AMAZON_SAMPLE_LIMIT="${KOKO_AMAZON_SAMPLE_LIMIT:-20}"
SUPPLIER_WORKERS="${KOKO_SUPPLIER_WORKERS:-6}"
SUPPLIER_CANDIDATE_LIMIT="${KOKO_SUPPLIER_CANDIDATE_LIMIT:-2}"
MAX_RUNTIME_SECONDS="${KOKO_MAX_RUNTIME_SECONDS:-120}"
IMAGE_FETCH_TIMEOUT="${KOKO_IMAGE_FETCH_TIMEOUT:-15}"

if [[ "${KOKO_SKIP_VISUAL_EVIDENCE:-0}" == "1" || "${KOKO_SKIP_VISUAL_EVIDENCE:-0}" == "true" ]]; then
  SKIP_VISUAL=(--skip-visual-evidence)
else
  SKIP_VISUAL=()
fi

python3 koko_v100_live_value_loop.py \
  --speed fast \
  --amazon-sample-limit "$AMAZON_SAMPLE_LIMIT" \
  --supplier-workers "$SUPPLIER_WORKERS" \
  --supplier-candidate-limit "$SUPPLIER_CANDIDATE_LIMIT" \
  --max-runtime-seconds "$MAX_RUNTIME_SECONDS" \
  --image-fetch-timeout "$IMAGE_FETCH_TIMEOUT" \
  "${SKIP_VISUAL[@]}" \
  "$@"

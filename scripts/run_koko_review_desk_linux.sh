#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PACKAGE_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON="${KOKO_PYTHON:-/home/frankie/.hermes/hermes-agent/.venv/bin/python}"

cd "${PACKAGE_DIR}"
exec "${PYTHON}" scripts/koko_review_desk.py --toolkit tk "$@"

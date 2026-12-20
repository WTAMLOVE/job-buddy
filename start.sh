#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
if [[ ! -x .venv/bin/python ]]; then
    echo "请先在项目根目录运行 uv venv 和 uv pip install --python .venv/bin/python -r server/requirements.txt" >&2
    exit 1
fi
exec .venv/bin/python server/main.py

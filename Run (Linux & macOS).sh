#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
    echo "Virtual environment not found."
    echo "Please run ./\"Install Photo Face Fixer (Linux & macOS).sh\" first."
    exit 1
fi

exec ".venv/bin/python" "app/face_fixer.py" "$@"

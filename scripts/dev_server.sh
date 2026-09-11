#!/bin/bash
set -e
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD"
export DB_PATH="${DB_PATH:-data/alpha.db}"
mkdir -p data
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000

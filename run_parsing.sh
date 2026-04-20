#!/usr/bin/env bash
# run_parsing.sh — start the large-email processing service for a given company.
# Usage: bash run_parsing.sh <company>
# Example: bash run_parsing.sh euromovers

set -euo pipefail

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$BASE_DIR/venv"

if [ -z "${1:-}" ]; then
    echo "Usage: bash run_parsing.sh <company>"
    echo "Example: bash run_parsing.sh euromovers"
    exit 1
fi

COMPANY="$1"
CONFIG="$BASE_DIR/config.${COMPANY}.json"

if [ ! -f "$CONFIG" ]; then
    echo "Error: config file not found: $CONFIG"
    exit 1
fi

if [ ! -d "$VENV" ]; then
    echo "Error: virtual environment not found. Run setup.sh first."
    exit 1
fi

echo "==> Starting large-email parsing service for: $COMPANY"
exec "$VENV/bin/python" "$BASE_DIR/main.py" --company "$COMPANY"

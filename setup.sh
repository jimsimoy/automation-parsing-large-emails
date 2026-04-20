#!/usr/bin/env bash
# setup.sh — initialise the large-email parsing service on a new server.
# Usage: bash setup.sh

set -euo pipefail

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$BASE_DIR/venv"

echo "==> Base directory: $BASE_DIR"

# 1. Ensure python3-venv is available
if ! python3 -m venv --help &>/dev/null; then
    echo "==> Installing python3-venv..."
    apt-get install -y python3-venv
fi

# 2. Create venv if missing
if [ ! -d "$VENV" ]; then
    echo "==> Creating Python virtual environment..."
    python3 -m venv "$VENV"
else
    echo "==> Virtual environment already exists, skipping."
fi

# 3. Install / upgrade dependencies
echo "==> Installing Python dependencies..."
"$VENV/bin/pip" install --upgrade pip -q
"$VENV/bin/pip" install -r "$BASE_DIR/requirements.txt" -q
echo "==> Dependencies installed."

# 4. Create required runtime directories
echo "==> Creating runtime directories..."
mkdir -p "$BASE_DIR/secrets"
mkdir -p "$BASE_DIR/data"

# 5. Check for at least one company config
CONFIGS=("$BASE_DIR"/config.*.json)
EXAMPLE="$BASE_DIR/config.example.json"
if [ "${CONFIGS[0]}" = "$EXAMPLE" ] || [ ! -f "${CONFIGS[0]}" ]; then
    echo ""
    echo "  WARNING: No company config found."
    echo "  Copy config.example.json to config.<company>.json and fill in your values."
    echo "  Example: cp config.example.json config.euromovers.json"
    echo ""
else
    echo "==> Company configs found:"
    for cfg in "${CONFIGS[@]}"; do
        [ "$cfg" = "$EXAMPLE" ] && continue
        echo "    - $(basename "$cfg")"
    done
fi

# 6. Make run script executable
chmod +x "$BASE_DIR/run_parsing.sh"

echo ""
echo "==> Setup complete."
echo "    Run with: bash run_parsing.sh <company>"
echo "    Example : bash run_parsing.sh euromovers"

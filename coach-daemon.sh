#!/bin/bash
# Start the PersonalOS Coach Daemon
# Usage: ./coach-daemon.sh

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Activate venv if exists
if [ -d "$SCRIPT_DIR/venv" ]; then
    source "$SCRIPT_DIR/venv/bin/activate"
fi

# Check dependencies
python3 -c "import requests, dotenv, mcp" 2>/dev/null || {
    echo "Installing dependencies..."
    pip install requests python-dotenv mcp httpx
}

# Run daemon
exec python3 "$SCRIPT_DIR/scripts/coach_daemon.py" "$@"

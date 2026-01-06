#!/bin/bash
# Twitter Auto-Post Daemon launcher
# Posts wisdom tweets every 3 hours based on personal data analysis

cd "$(dirname "$0")"

# Check for required env vars
if [ ! -f .env ]; then
    echo "Error: .env file not found"
    exit 1
fi

source .env

if [ -z "$TWITTER_API_KEY" ] || [ -z "$TWITTER_ACCESS_TOKEN" ]; then
    echo "Error: Twitter credentials not configured in .env"
    exit 1
fi

if [ -z "$TELEGRAM_BOT_TOKEN" ] || [ -z "$TELEGRAM_CHAT_ID" ]; then
    echo "Error: Telegram credentials not configured in .env"
    exit 1
fi

# Parse arguments
case "$1" in
    --now)
        echo "Running one cycle immediately..."
        python3 scripts/twitter_daemon.py --now
        ;;
    --test)
        echo "Running test cycle (no posting)..."
        python3 scripts/twitter_daemon.py --test
        ;;
    *)
        echo "Starting Twitter Daemon..."
        echo "Press Ctrl+C to stop"
        python3 scripts/twitter_daemon.py
        ;;
esac

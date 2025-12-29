#!/bin/bash
# PersonalOS Daily Coach
# Usage: ./coach.sh [daily|weekly]

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"

# Use full path to claude (alias doesn't work in cron)
CLAUDE="/Users/sh/.claude/local/claude"
TODAY=$(date +%Y-%m-%d)
# Analyze today (ActivityWatch shows today's data)
ANALYSIS_DATE=$TODAY
MODE="${1:-daily}"

# Load environment variables
if [ -f "$ROOT_DIR/.env" ]; then
    export $(grep -v '^#' "$ROOT_DIR/.env" | xargs)
fi

SUMMARIES_DIR="$ROOT_DIR/data/daily_summaries"
INSIGHTS_DIR="$ROOT_DIR/data/insights"
SCREENSHOTS_DIR="$ROOT_DIR/data/screenshots"
PROMPTS_DIR="$ROOT_DIR/prompts"
OBSIDIAN_DIR="${OBSIDIAN_DAILY_DIR:-$HOME/Documents/Obsidian/Daily}"

mkdir -p "$SUMMARIES_DIR" "$INSIGHTS_DIR" "$SCREENSHOTS_DIR"

echo "🧠 PersonalOS Coach — analyzing $ANALYSIS_DATE"
echo "Mode: $MODE"
echo ""

if [ "$MODE" = "daily" ]; then
    # 1. Capture screenshots
    echo "📸 Step 1: Capturing screenshots..."
    python3 "$SCRIPT_DIR/capture.py"

    AW_SCREENSHOT="$SCREENSHOTS_DIR/$ANALYSIS_DATE-activitywatch.png"
    GRAFANA_SCREENSHOT="$SCREENSHOTS_DIR/$ANALYSIS_DATE-grafana.png"
    OBSIDIAN_NOTE="$OBSIDIAN_DIR/$ANALYSIS_DATE.md"

    # 2. Build prompt for summary
    PROMPT=$(cat "$PROMPTS_DIR/daily-review.md")

    # Add Obsidian note if exists
    if [ -f "$OBSIDIAN_NOTE" ]; then
        OBSIDIAN_CONTENT=$(cat "$OBSIDIAN_NOTE")
        PROMPT="$PROMPT

---
## Obsidian заметка дня:
$OBSIDIAN_CONTENT"
    fi

    # Add TickTick tasks
    echo "📋 Fetching TickTick tasks..."
    TICKTICK_TASKS=$(python3 "$SCRIPT_DIR/ticktick.py" 2>/dev/null)
    if [ -n "$TICKTICK_TASKS" ]; then
        PROMPT="$PROMPT

---
## TickTick задачи:
$TICKTICK_TASKS"
    fi

    # 3. Generate SUMMARY
    echo ""
    echo "🤖 Step 2: Generating daily summary..."

    SUMMARY=$(echo "$PROMPT" | $CLAUDE -p \
        --allowedTools "" \
        "$AW_SCREENSHOT" "$GRAFANA_SCREENSHOT")

    # 4. Save summary
    SUMMARY_FILE="$SUMMARIES_DIR/$ANALYSIS_DATE.md"
    echo "---" > "$SUMMARY_FILE"
    echo "date: $ANALYSIS_DATE" >> "$SUMMARY_FILE"
    echo "type: daily-summary" >> "$SUMMARY_FILE"
    echo "---" >> "$SUMMARY_FILE"
    echo "" >> "$SUMMARY_FILE"
    echo "$SUMMARY" >> "$SUMMARY_FILE"

    echo "✅ Summary saved to: $SUMMARY_FILE"

    # 5. Send summary to Telegram + ask for feedback
    if [ -n "$TELEGRAM_BOT_TOKEN" ] && [ -n "$TELEGRAM_CHAT_ID" ]; then
        echo "$SUMMARY" > /tmp/coach_summary.txt
        curl -s -X POST "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/sendMessage" \
            -d "chat_id=$TELEGRAM_CHAT_ID" \
            -d "parse_mode=Markdown" \
            --data-urlencode "text@/tmp/coach_summary.txt" > /dev/null
        echo "📱 Summary sent to Telegram"
    else
        echo "⚠️  Telegram not configured (set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env)"
    fi

    # 6. Ask for user feedback (after showing data)
    echo ""
    echo "💬 Step 3: Asking for feedback..."
    python3 "$SCRIPT_DIR/ask_telegram.py" "$ANALYSIS_DATE" --after-summary

    # 7. Deep analysis - REAL INSIGHTS (with user feedback)
    echo ""
    echo "🧠 Step 4: Deep analysis..."
    python3 "$SCRIPT_DIR/analyze.py" "$ANALYSIS_DATE"

    # 8. Append to Obsidian
    if [ -f "$OBSIDIAN_NOTE" ]; then
        echo "" >> "$OBSIDIAN_NOTE"
        echo "## 📊 Daily Summary" >> "$OBSIDIAN_NOTE"
        echo "" >> "$OBSIDIAN_NOTE"
        echo "$SUMMARY" >> "$OBSIDIAN_NOTE"

        # Append insight if exists
        INSIGHT_FILE="$INSIGHTS_DIR/$ANALYSIS_DATE.md"
        if [ -f "$INSIGHT_FILE" ]; then
            INSIGHT_CONTENT=$(tail -n +6 "$INSIGHT_FILE")
            echo "" >> "$OBSIDIAN_NOTE"
            echo "## 🔍 Deep Insight" >> "$OBSIDIAN_NOTE"
            echo "" >> "$OBSIDIAN_NOTE"
            echo "$INSIGHT_CONTENT" >> "$OBSIDIAN_NOTE"
        fi
        echo "📝 Appended to Obsidian"
    fi

elif [ "$MODE" = "weekly" ]; then
    echo "📊 Collecting weekly data..."

    # Collect last 7 days of summaries AND insights
    WEEKLY_SUMMARIES=""
    WEEKLY_INSIGHTS=""
    for i in {0..6}; do
        DAY=$(date -v-${i}d +%Y-%m-%d)

        SUMMARY_FILE="$SUMMARIES_DIR/$DAY.md"
        if [ -f "$SUMMARY_FILE" ]; then
            WEEKLY_SUMMARIES="$WEEKLY_SUMMARIES
### $DAY
$(tail -n +6 "$SUMMARY_FILE")
"
        fi

        INSIGHT_FILE="$INSIGHTS_DIR/$DAY.md"
        if [ -f "$INSIGHT_FILE" ]; then
            WEEKLY_INSIGHTS="$WEEKLY_INSIGHTS
### $DAY
$(tail -n +6 "$INSIGHT_FILE")
"
        fi
    done

    PROMPT=$(cat "$PROMPTS_DIR/weekly-review.md")
    PROMPT="$PROMPT

---
## Daily Summaries (факты):
$WEEKLY_SUMMARIES

## Daily Insights (наблюдения):
$WEEKLY_INSIGHTS"

    echo "🤖 Analyzing week..."

    WEEKLY_INSIGHT=$(echo "$PROMPT" | $CLAUDE -p --allowedTools "" 2>/dev/null)

    WEEK_START=$(date -v-6d +%Y-%m-%d)
    INSIGHT_FILE="$INSIGHTS_DIR/week-$WEEK_START-to-$TODAY.md"
    echo "$WEEKLY_INSIGHT" > "$INSIGHT_FILE"

    echo ""
    echo "✅ Saved to: $INSIGHT_FILE"
    echo ""
    echo "--- WEEKLY INSIGHT ---"
    echo "$WEEKLY_INSIGHT"

    # Send to Telegram
    if [ -n "$TELEGRAM_BOT_TOKEN" ] && [ -n "$TELEGRAM_CHAT_ID" ]; then
        echo "$WEEKLY_INSIGHT" > /tmp/coach_weekly.txt
        curl -s -X POST "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/sendMessage" \
            -d "chat_id=$TELEGRAM_CHAT_ID" \
            -d "parse_mode=Markdown" \
            --data-urlencode "text@/tmp/coach_weekly.txt" > /dev/null
        echo "📱 Sent to Telegram"
    else
        echo "⚠️  Telegram not configured (set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env)"
    fi
fi

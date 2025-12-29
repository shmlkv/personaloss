#!/bin/bash
# PersonalOS Coach - Browser Mode
# Claude сам ходит по страницам и собирает данные

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
TODAY=$(date +%Y-%m-%d)
YESTERDAY=$(date -v-1d +%Y-%m-%d)

# Load environment variables
if [ -f "$ROOT_DIR/.env" ]; then
    export $(grep -v '^#' "$ROOT_DIR/.env" | xargs)
fi

INSIGHTS_DIR="$ROOT_DIR/data/insights"
OBSIDIAN_DIR="${OBSIDIAN_DAILY_DIR:-$HOME/Documents/Obsidian/Daily}"

mkdir -p "$INSIGHTS_DIR"

echo "🧠 PersonalOS Coach (Browser Mode) — analyzing $YESTERDAY"
echo ""

# Check Obsidian and ask in Telegram if empty
echo "📝 Checking Obsidian note..."
python3 "$SCRIPT_DIR/ask_telegram.py" "$YESTERDAY"

# Obsidian note for yesterday (now possibly updated)
OBSIDIAN_NOTE="$OBSIDIAN_DIR/$YESTERDAY.md"
OBSIDIAN_CONTENT=""
if [ -f "$OBSIDIAN_NOTE" ]; then
    OBSIDIAN_CONTENT=$(cat "$OBSIDIAN_NOTE")
fi

# Get config from environment
AW_HOSTNAME="${ACTIVITYWATCH_HOSTNAME:-localhost}"
GRAFANA_URL="${GRAFANA_DASHBOARD_URL:-http://localhost:3000/d/dashboard/stats}"
GRAFANA_USER_VAR="${GRAFANA_USER:-admin}"
GRAFANA_PASS_VAR="${GRAFANA_PASSWORD}"

# Build the prompt for Claude
PROMPT="Ты — персональный коуч. Проанализируй данные за ВЧЕРА ($YESTERDAY).

## Твоя задача:

1. Открой ActivityWatch: http://localhost:5600/#/activity/$AW_HOSTNAME/view/
   - Переключи дату на $YESTERDAY
   - Собери: общее время, топ приложений, категории

2. Открой Grafana: $GRAFANA_URL
   - Логин: $GRAFANA_USER_VAR / [use password from env]
   - Переключи период на вчерашний день
   - Собери: шаги, пульс (resting, avg, max), body battery, стресс, сон, тренировки

3. Проанализируй и напиши краткий обзор:

\`\`\`markdown
## 📊 $YESTERDAY — День в цифрах
- Экранное время: X часов (топ: App1, App2, App3)
- Шаги: X / Body Battery: X→Y / Сон: Xч
- [Тренировки если были]

## 💡 Наблюдения
- Что хорошо сработало
- Что можно улучшить
- Паттерны

## 🎯 Рекомендации
- 1-2 конкретных предложения на сегодня
\`\`\`

Obsidian заметка за $YESTERDAY:
$OBSIDIAN_CONTENT

Будь кратким (до 200 слов). Пиши по-русски."

echo "🌐 Starting Claude with browser access..."

# Run Claude with chrome integration
INSIGHT=$(echo "$PROMPT" | claude -p --chrome --allowedTools "mcp__claude-in-chrome__*" 2>/dev/null)

# Save insight
INSIGHT_FILE="$INSIGHTS_DIR/$YESTERDAY.md"
cat > "$INSIGHT_FILE" << EOF
---
date: $YESTERDAY
type: daily
mode: browser
---

$INSIGHT
EOF

echo ""
echo "✅ Saved to: $INSIGHT_FILE"

# Append to Obsidian
if [ -f "$OBSIDIAN_NOTE" ]; then
    echo "" >> "$OBSIDIAN_NOTE"
    echo "## 🧠 Coach Review" >> "$OBSIDIAN_NOTE"
    echo "" >> "$OBSIDIAN_NOTE"
    echo "$INSIGHT" >> "$OBSIDIAN_NOTE"
    echo "📝 Appended to Obsidian"
fi

# Send to Telegram (uses env vars)
if [ -n "$TELEGRAM_BOT_TOKEN" ] && [ -n "$TELEGRAM_CHAT_ID" ]; then
    echo "$INSIGHT" > /tmp/coach_insight.txt
    curl -s -X POST "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/sendMessage" \
        -d "chat_id=$TELEGRAM_CHAT_ID" \
        -d "parse_mode=Markdown" \
        --data-urlencode "text@/tmp/coach_insight.txt" > /dev/null
    echo "📱 Sent to Telegram"
else
    echo "⚠️  Telegram not configured (set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env)"
fi

echo ""
echo "--- INSIGHT ---"
echo "$INSIGHT"

#!/usr/bin/env python3
"""Deep analysis step - Claude thinks about patterns and generates real insights."""

import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

# Import context management
from context import load_context, update_context, get_active_experiments

SCRIPT_DIR = Path(__file__).parent
ROOT_DIR = SCRIPT_DIR.parent
SUMMARIES_DIR = ROOT_DIR / "data" / "daily_summaries"
INSIGHTS_DIR = ROOT_DIR / "data" / "insights"
PROMPTS_DIR = ROOT_DIR / "prompts"

def get_recent_summaries(days=7):
    """Get summaries from the last N days."""
    summaries = []
    today = datetime.now()

    for i in range(days):
        date = today - timedelta(days=i+1)
        date_str = date.strftime("%Y-%m-%d")
        summary_file = SUMMARIES_DIR / f"{date_str}.md"

        if summary_file.exists():
            content = summary_file.read_text()
            # Skip frontmatter
            if content.startswith("---"):
                parts = content.split("---", 2)
                if len(parts) >= 3:
                    content = parts[2].strip()
            summaries.append(f"### {date_str}\n{content}")

    return summaries

def run_deep_analysis(target_date: str):
    """Run Claude for deep analysis with context memory."""

    # Load today's summary
    summary_file = SUMMARIES_DIR / f"{target_date}.md"
    if not summary_file.exists():
        print(f"No summary found for {target_date}")
        return None, None

    today_summary = summary_file.read_text()
    if today_summary.startswith("---"):
        parts = today_summary.split("---", 2)
        if len(parts) >= 3:
            today_summary = parts[2].strip()

    # Load context (MEMORY!)
    print("📚 Loading personal context...")
    context = load_context()
    experiments = get_active_experiments()

    # Load history
    history = get_recent_summaries(days=7)
    history_text = "\n\n".join(history) if history else "Нет истории — это первые дни трекинга."

    # Load prompt
    prompt_file = PROMPTS_DIR / "deep-insights.md"
    base_prompt = prompt_file.read_text()

    # Format active experiments for prompt
    exp_text = ""
    if experiments:
        exp_text = "\n## Активные эксперименты:\n"
        for exp in experiments:
            exp_text += f"- {exp['name']}\n"
            for detail in exp['details'][:3]:  # First 3 details
                exp_text += f"  {detail}\n"

    # Build full prompt with context
    full_prompt = f"""{base_prompt}

---

## ПЕРСОНАЛЬНЫЙ КОНТЕКСТ (ПОМНИ ЭТО!):
{context}

{exp_text}

---

## Саммари за {target_date}:
{today_summary}

## История (последние 7 дней):
{history_text}

---

Проанализируй и дай глубокие инсайты.
ВАЖНО:
- Используй контекст! Ссылайся на известные паттерны.
- Обновляй статус экспериментов если есть релевантные данные.
- Сравнивай с базовыми метриками (нормами).
"""

    # Call Claude
    print("🧠 Claude думает над инсайтами...")

    result = subprocess.run(
        ["/Users/sh/.claude/local/claude", "-p", "--allowedTools", ""],
        input=full_prompt,
        capture_output=True,
        text=True
    )

    insight = result.stdout.strip()

    if not insight:
        print("Error: No response from Claude")
        print(f"stderr: {result.stderr}")
        return None, None

    return insight, today_summary

def save_insight(target_date: str, insight: str):
    """Save insight to file."""
    INSIGHTS_DIR.mkdir(exist_ok=True)

    insight_file = INSIGHTS_DIR / f"{target_date}.md"

    content = f"""---
date: {target_date}
type: deep-insight
generated: {datetime.now().isoformat()}
---

{insight}
"""

    insight_file.write_text(content)
    print(f"✅ Saved to: {insight_file}")
    return insight_file

def send_telegram(text: str):
    """Send insight to Telegram."""
    import requests

    BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
    CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

    # Write to temp file to handle special chars
    tmp_file = Path("/tmp/insight.txt")
    tmp_file.write_text(text)

    with open(tmp_file, 'r') as f:
        resp = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            data={
                "chat_id": CHAT_ID,
                "parse_mode": "Markdown",
                "text": f.read()
            }
        )

    if resp.json().get("ok"):
        print("📱 Sent to Telegram")
    else:
        print(f"Telegram error: {resp.json()}")

if __name__ == "__main__":
    # Default to today
    if len(sys.argv) > 1:
        target_date = sys.argv[1]
    else:
        target_date = datetime.now().strftime("%Y-%m-%d")

    print(f"🔍 Deep analysis for {target_date}")

    insight, summary = run_deep_analysis(target_date)

    if insight:
        print("\n--- INSIGHT ---")
        print(insight)
        print("--- END ---\n")

        save_insight(target_date, insight)
        send_telegram(f"🔍 *Deep Insight* ({target_date})\n\n{insight}")

        # Update context with new insight (MEMORY!)
        print("\n📝 Updating personal context...")
        update_context(insight, target_date, summary)

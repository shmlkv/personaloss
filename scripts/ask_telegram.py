#!/usr/bin/env python3
"""Ask questions in Telegram and wait for responses."""

import os
import requests
import time
import sys
from pathlib import Path
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
OBSIDIAN_DIR = Path(os.getenv("OBSIDIAN_DAILY_DIR", "~/Documents/Obsidian/Daily")).expanduser()

def send_message(text, parse_mode="Markdown"):
    """Send a message to Telegram."""
    resp = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        data={
            "chat_id": CHAT_ID,
            "text": text,
            "parse_mode": parse_mode,
        }
    )
    return resp.json()

def get_updates(offset=None, timeout=30):
    """Get updates from Telegram (long polling)."""
    params = {"timeout": timeout, "allowed_updates": ["message"]}
    if offset:
        params["offset"] = offset
    resp = requests.get(
        f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates",
        params=params
    )
    return resp.json()

def wait_for_reply(timeout_minutes=5):
    """Wait for a reply from user."""
    # Get latest update_id to ignore old messages
    updates = get_updates(timeout=0)
    last_update_id = 0
    if updates.get("result"):
        last_update_id = updates["result"][-1]["update_id"]

    start_time = time.time()
    timeout_seconds = timeout_minutes * 60

    while time.time() - start_time < timeout_seconds:
        updates = get_updates(offset=last_update_id + 1, timeout=30)

        if updates.get("result"):
            for update in updates["result"]:
                last_update_id = update["update_id"]
                if "message" in update and "text" in update["message"]:
                    return update["message"]["text"]

    return None

def check_obsidian_note(date_str):
    """Check if Obsidian note has filled frontmatter."""
    note_path = OBSIDIAN_DIR / f"{date_str}.md"

    if not note_path.exists():
        return {"exists": False, "mood": None, "productivity": None, "sport": None, "content": ""}

    content = note_path.read_text()

    # Parse frontmatter
    result = {"exists": True, "mood": None, "productivity": None, "sport": None, "content": content}

    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            frontmatter = parts[1]
            for line in frontmatter.strip().split("\n"):
                if ":" in line:
                    key, value = line.split(":", 1)
                    key = key.strip().lower()
                    value = value.strip()
                    if key in ["mood", "productivity", "sport"] and value:
                        result[key] = value

    return result

def update_obsidian_note(date_str, mood=None, productivity=None, sport=None):
    """Update Obsidian note frontmatter."""
    note_path = OBSIDIAN_DIR / f"{date_str}.md"

    if note_path.exists():
        content = note_path.read_text()
    else:
        content = f"---\nmood: \nproductivity: \nsport:\n---\n\n"

    # Update frontmatter values
    lines = content.split("\n")
    new_lines = []
    in_frontmatter = False

    for i, line in enumerate(lines):
        if line.strip() == "---":
            if not in_frontmatter:
                in_frontmatter = True
            else:
                in_frontmatter = False
            new_lines.append(line)
            continue

        if in_frontmatter:
            if line.startswith("mood:") and mood:
                new_lines.append(f"mood: {mood}")
            elif line.startswith("productivity:") and productivity:
                new_lines.append(f"productivity: {productivity}")
            elif line.startswith("sport:") and sport:
                new_lines.append(f"sport: {sport}")
            else:
                new_lines.append(line)
        else:
            new_lines.append(line)

    note_path.write_text("\n".join(new_lines))

def analyze_user_reply(reply: str, date_str: str) -> dict:
    """Use Claude to analyze user's free-form reply and generate smart response."""
    import subprocess
    import json

    prompt = f"""Пользователь ответил на вопрос "Как прошёл день {date_str}?":

"{reply}"

Проанализируй ответ и извлеки:
1. mood (настроение): число 1-10 или короткое слово
2. productivity (продуктивность): число 1-10 или короткое слово
3. sport (активность): что делал или "—"
4. reply: умный короткий ответ (1-2 предложения) — подбодри, задай уточняющий вопрос, или дай микро-совет на основе сказанного

Ответь ТОЛЬКО валидным JSON без markdown:
{{"mood": "...", "productivity": "...", "sport": "...", "reply": "..."}}

Примеры хороших reply:
- "Отдых — это тоже работа 💪 Как спалось?"
- "Йога вечером — отличный reset. Заметил разницу в сне после неё?"
- "Звучит как марафон! Не забудь восстановиться завтра."
- "7/10 — солидно! Что помогло держать фокус?"
"""

    try:
        result = subprocess.run(
            ["/Users/sh/.claude/local/claude", "-p", "--allowedTools", ""],
            input=prompt,
            capture_output=True,
            text=True,
            timeout=30
        )

        response = result.stdout.strip()

        # Try to extract JSON from response
        # Sometimes Claude wraps it in ```json
        if "```" in response:
            response = response.split("```")[1]
            if response.startswith("json"):
                response = response[4:]
            response = response.strip()

        # Parse JSON
        data = json.loads(response)
        print(f"Claude analysis: {data}")
        return data

    except subprocess.TimeoutExpired:
        print("Claude timeout")
        return None
    except json.JSONDecodeError as e:
        print(f"JSON parse error: {e}")
        print(f"Response was: {response}")
        return None
    except Exception as e:
        print(f"Error analyzing reply: {e}")
        return None


def ask_for_day_summary(date_str, after_summary=False):
    """Ask user for day summary/feedback."""
    note = check_obsidian_note(date_str)

    # If we already have all data, skip
    if note["mood"] and note["productivity"] and note["sport"]:
        print(f"Obsidian note complete: mood={note['mood']}, productivity={note['productivity']}, sport={note['sport']}")
        return note

    # Ask in Telegram
    date_display = datetime.strptime(date_str, "%Y-%m-%d").strftime("%d.%m")

    if after_summary:
        # User already saw the data summary, ask for subjective feedback
        send_message(
            f"💬 *Твоя оценка за {date_display}*\n\n"
            f"Данные выше — а как ощущался день?\n\n"
            f"• Настроение (1-10 или словом)\n"
            f"• Продуктивность\n"
            f"• Что ещё было важного?\n\n"
            f"_Можно коротко: «7, норм, вечером йога»_"
        )
    else:
        # Old flow - ask before showing data
        send_message(
            f"📝 *Ревью за {date_display}*\n\n"
            f"Как прошёл день? Ответь свободно или кратко:\n"
            f"• Настроение\n"
            f"• Продуктивность\n"
            f"• Спорт/активность\n\n"
            f"_Примеры:_\n"
            f"_• 7, 8, бег 5км_\n"
            f"_• норм день, работал, без спорта_\n"
            f"_• устал, мало сделал, вечером йога_"
        )

    print("Waiting for Telegram response (1 hour timeout)...")
    reply = wait_for_reply(timeout_minutes=60)

    if reply:
        print(f"Got reply: {reply}")

        # Use Claude to analyze the response intelligently
        analysis = analyze_user_reply(reply, date_str)

        if analysis:
            mood = analysis.get("mood", "—")
            productivity = analysis.get("productivity", "—")
            sport = analysis.get("sport", "—")
            smart_reply = analysis.get("reply", "✅ Записал!")

            # Update Obsidian
            update_obsidian_note(date_str, mood, productivity, sport)

            # Append raw reply + analysis to note
            note_path = OBSIDIAN_DIR / f"{date_str}.md"
            if note_path.exists():
                content = note_path.read_text()
                if "## Дневник" not in content:
                    with open(note_path, "a") as f:
                        f.write(f"\n## Дневник\n{reply}\n")

            # Send smart reply
            send_message(smart_reply)
        else:
            # Fallback to simple parsing
            parts = reply.replace(",", " ").split(None, 2)
            mood = parts[0] if parts else reply
            productivity = parts[1] if len(parts) > 1 else "—"
            sport = parts[2] if len(parts) > 2 else "—"

            update_obsidian_note(date_str, mood, productivity, sport)
            send_message(f"✅ Записал!")

        return {
            "exists": True,
            "mood": mood,
            "productivity": productivity,
            "sport": sport,
            "content": note["content"]
        }
    else:
        send_message("⏰ Таймаут — продолжаю без данных")
        return note

if __name__ == "__main__":
    # Parse arguments
    args = sys.argv[1:]
    after_summary = "--after-summary" in args
    args = [a for a in args if not a.startswith("--")]

    # Default to today
    date_str = args[0] if args else datetime.now().strftime("%Y-%m-%d")

    print(f"Checking Obsidian note for {date_str}...")
    if after_summary:
        print("Mode: after-summary (user already saw data)")
    result = ask_for_day_summary(date_str, after_summary=after_summary)
    print(f"Result: {result}")

#!/usr/bin/env python3
"""
PersonalOS Coach Daemon

Interactive Telegram bot powered by Claude CLI with extended thinking and MCP tools.
Maintains conversation history during session.

Usage:
    ./coach_daemon.py              # Start daemon
    ./coach_daemon.py --test       # Send test message
"""

import os
import sys
import json
import subprocess
import tempfile
import signal
from datetime import datetime
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv

# Load environment
ROOT_DIR = Path(__file__).parent.parent
load_dotenv(ROOT_DIR / ".env")

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
CONTEXT_FILE = ROOT_DIR / "context.md"
SYSTEM_PROMPT_FILE = ROOT_DIR / "prompts" / "coach-system.md"

# Daemon state
conversation_history: list[dict] = []
last_update_id: Optional[int] = None
running = True


def log(msg: str):
    """Print timestamped log message."""
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def send_telegram(text: str, parse_mode: str = "Markdown") -> bool:
    """Send message to Telegram."""
    try:
        # Split long messages (Telegram limit is 4096)
        max_len = 4000
        chunks = [text[i:i+max_len] for i in range(0, len(text), max_len)]

        for chunk in chunks:
            resp = requests.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                data={
                    "chat_id": CHAT_ID,
                    "text": chunk,
                    "parse_mode": parse_mode,
                },
                timeout=30
            )
            if not resp.json().get("ok"):
                # Try without markdown if it fails
                resp = requests.post(
                    f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                    data={
                        "chat_id": CHAT_ID,
                        "text": chunk,
                    },
                    timeout=30
                )
        return True
    except Exception as e:
        log(f"Telegram send error: {e}")
        return False


def send_typing_action():
    """Show 'typing...' indicator in Telegram."""
    try:
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendChatAction",
            data={"chat_id": CHAT_ID, "action": "typing"},
            timeout=5
        )
    except Exception:
        pass


def get_updates(offset: Optional[int] = None, timeout: int = 30) -> list:
    """Get updates from Telegram using long polling."""
    try:
        params = {"timeout": timeout, "allowed_updates": ["message"]}
        if offset:
            params["offset"] = offset

        resp = requests.get(
            f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates",
            params=params,
            timeout=timeout + 10
        )

        data = resp.json()
        if data.get("ok"):
            return data.get("result", [])
        return []
    except requests.exceptions.Timeout:
        return []
    except Exception as e:
        log(f"Polling error: {e}")
        return []


def load_system_prompt() -> str:
    """Load system prompt with context."""
    prompt_parts = []

    # Load base system prompt
    if SYSTEM_PROMPT_FILE.exists():
        prompt_parts.append(SYSTEM_PROMPT_FILE.read_text())
    else:
        prompt_parts.append("""Ты — персональный коуч. Помогаешь пользователю рефлексировать о дне,
отслеживать привычки, анализировать паттерны поведения.

Стиль общения:
- Дружелюбный, но не навязчивый
- Задавай уточняющие вопросы
- Давай конкретные рекомендации на основе данных
- Используй инструменты чтобы получить актуальную информацию""")

    # Load personal context
    if CONTEXT_FILE.exists():
        prompt_parts.append("\n\n--- ПЕРСОНАЛЬНЫЙ КОНТЕКСТ ---\n")
        prompt_parts.append(CONTEXT_FILE.read_text())

    return "\n".join(prompt_parts)


def build_conversation_prompt(user_message: str) -> str:
    """Build full prompt with conversation history."""
    system = load_system_prompt()

    # Format conversation history
    history_text = ""
    for msg in conversation_history[-10:]:  # Last 10 messages
        role = "User" if msg["role"] == "user" else "Assistant"
        history_text += f"\n{role}: {msg['content']}\n"

    prompt = f"""{system}

--- ИСТОРИЯ ДИАЛОГА ---
{history_text}

User: {user_message}

Ответь на сообщение пользователя. Используй доступные инструменты при необходимости."""

    return prompt


def call_claude(prompt: str) -> str:
    """Call Claude CLI with extended thinking and MCP tools."""
    mcp_config = {
        "mcpServers": {
            "personalos": {
                "command": sys.executable,
                "args": [str(ROOT_DIR / "scripts" / "mcp" / "personalos_mcp.py")]
            }
        }
    }

    # All MCP tools that Claude can use
    mcp_tools = [
        # Read tools
        "mcp__personalos__read_context",
        "mcp__personalos__get_active_experiments",
        "mcp__personalos__get_tasks",
        "mcp__personalos__get_overdue_tasks",
        "mcp__personalos__get_today_activity",
        "mcp__personalos__get_activity_for_date",
        "mcp__personalos__get_health_metrics",
        "mcp__personalos__start_grafana",
        "mcp__personalos__get_sleep_data",
        "mcp__personalos__read_today_note",
        "mcp__personalos__read_note",
        "mcp__personalos__get_recent_notes",
        "mcp__personalos__get_today_summary",
        "mcp__personalos__get_summary",
        # Write tools (Obsidian)
        "mcp__personalos__append_to_today_note",
        "mcp__personalos__append_to_note",
        "mcp__personalos__update_note_frontmatter",
        "mcp__personalos__save_insight",
    ]

    # Write MCP config to temp file
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump(mcp_config, f)
        mcp_config_path = f.name

    try:
        cmd = [
            "claude",
            "-p",
            "--output-format", "text",
            "--mcp-config", mcp_config_path,
            "--allowedTools", ",".join(mcp_tools),
        ]

        log("Calling Claude with MCP tools...")
        result = subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            timeout=180  # 3 min timeout for extended thinking
        )

        if result.returncode != 0:
            log(f"Claude error: {result.stderr}")
            return f"Ошибка: {result.stderr[:500]}"

        return result.stdout.strip()

    except subprocess.TimeoutExpired:
        return "Таймаут — Claude думал слишком долго"
    except Exception as e:
        return f"Ошибка вызова Claude: {e}"
    finally:
        os.unlink(mcp_config_path)


def process_message(text: str) -> str:
    """Process incoming message and generate response."""
    # Add to history
    conversation_history.append({"role": "user", "content": text})

    # Build prompt
    prompt = build_conversation_prompt(text)

    # Call Claude
    response = call_claude(prompt)

    # Add response to history
    conversation_history.append({"role": "assistant", "content": response})

    return response


def handle_signal(signum, frame):
    """Handle shutdown signals gracefully."""
    global running
    log("Shutting down...")
    running = False


def main():
    global last_update_id, running

    # Setup signal handlers
    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    log("🧠 PersonalOS Coach Daemon starting...")
    log(f"Telegram Chat ID: {CHAT_ID}")

    # Get initial update_id to ignore old messages
    updates = get_updates(timeout=0)
    if updates:
        last_update_id = updates[-1]["update_id"]
        log(f"Skipping {len(updates)} old messages")

    send_telegram("🧠 Coach daemon запущен. Напиши мне!")
    log("Listening for messages... (Ctrl+C to stop)")

    while running:
        updates = get_updates(offset=last_update_id + 1 if last_update_id else None)

        for update in updates:
            last_update_id = update["update_id"]

            # Check if it's a message from our chat
            message = update.get("message", {})
            chat_id = str(message.get("chat", {}).get("id", ""))

            if chat_id != CHAT_ID:
                continue

            text = message.get("text", "")
            if not text:
                continue

            # Handle special commands
            if text.lower() in ["/start", "/help"]:
                send_telegram(
                    "🧠 *PersonalOS Coach*\n\n"
                    "Я твой персональный коуч с доступом к:\n"
                    "• TickTick задачам\n"
                    "• ActivityWatch активности\n"
                    "• Grafana метрикам\n"
                    "• Obsidian заметкам\n\n"
                    "Просто напиши что угодно!"
                )
                continue

            if text.lower() == "/clear":
                conversation_history.clear()
                send_telegram("🧹 История диалога очищена")
                continue

            if text.lower() == "/status":
                send_telegram(
                    f"📊 *Status*\n"
                    f"• История: {len(conversation_history)} сообщений\n"
                    f"• Uptime: running\n"
                    f"• Context: {'✓' if CONTEXT_FILE.exists() else '✗'}"
                )
                continue

            # Process regular message
            log(f"Message: {text[:50]}...")
            send_typing_action()

            response = process_message(text)

            log(f"Response: {response[:50]}...")
            send_telegram(response)

    send_telegram("👋 Coach daemon остановлен")
    log("Daemon stopped")


if __name__ == "__main__":
    if "--test" in sys.argv:
        send_telegram("🧪 Test message from coach daemon")
        print("Test message sent!")
    else:
        main()

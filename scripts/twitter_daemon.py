#!/usr/bin/env python3
"""
Twitter Auto-Post Daemon for PersonalOS

Analyzes personal data every 3 hours and generates depersonalized wisdom tweets.
Sends Telegram notifications with delete option.

Usage:
    ./twitter_daemon.py              # Start daemon
    ./twitter_daemon.py --now        # Run one cycle immediately
    ./twitter_daemon.py --test       # Test notification without posting
"""

import os
import sys
import json
import subprocess
import re
import signal
import time
from datetime import datetime, timedelta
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
TWEETS_POSTED_FILE = ROOT_DIR / "data" / "tweets_posted.json"
PENDING_TWEET_FILE = ROOT_DIR / "data" / "pending_tweet.json"

# Interval between checks
CHECK_INTERVAL_HOURS = 3
TELEGRAM_POLL_INTERVAL_SECONDS = 30

# State
running = True
last_update_id: Optional[int] = None


def log(msg: str):
    """Print timestamped log message."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


# ============== Telegram Functions ==============

def send_telegram(text: str, parse_mode: str = "Markdown", reply_markup: dict = None) -> bool:
    """Send message to Telegram with optional inline keyboard."""
    try:
        payload = {
            "chat_id": CHAT_ID,
            "text": text,
            "parse_mode": parse_mode,
        }
        if reply_markup:
            payload["reply_markup"] = json.dumps(reply_markup)

        resp = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            data=payload,
            timeout=30
        )
        if not resp.json().get("ok"):
            # Try without markdown if it fails
            payload["parse_mode"] = None
            resp = requests.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                data=payload,
                timeout=30
            )
        return resp.json().get("ok", False)
    except Exception as e:
        log(f"Telegram send error: {e}")
        return False


def answer_callback_query(callback_query_id: str, text: str = None) -> bool:
    """Answer a callback query (acknowledge button press)."""
    try:
        payload = {"callback_query_id": callback_query_id}
        if text:
            payload["text"] = text
        resp = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/answerCallbackQuery",
            data=payload,
            timeout=10
        )
        return resp.json().get("ok", False)
    except Exception as e:
        log(f"Callback answer error: {e}")
        return False


def get_telegram_updates(offset: Optional[int] = None, timeout: int = 0) -> list:
    """Get updates from Telegram (messages and callback queries)."""
    try:
        params = {"timeout": timeout, "allowed_updates": ["message", "callback_query"]}
        if offset:
            params["offset"] = offset
        resp = requests.get(
            f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates",
            params=params,
            timeout=timeout + 10 if timeout > 0 else 10
        )
        data = resp.json()
        return data.get("result", []) if data.get("ok") else []
    except Exception as e:
        log(f"Telegram polling error: {e}")
        return []


def check_delete_command() -> Optional[str]:
    """Check for delete button press or text command. Returns tweet_id to delete or None."""
    global last_update_id

    # Get fresh update_id on first call
    if last_update_id is None:
        updates = get_telegram_updates(timeout=0)
        if updates:
            last_update_id = updates[-1]["update_id"]
        return None

    updates = get_telegram_updates(offset=last_update_id + 1, timeout=0)

    for update in updates:
        last_update_id = update["update_id"]

        # Check for callback query (inline button press)
        callback = update.get("callback_query")
        if callback:
            callback_data = callback.get("data", "")
            from_id = str(callback.get("from", {}).get("id", ""))

            if from_id == CHAT_ID and callback_data.startswith("delete_tweet:"):
                tweet_id = callback_data.split(":", 1)[1]
                answer_callback_query(callback["id"], "Удаляю твит...")
                return tweet_id

        # Check for text message (fallback)
        message = update.get("message", {})
        chat_id = str(message.get("chat", {}).get("id", ""))

        if chat_id == CHAT_ID:
            text = message.get("text", "").lower().strip()
            if "delete" in text or "удали" in text:
                if PENDING_TWEET_FILE.exists():
                    pending = json.loads(PENDING_TWEET_FILE.read_text())
                    return pending.get("tweet_id")

    return None


# ============== Data Collection ==============

def collect_all_data() -> dict:
    """Collect data from all sources for analysis."""
    data = {}

    # Import functions from MCP module
    sys.path.insert(0, str(ROOT_DIR / "scripts" / "mcp"))
    from personalos_mcp import (
        read_context,
        get_today_activity,
        get_sleep_data,
        read_today_note,
    )

    try:
        data["context"] = read_context()
    except Exception as e:
        log(f"Error reading context: {e}")
        data["context"] = ""

    try:
        data["activity"] = get_today_activity()
    except Exception as e:
        log(f"Error getting activity: {e}")
        data["activity"] = ""

    try:
        data["sleep"] = get_sleep_data(days=1)
    except Exception as e:
        log(f"Error getting sleep data: {e}")
        data["sleep"] = ""

    try:
        data["today_note"] = read_today_note()
    except Exception as e:
        log(f"Error reading today note: {e}")
        data["today_note"] = ""

    # Get recent insights
    insights_dir = ROOT_DIR / "data" / "insights"
    if insights_dir.exists():
        recent_insights = []
        for f in sorted(insights_dir.glob("*.md"), reverse=True)[:7]:
            recent_insights.append(f.read_text()[:1000])
        data["recent_insights"] = "\n---\n".join(recent_insights)
    else:
        data["recent_insights"] = ""

    # Get recent summaries
    summaries_dir = ROOT_DIR / "data" / "daily_summaries"
    if summaries_dir.exists():
        recent_summaries = []
        for f in sorted(summaries_dir.glob("*.md"), reverse=True)[:3]:
            recent_summaries.append(f.read_text()[:500])
        data["recent_summaries"] = "\n---\n".join(recent_summaries)
    else:
        data["recent_summaries"] = ""

    return data


def get_recent_tweets() -> list[str]:
    """Get list of recently posted tweets to avoid duplicates."""
    if not TWEETS_POSTED_FILE.exists():
        return []

    try:
        tweets = json.loads(TWEETS_POSTED_FILE.read_text())
        return [t["text"] for t in tweets[-10:]]
    except Exception:
        return []


def save_posted_tweet(tweet_text: str, tweet_id: str, reason: str):
    """Save tweet to history."""
    TWEETS_POSTED_FILE.parent.mkdir(parents=True, exist_ok=True)

    tweets = []
    if TWEETS_POSTED_FILE.exists():
        try:
            tweets = json.loads(TWEETS_POSTED_FILE.read_text())
        except Exception:
            pass

    tweets.append({
        "text": tweet_text,
        "tweet_id": tweet_id,
        "reason": reason,
        "posted_at": datetime.now().isoformat(),
    })

    # Keep last 100 tweets
    tweets = tweets[-100:]
    TWEETS_POSTED_FILE.write_text(json.dumps(tweets, indent=2, ensure_ascii=False))


def save_pending_tweet(tweet_id: str, tweet_text: str, url: str):
    """Save pending tweet for delete functionality."""
    PENDING_TWEET_FILE.parent.mkdir(parents=True, exist_ok=True)
    PENDING_TWEET_FILE.write_text(json.dumps({
        "tweet_id": tweet_id,
        "text": tweet_text,
        "url": url,
        "posted_at": datetime.now().isoformat(),
    }, ensure_ascii=False))


def clear_pending_tweet():
    """Clear pending tweet after delete or timeout."""
    if PENDING_TWEET_FILE.exists():
        PENDING_TWEET_FILE.unlink()


# ============== Tweet Generation ==============

GENERATION_PROMPT = """# Role
You are a wisdom generator. You analyze personal data and transform it into abstract, depersonalized observations for Twitter.

# Data Sources
- Context patterns - Long-term observations and experiments
- Activity/habits - Daily rhythms and behaviors
- Voice memos/notes - Reflections and thoughts

# Depersonalization Rules (PARANOID MODE)
FORBIDDEN to mention:
- Any numbers and metrics (hours of sleep, minutes, percentages, counts)
- App names, websites, services, tools
- Days of week, dates, times of day
- Projects, tasks, goals, specific activities
- Hints about data source ("tracked", "measured", "data shows", "noticed that")
- Personal circumstances, locations, people
- Anything that could identify the author

ALLOWED:
- Abstract observations about life and work
- Universal wisdom applicable to anyone
- Philosophical reflections and musings
- Observations about human nature
- Insights about productivity, rest, balance (without specifics)
- The feeling of completing things, momentum, progress

# Response Format (JSON only, no markdown)
{{
  "should_post": true/false,
  "reason": "why this is/isn't worth posting (in Russian)",
  "tweet": "tweet text up to 280 characters in English",
  "insight_source": "where this insight came from (for log, not published)"
}}

# Rules
- Only return JSON, nothing else
- Tweet MUST be in English
- If nothing interesting - set should_post to false
- Don't repeat themes from recent tweets
- Be profound but not pretentious
- No hashtags unless explicitly meaningful
- No emojis

# Recent tweets (don't repeat themes)
{recent_tweets}

# Data to analyze
{all_data}
"""


def validate_tweet(tweet: str) -> tuple[bool, str]:
    """Validate tweet for sensitive data. Returns (is_valid, error_message)."""
    # Check length
    if len(tweet) > 280:
        return False, f"Too long: {len(tweet)} chars"

    # Check for numbers (likely metrics)
    if re.search(r'\b\d+\s*(hours?|minutes?|mins?|hrs?|days?|weeks?|%|percent)\b', tweet, re.I):
        return False, "Contains metrics/numbers"

    # Check for time references
    if re.search(r'\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|yesterday|today|tomorrow|morning|evening|night|am|pm)\b', tweet, re.I):
        return False, "Contains time references"

    # Check for app/service names (common ones)
    apps = r'\b(slack|notion|obsidian|todoist|ticktick|twitter|telegram|chrome|safari|vscode|github|jira|trello|asana|zoom|meet|calendar)\b'
    if re.search(apps, tweet, re.I):
        return False, "Contains app names"

    # Check for data source hints
    hints = r'\b(tracked|measured|data|metrics|stats|analytics|recorded|logged|noticed that|found that|shows that)\b'
    if re.search(hints, tweet, re.I):
        return False, "Contains data source hints"

    return True, ""


def generate_tweet(data: dict, recent_tweets: list[str]) -> Optional[dict]:
    """Use Claude to generate a tweet from data."""
    recent_tweets_text = "\n".join([f"- {t}" for t in recent_tweets]) if recent_tweets else "(no recent tweets)"

    # Format all data
    all_data_parts = []
    for key, value in data.items():
        if value:
            all_data_parts.append(f"=== {key.upper()} ===\n{value[:2000]}")
    all_data_text = "\n\n".join(all_data_parts)

    prompt = GENERATION_PROMPT.format(
        recent_tweets=recent_tweets_text,
        all_data=all_data_text
    )

    try:
        result = subprocess.run(
            ["claude", "-p", "--allowedTools", ""],
            input=prompt,
            capture_output=True,
            text=True,
            timeout=60
        )

        response = result.stdout.strip()

        # Extract JSON from response
        if "```" in response:
            parts = response.split("```")
            for part in parts:
                if part.startswith("json"):
                    response = part[4:].strip()
                    break
                elif "{" in part:
                    response = part.strip()
                    break

        # Find JSON in response
        json_match = re.search(r'\{[^{}]*\}', response, re.DOTALL)
        if json_match:
            response = json_match.group()

        data = json.loads(response)
        return data

    except subprocess.TimeoutExpired:
        log("Claude timeout")
        return None
    except json.JSONDecodeError as e:
        log(f"JSON parse error: {e}")
        log(f"Response: {response[:500]}")
        return None
    except Exception as e:
        log(f"Error generating tweet: {e}")
        return None


# ============== Twitter Functions ==============

def post_tweet(text: str) -> dict:
    """Post a tweet using twitter.py module."""
    sys.path.insert(0, str(ROOT_DIR / "scripts"))
    from twitter import post_tweet as twitter_post
    return twitter_post(text)


def delete_tweet(tweet_id: str) -> dict:
    """Delete a tweet using twitter.py module."""
    sys.path.insert(0, str(ROOT_DIR / "scripts"))
    from twitter import delete_tweet as twitter_delete
    return twitter_delete(tweet_id)


# ============== Main Cycle ==============

def run_cycle(dry_run: bool = False) -> bool:
    """Run one tweet generation cycle. Returns True if tweet was posted."""
    log("Starting tweet generation cycle...")

    # Collect data
    log("Collecting data from all sources...")
    data = collect_all_data()

    # Get recent tweets
    recent_tweets = get_recent_tweets()
    log(f"Found {len(recent_tweets)} recent tweets")

    # Generate tweet
    log("Asking Claude to generate tweet...")
    result = generate_tweet(data, recent_tweets)

    if not result:
        log("Failed to generate tweet")
        return False

    should_post = result.get("should_post", False)
    reason = result.get("reason", "no reason")
    tweet_text = result.get("tweet", "")
    insight_source = result.get("insight_source", "unknown")

    if not should_post:
        log(f"Skipping cycle: {reason}")
        return False

    if not tweet_text:
        log("Empty tweet text")
        return False

    # Validate tweet
    is_valid, error = validate_tweet(tweet_text)
    if not is_valid:
        log(f"Tweet validation failed: {error}")
        log(f"Tweet was: {tweet_text}")
        return False

    log(f"Generated tweet: {tweet_text}")
    log(f"Reason: {reason}")
    log(f"Source: {insight_source}")

    if dry_run:
        log("DRY RUN - not posting")
        send_telegram(
            f"🧪 *Тестовый твит (не опубликован)*\n\n"
            f"\"{tweet_text}\"\n\n"
            f"💡 Причина: {reason}\n\n"
            f"📊 Источник: {insight_source}"
        )
        return False

    # Post tweet
    log("Posting tweet...")
    result = post_tweet(tweet_text)

    if not result.get("success"):
        log(f"Failed to post: {result.get('error')}")
        send_telegram(f"❌ Ошибка публикации твита: {result.get('error')}")
        return False

    tweet_id = result.get("tweet_id")
    tweet_url = result.get("url")

    log(f"Tweet posted: {tweet_url}")

    # Save to history
    save_posted_tweet(tweet_text, tweet_id, reason)
    save_pending_tweet(tweet_id, tweet_text, tweet_url)

    # Send notification with delete button
    delete_button = {
        "inline_keyboard": [[
            {"text": "🗑 Удалить твит", "callback_data": f"delete_tweet:{tweet_id}"}
        ]]
    }
    send_telegram(
        f"📝 *Новый твит опубликован*\n\n"
        f"\"{tweet_text}\"\n\n"
        f"💡 Причина: {reason}\n\n"
        f"🔗 {tweet_url}",
        reply_markup=delete_button
    )

    return True


def handle_signal(signum, frame):
    """Handle shutdown signals."""
    global running
    log("Shutting down...")
    running = False


def main():
    global running, last_update_id

    # Setup signal handlers
    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    log("🐦 Twitter Auto-Post Daemon starting...")
    log(f"Check interval: every {CHECK_INTERVAL_HOURS} hours")

    # Initialize Telegram update_id
    updates = get_telegram_updates(timeout=0)
    if updates:
        last_update_id = updates[-1]["update_id"]

    # Clear any stale pending tweet (older than 1 hour)
    if PENDING_TWEET_FILE.exists():
        try:
            pending = json.loads(PENDING_TWEET_FILE.read_text())
            posted_at = datetime.fromisoformat(pending.get("posted_at", ""))
            if datetime.now() - posted_at > timedelta(hours=1):
                clear_pending_tweet()
                log("Cleared stale pending tweet")
        except Exception:
            clear_pending_tweet()

    send_telegram("🐦 Twitter daemon запущен. Твиты каждые 3 часа.")

    last_cycle_time = datetime.now() - timedelta(hours=CHECK_INTERVAL_HOURS)  # Run immediately on start

    while running:
        now = datetime.now()

        # Check for delete command
        tweet_to_delete = check_delete_command()
        if tweet_to_delete:
            log(f"Delete command received for tweet {tweet_to_delete}")
            result = delete_tweet(tweet_to_delete)
            if result.get("success"):
                send_telegram("✅ Твит удалён")
                clear_pending_tweet()
            else:
                send_telegram(f"❌ Ошибка удаления: {result.get('error')}")

        # Check if it's time for a new cycle
        if now - last_cycle_time >= timedelta(hours=CHECK_INTERVAL_HOURS):
            run_cycle()
            last_cycle_time = now

        # Sleep before next check
        time.sleep(TELEGRAM_POLL_INTERVAL_SECONDS)

    send_telegram("🐦 Twitter daemon остановлен")
    log("Daemon stopped")


if __name__ == "__main__":
    if "--now" in sys.argv:
        # Run one cycle immediately
        run_cycle()
    elif "--test" in sys.argv:
        # Test mode - generate but don't post
        run_cycle(dry_run=True)
    else:
        main()

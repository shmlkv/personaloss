#!/usr/bin/env python3
"""PersonalOS MCP Server - tools for the coach daemon."""

import os
import json
import httpx
from datetime import datetime, timedelta
from pathlib import Path
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

# Load environment
ROOT_DIR = Path(__file__).parent.parent.parent
load_dotenv(ROOT_DIR / ".env")

mcp = FastMCP("personalos")

# ============== Context Tools ==============

@mcp.tool()
def read_context() -> str:
    """Read the personal context file with user info, patterns, and experiments."""
    context_file = ROOT_DIR / "context.md"
    if context_file.exists():
        return context_file.read_text()
    return "Context file not found"


@mcp.tool()
def get_active_experiments() -> str:
    """Get list of active experiments from context."""
    context_file = ROOT_DIR / "context.md"
    if not context_file.exists():
        return "No context file"

    content = context_file.read_text()

    # Extract experiments section
    if "## Активные эксперименты" in content:
        start = content.find("## Активные эксперименты")
        end = content.find("\n## ", start + 1)
        if end == -1:
            end = len(content)
        return content[start:end].strip()

    return "No active experiments found"


# ============== TickTick Tools ==============

TICKTICK_API_BASE = "https://api.ticktick.com/open/v1"
TICKTICK_API_KEY = os.getenv("TICKTICK_API_KEY")

def _ticktick_headers():
    return {
        "Authorization": f"Bearer {TICKTICK_API_KEY}",
        "Content-Type": "application/json",
    }


@mcp.tool()
def get_tasks(limit: int = 20) -> str:
    """Get active tasks from TickTick. Returns up to `limit` tasks, prioritizing overdue and high-priority."""
    if not TICKTICK_API_KEY:
        return "TickTick API key not configured"

    try:
        with httpx.Client() as client:
            projects_resp = client.get(
                f"{TICKTICK_API_BASE}/project",
                headers=_ticktick_headers()
            )
            projects = projects_resp.json()

            all_tasks = []
            for project in projects:
                data_resp = client.get(
                    f"{TICKTICK_API_BASE}/project/{project['id']}/data",
                    headers=_ticktick_headers()
                )
                project_data = data_resp.json()

                for task in project_data.get("tasks", []):
                    if task.get("status") != 2:  # Not completed
                        all_tasks.append({
                            "title": task.get("title"),
                            "project": project.get("name"),
                            "priority": task.get("priority", 0),
                            "dueDate": task.get("dueDate"),
                        })

            # Sort: overdue first, then by priority, then by due date
            now = datetime.now()
            def sort_key(t):
                priority = t.get("priority", 0)
                due = t.get("dueDate")
                if due:
                    try:
                        due_dt = datetime.fromisoformat(due.replace("Z", "+00:00")).replace(tzinfo=None)
                        is_overdue = due_dt < now
                        return (0 if is_overdue else 1, -priority, due_dt)
                    except:
                        pass
                return (2, -priority, datetime.max)

            all_tasks.sort(key=sort_key)

            # Format output
            result = f"Всего задач: {len(all_tasks)}\n\n"
            for task in all_tasks[:limit]:
                priority_mark = "🔴" if task["priority"] >= 5 else "🟡" if task["priority"] >= 3 else ""
                due = ""
                if task.get("dueDate"):
                    try:
                        due_dt = datetime.fromisoformat(task["dueDate"].replace("Z", "+00:00"))
                        due = f" (до {due_dt.strftime('%d.%m')})"
                    except:
                        pass
                result += f"- {priority_mark}{task['title']}{due} [{task['project']}]\n"

            if len(all_tasks) > limit:
                result += f"\n...и ещё {len(all_tasks) - limit} задач"

            return result
    except Exception as e:
        return f"Error fetching tasks: {e}"


@mcp.tool()
def get_overdue_tasks() -> str:
    """Get tasks that are past their due date."""
    if not TICKTICK_API_KEY:
        return "TickTick API key not configured"

    try:
        tasks_json = get_tasks()
        tasks = json.loads(tasks_json)

        now = datetime.now()
        overdue = []

        for task in tasks:
            if task.get("dueDate"):
                try:
                    due = datetime.fromisoformat(task["dueDate"].replace("Z", "+00:00"))
                    if due.replace(tzinfo=None) < now:
                        overdue.append(task)
                except (ValueError, TypeError):
                    pass

        if not overdue:
            return "No overdue tasks"

        return json.dumps(overdue, indent=2, ensure_ascii=False)
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_completed_tasks(days: int = 1) -> str:
    """Get tasks completed in the last N days. Great for reviewing accomplishments.

    Note: TickTick API removes completed tasks (status=2) immediately, but keeps
    completedTime on recurring tasks. This function finds tasks with recent completedTime.
    """
    if not TICKTICK_API_KEY:
        return "TickTick API key not configured"

    try:
        with httpx.Client() as client:
            projects_resp = client.get(
                f"{TICKTICK_API_BASE}/project",
                headers=_ticktick_headers()
            )
            projects = projects_resp.json()

            completed_tasks = []
            cutoff = datetime.now() - timedelta(days=days)

            for project in projects:
                data_resp = client.get(
                    f"{TICKTICK_API_BASE}/project/{project['id']}/data",
                    headers=_ticktick_headers()
                )
                project_data = data_resp.json()

                for task in project_data.get("tasks", []):
                    completed_time = task.get("completedTime")
                    if completed_time:
                        try:
                            # Handle both +0000 and Z formats
                            ct_str = completed_time.replace("Z", "+00:00").replace("+0000", "+00:00")
                            completed_dt = datetime.fromisoformat(ct_str).replace(tzinfo=None)

                            if completed_dt >= cutoff:
                                completed_tasks.append({
                                    "title": task.get("title"),
                                    "project": project.get("name"),
                                    "completedTime": completed_time,
                                    "priority": task.get("priority", 0),
                                })
                        except (ValueError, TypeError):
                            pass

            # Sort by completion time (newest first)
            completed_tasks.sort(
                key=lambda t: t.get("completedTime", ""),
                reverse=True
            )

            if not completed_tasks:
                return f"Нет выполненных задач за последние {days} дн."

            # Format output
            result = f"✅ Выполнено за {days} дн.: {len(completed_tasks)} задач\n\n"
            for task in completed_tasks:
                priority_mark = "🔴" if task["priority"] >= 5 else "🟡" if task["priority"] >= 3 else ""
                try:
                    ct_str = task["completedTime"].replace("Z", "+00:00").replace("+0000", "+00:00")
                    completed_dt = datetime.fromisoformat(ct_str)
                    time_str = completed_dt.strftime("%d.%m %H:%M")
                except:
                    time_str = ""
                result += f"- {priority_mark}{task['title']} [{task['project']}] {time_str}\n"

            return result
    except Exception as e:
        return f"Error fetching completed tasks: {e}"


@mcp.tool()
def create_task(title: str, project: str = "Inbox", due_date: str = "", priority: int = 0) -> str:
    """Create a new task in TickTick.

    Args:
        title: Task title (required)
        project: Project/list name (default: Inbox)
        due_date: Due date in YYYY-MM-DD format (optional)
        priority: 0=none, 1=low, 3=medium, 5=high (default: 0)
    """
    if not TICKTICK_API_KEY:
        return "TickTick API key not configured"

    try:
        with httpx.Client() as client:
            # Build task data
            task_data = {
                "title": title,
                "priority": priority,
            }

            # If project is not Inbox, find project ID
            if project.lower() != "inbox":
                projects_resp = client.get(
                    f"{TICKTICK_API_BASE}/project",
                    headers=_ticktick_headers()
                )
                projects = projects_resp.json()

                for p in projects:
                    # Match by name (ignore emoji prefix)
                    p_name = p.get("name", "").lower()
                    if project.lower() in p_name or p_name.endswith(project.lower()):
                        task_data["projectId"] = p["id"]
                        break

            if due_date:
                # Convert YYYY-MM-DD to ISO format
                task_data["dueDate"] = f"{due_date}T00:00:00.000+0000"

            # Create task
            resp = client.post(
                f"{TICKTICK_API_BASE}/task",
                headers=_ticktick_headers(),
                json=task_data
            )

            if resp.status_code in (200, 201):
                result = resp.json()
                return f"✅ Задача создана: {result.get('title', title)}"
            else:
                return f"Ошибка создания задачи: {resp.status_code} - {resp.text}"

    except Exception as e:
        return f"Error creating task: {e}"


# ============== ActivityWatch Tools ==============

AW_BASE = "http://localhost:5600/api/0"
HOSTNAME = os.getenv("ACTIVITYWATCH_HOSTNAME", "localhost")


@mcp.tool()
def get_today_activity() -> str:
    """Get today's activity summary from ActivityWatch - time spent per app/category."""
    try:
        today = datetime.now().strftime("%Y-%m-%d")

        # Query for window activity
        query = f'''
        events = query_bucket(find_bucket("aw-watcher-window_{HOSTNAME}"));
        events = merge_events_by_keys(events, ["app"]);
        RETURN = sort_by_duration(events);
        '''

        with httpx.Client() as client:
            resp = client.post(
                f"{AW_BASE}/query/",
                json={
                    "timeperiods": [f"{today}T00:00:00/{today}T23:59:59"],
                    "query": query.split("\n")
                },
                timeout=10
            )

            if resp.status_code != 200:
                return f"ActivityWatch error: {resp.status_code}"

            data = resp.json()
            if not data or not data[0]:
                return "No activity data for today"

            # Format top apps
            results = []
            for event in data[0][:10]:  # Top 10
                app = event.get("data", {}).get("app", "Unknown")
                duration_sec = event.get("duration", 0)
                hours = duration_sec / 3600
                results.append(f"- {app}: {hours:.1f}h")

            return "Today's activity (top apps):\n" + "\n".join(results)

    except httpx.ConnectError:
        return "ActivityWatch not running (localhost:5600)"
    except Exception as e:
        return f"Error: {e}"


@mcp.tool()
def get_activity_for_date(date: str) -> str:
    """Get activity for a specific date (format: YYYY-MM-DD)."""
    try:
        query = f'''
        events = query_bucket(find_bucket("aw-watcher-window_{HOSTNAME}"));
        events = merge_events_by_keys(events, ["app"]);
        RETURN = sort_by_duration(events);
        '''

        with httpx.Client() as client:
            resp = client.post(
                f"{AW_BASE}/query/",
                json={
                    "timeperiods": [f"{date}T00:00:00/{date}T23:59:59"],
                    "query": query.split("\n")
                },
                timeout=10
            )

            if resp.status_code != 200:
                return f"ActivityWatch error: {resp.status_code}"

            data = resp.json()
            if not data or not data[0]:
                return f"No activity data for {date}"

            results = []
            for event in data[0][:10]:
                app = event.get("data", {}).get("app", "Unknown")
                duration_sec = event.get("duration", 0)
                hours = duration_sec / 3600
                results.append(f"- {app}: {hours:.1f}h")

            return f"Activity for {date}:\n" + "\n".join(results)

    except Exception as e:
        return f"Error: {e}"


# ============== Grafana Tools ==============

GRAFANA_URL = os.getenv("GRAFANA_URL", "http://localhost:3000")
GRAFANA_USER = os.getenv("GRAFANA_USER", "admin")
GRAFANA_PASSWORD = os.getenv("GRAFANA_PASSWORD", "")


@mcp.tool()
def get_health_metrics() -> str:
    """Get recent health metrics from Grafana (heart rate, sleep, stress, body battery)."""
    try:
        with httpx.Client(timeout=3.0) as client:
            resp = client.get(
                f"{GRAFANA_URL}/api/search",
                auth=(GRAFANA_USER, GRAFANA_PASSWORD),
            )

            if resp.status_code != 200:
                return f"Grafana auth error: {resp.status_code}"

            dashboards = resp.json()

            if not dashboards:
                return "No dashboards found in Grafana"

            result = "Available Grafana dashboards:\n"
            for d in dashboards[:5]:
                result += f"- {d.get('title', 'Unknown')} (uid: {d.get('uid')})\n"

            return result

    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout):
        return "Grafana не запущен. Используй start_grafana() чтобы запустить."
    except Exception as e:
        return f"Grafana error: {e}"


GRAFANA_COMPOSE_FILE = "/path/to/stats/docker-compose-stats.yml"


@mcp.tool()
def start_grafana() -> str:
    """Start Docker Desktop and Grafana via docker-compose. Returns status after attempting to start."""
    import subprocess
    import time

    # Check if Docker is running
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            timeout=5
        )
        docker_running = result.returncode == 0
    except:
        docker_running = False

    if not docker_running:
        # Try to start Docker Desktop
        try:
            subprocess.run(["open", "-a", "Docker"], check=True)
            return "🐳 Docker Desktop запускается... Подожди 30-60 секунд и попробуй снова."
        except:
            return "Не удалось запустить Docker Desktop. Открой его вручную."

    # Docker is running, start via docker-compose
    try:
        # Remove old containers if they exist (to avoid conflicts)
        subprocess.run(
            ["docker", "rm", "-f", "grafana", "prometheus"],
            capture_output=True,
            timeout=10
        )

        result = subprocess.run(
            ["docker-compose", "-f", GRAFANA_COMPOSE_FILE, "up", "-d"],
            capture_output=True,
            text=True,
            timeout=120,
            cwd="/path/to/stats"  # Run from compose file directory
        )

        if result.returncode != 0:
            return f"docker-compose ошибка: {result.stderr}"

        time.sleep(3)

        # Check if Grafana is running
        check = subprocess.run(
            ["docker", "ps", "--filter", "name=grafana", "--format", "{{.Status}}"],
            capture_output=True,
            text=True,
            timeout=5
        )

        if check.stdout.strip():
            return f"✅ Grafana + Prometheus запущены: {check.stdout.strip()}"
        else:
            return "docker-compose выполнен, но Grafana не запустился. Проверь docker-compose logs"

    except subprocess.TimeoutExpired:
        return "Таймаут при запуске docker-compose"
    except Exception as e:
        return f"Ошибка: {e}"


@mcp.tool()
def get_sleep_data(days: int = 7) -> str:
    """Get sleep data from the last N days. Returns duration and quality if available."""
    try:
        with httpx.Client(timeout=3.0) as client:
            resp = client.get(
                f"{GRAFANA_URL}/api/health",
                auth=(GRAFANA_USER, GRAFANA_PASSWORD),
            )
            if resp.status_code != 200:
                return "Grafana не доступен"
    except:
        return "Grafana не запущен — данные о сне недоступны"

    return f"Sleep data: настрой GRAFANA_SLEEP_QUERY в .env для запроса данных о сне за {days} дней."


# ============== Obsidian Tools ==============

OBSIDIAN_DIR = Path(os.getenv("OBSIDIAN_DAILY_DIR", "~/Documents/Obsidian/Daily")).expanduser()


@mcp.tool()
def read_today_note() -> str:
    """Read today's Obsidian daily note."""
    today = datetime.now().strftime("%Y-%m-%d")
    note_path = OBSIDIAN_DIR / f"{today}.md"

    if note_path.exists():
        return note_path.read_text()
    return f"No note for today ({today})"


@mcp.tool()
def read_note(date: str) -> str:
    """Read Obsidian note for a specific date (format: YYYY-MM-DD)."""
    note_path = OBSIDIAN_DIR / f"{date}.md"

    if note_path.exists():
        return note_path.read_text()
    return f"No note for {date}"


@mcp.tool()
def get_recent_notes(days: int = 7) -> str:
    """Get list of recent Obsidian notes with their frontmatter."""
    results = []
    today = datetime.now()

    for i in range(days):
        date = today - timedelta(days=i)
        date_str = date.strftime("%Y-%m-%d")
        note_path = OBSIDIAN_DIR / f"{date_str}.md"

        if note_path.exists():
            content = note_path.read_text()
            # Extract frontmatter
            if content.startswith("---"):
                parts = content.split("---", 2)
                if len(parts) >= 2:
                    results.append(f"### {date_str}\n{parts[1].strip()}")
                else:
                    results.append(f"### {date_str}\n(no frontmatter)")
            else:
                results.append(f"### {date_str}\n(no frontmatter)")

    if not results:
        return "No recent notes found"

    return "\n\n".join(results)


@mcp.tool()
def append_to_today_note(text: str) -> str:
    """Append text to today's Obsidian daily note. Creates note if doesn't exist."""
    today = datetime.now().strftime("%Y-%m-%d")
    note_path = OBSIDIAN_DIR / f"{today}.md"

    OBSIDIAN_DIR.mkdir(parents=True, exist_ok=True)

    if note_path.exists():
        content = note_path.read_text()
        content += f"\n\n{text}"
    else:
        content = f"""---
mood:
productivity:
sport:
---

{text}
"""

    note_path.write_text(content)
    return f"Appended to {today}.md"


@mcp.tool()
def save_insight(insight: str) -> str:
    """Save a dry fact/insight to today's Obsidian note under ## Инсайты section.

    Use this for objective observations like:
    - SpO2 90% — дневная гипоксия
    - Стресс коррелирует с экранами
    - Body Battery 24→83 за ночь
    """
    today = datetime.now().strftime("%Y-%m-%d")
    note_path = OBSIDIAN_DIR / f"{today}.md"

    OBSIDIAN_DIR.mkdir(parents=True, exist_ok=True)

    if note_path.exists():
        content = note_path.read_text()
    else:
        content = f"""---
mood:
productivity:
sport:
---

"""

    # Check if ## Инсайты section exists
    if "## Инсайты" in content:
        # Append to existing section
        lines = content.split("\n")
        new_lines = []
        found_section = False
        inserted = False

        for i, line in enumerate(lines):
            new_lines.append(line)
            if line.strip() == "## Инсайты":
                found_section = True
            elif found_section and not inserted:
                # Insert after ## Инсайты header
                new_lines.append(f"- {insight}")
                inserted = True

        content = "\n".join(new_lines)
    else:
        # Create new section at the end
        content += f"\n## Инсайты\n- {insight}\n"

    note_path.write_text(content)
    return f"Saved insight to {today}.md"


@mcp.tool()
def append_to_note(date: str, text: str) -> str:
    """Append text to Obsidian note for specific date (YYYY-MM-DD)."""
    note_path = OBSIDIAN_DIR / f"{date}.md"

    OBSIDIAN_DIR.mkdir(parents=True, exist_ok=True)

    if note_path.exists():
        content = note_path.read_text()
        content += f"\n\n{text}"
    else:
        content = f"""---
mood:
productivity:
sport:
---

{text}
"""

    note_path.write_text(content)
    return f"Appended to {date}.md"


@mcp.tool()
def update_note_frontmatter(date: str, mood: str = "", productivity: str = "", sport: str = "") -> str:
    """Update frontmatter fields (mood, productivity, sport) in Obsidian note."""
    note_path = OBSIDIAN_DIR / f"{date}.md"

    if not note_path.exists():
        return f"Note {date}.md not found"

    content = note_path.read_text()

    if not content.startswith("---"):
        return "Note has no frontmatter"

    lines = content.split("\n")
    new_lines = []
    in_frontmatter = False

    for line in lines:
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

    updated = []
    if mood:
        updated.append(f"mood={mood}")
    if productivity:
        updated.append(f"productivity={productivity}")
    if sport:
        updated.append(f"sport={sport}")

    return f"Updated {date}.md: {', '.join(updated)}"


# ============== Twitter Tools ==============

import sys
sys.path.insert(0, str(ROOT_DIR / "scripts"))
from twitter import post_tweet as _post_tweet, reply_to_tweet as _reply_to_tweet, get_my_tweets as _get_my_tweets, delete_tweet as _delete_tweet


@mcp.tool()
def post_tweet(text: str) -> str:
    """Post a tweet to Twitter. Returns tweet URL on success.

    Args:
        text: Tweet text (max 280 characters)
    """
    result = _post_tweet(text)
    if result.get("success"):
        return f"✅ Твит опубликован: {result['url']}"
    return f"❌ Ошибка: {result.get('error')}"


@mcp.tool()
def reply_to_tweet(text: str, tweet_id: str) -> str:
    """Reply to an existing tweet.

    Args:
        text: Reply text (max 280 characters)
        tweet_id: ID of the tweet to reply to
    """
    result = _reply_to_tweet(text, tweet_id)
    if result.get("success"):
        return f"✅ Ответ опубликован: {result['url']}"
    return f"❌ Ошибка: {result.get('error')}"


@mcp.tool()
def get_my_tweets(count: int = 10) -> str:
    """Get recent tweets from my Twitter account.

    Args:
        count: Number of tweets to fetch (max 100)
    """
    result = _get_my_tweets(count)
    if not result.get("success"):
        return f"❌ Ошибка: {result.get('error')}"

    output = [f"@{result['user']} — последние {result['count']} твитов:\n"]
    for t in result["tweets"]:
        metrics = t.get("metrics", {})
        likes = metrics.get("like_count", 0)
        rts = metrics.get("retweet_count", 0)
        output.append(f"- {t['text'][:100]}{'...' if len(t['text']) > 100 else ''}")
        output.append(f"  ❤️ {likes} 🔁 {rts} | {t['url']}\n")

    return "\n".join(output)


@mcp.tool()
def delete_tweet(tweet_id: str) -> str:
    """Delete a tweet by ID.

    Args:
        tweet_id: ID of the tweet to delete
    """
    result = _delete_tweet(tweet_id)
    if result.get("success"):
        return f"✅ Твит удалён: {result['deleted_tweet_id']}"
    return f"❌ Ошибка: {result.get('error')}"


# ============== Daily Summary Tools ==============

SUMMARIES_DIR = ROOT_DIR / "data" / "daily_summaries"


@mcp.tool()
def get_today_summary() -> str:
    """Get today's daily summary if it exists."""
    today = datetime.now().strftime("%Y-%m-%d")
    summary_path = SUMMARIES_DIR / f"{today}.md"

    if summary_path.exists():
        return summary_path.read_text()
    return f"No summary for today ({today})"


@mcp.tool()
def get_summary(date: str) -> str:
    """Get daily summary for a specific date."""
    summary_path = SUMMARIES_DIR / f"{date}.md"

    if summary_path.exists():
        return summary_path.read_text()
    return f"No summary for {date}"


@mcp.tool()
def generate_daily_summary(date: str = "") -> str:
    """Generate daily summary by collecting data from all sources.

    Gathers:
    - ActivityWatch screen time by app
    - TickTick tasks (completed, overdue, pending)
    - Obsidian daily note
    - Health metrics from Grafana (if available)

    Args:
        date: Date in YYYY-MM-DD format. Defaults to today.

    Returns structured data for analysis. Use this when user asks for daily review.
    """
    if not date:
        date = datetime.now().strftime("%Y-%m-%d")

    sections = [f"# Daily Data for {date}\n"]

    # 1. ActivityWatch
    sections.append("## Screen Time (ActivityWatch)")
    try:
        activity = get_activity_for_date(date) if date != datetime.now().strftime("%Y-%m-%d") else get_today_activity()
        sections.append(activity)
    except Exception as e:
        sections.append(f"Error: {e}")

    # 2. TickTick Tasks (for context)
    sections.append("\n## Tasks (TickTick)")
    try:
        tasks = get_tasks(limit=15)
        sections.append(tasks)
    except Exception as e:
        sections.append(f"Error: {e}")

    # 3. Obsidian Note
    sections.append("\n## Daily Note (Obsidian)")
    try:
        note = read_note(date) if date != datetime.now().strftime("%Y-%m-%d") else read_today_note()
        if "No note for" not in note:
            sections.append(note)
        else:
            sections.append("No note for this day")
    except Exception as e:
        sections.append(f"Error: {e}")

    # 4. Health Metrics
    sections.append("\n## Health Metrics (Grafana)")
    try:
        health = get_health_metrics()
        sections.append(health)
    except Exception as e:
        sections.append(f"Error: {e}")

    # 5. Context (experiments, patterns)
    sections.append("\n## Active Experiments")
    try:
        experiments = get_active_experiments()
        sections.append(experiments)
    except Exception as e:
        sections.append(f"Error: {e}")

    return "\n".join(sections)


@mcp.tool()
def save_daily_summary(date: str, summary: str) -> str:
    """Save generated daily summary to file.

    Args:
        date: Date in YYYY-MM-DD format
        summary: The summary text to save
    """
    SUMMARIES_DIR.mkdir(parents=True, exist_ok=True)
    summary_path = SUMMARIES_DIR / f"{date}.md"

    content = f"""---
date: {date}
type: daily-summary
---

{summary}
"""
    summary_path.write_text(content)
    return f"✅ Summary saved to {summary_path}"


if __name__ == "__main__":
    mcp.run()

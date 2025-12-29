#!/usr/bin/env python3
"""TickTick integration for PersonalOS.

Provides functions to fetch tasks from TickTick for daily reviews.
"""

import os
import json
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

TICKTICK_API_BASE = "https://api.ticktick.com/open/v1"
TICKTICK_API_KEY = os.getenv("TICKTICK_API_KEY")

HEADERS = {
    "Authorization": f"Bearer {TICKTICK_API_KEY}",
    "Content-Type": "application/json",
}


def get_projects() -> list[dict]:
    """Get all projects from TickTick."""
    url = f"{TICKTICK_API_BASE}/project"
    with httpx.Client() as client:
        response = client.get(url, headers=HEADERS)
        response.raise_for_status()
        return response.json()


def get_project_data(project_id: str) -> dict:
    """Get project details including all tasks."""
    url = f"{TICKTICK_API_BASE}/project/{project_id}/data"
    with httpx.Client() as client:
        response = client.get(url, headers=HEADERS)
        response.raise_for_status()
        return response.json()


def get_all_tasks() -> list[dict]:
    """Get all active tasks from all projects."""
    projects = get_projects()
    all_tasks = []

    for project in projects:
        project_data = get_project_data(project["id"])
        tasks = project_data.get("tasks", [])
        for task in tasks:
            task["_project_name"] = project.get("name", "Unknown")
            task["_project_id"] = project["id"]
        all_tasks.extend(tasks)

    return all_tasks


def get_completed_tasks(days: int = 7) -> list[dict]:
    """Get completed tasks from the last N days.

    Note: TickTick Open API doesn't have a direct endpoint for completed tasks.
    This returns tasks that have status=2 (completed) from project data.
    """
    projects = get_projects()
    completed = []
    cutoff = datetime.now() - timedelta(days=days)

    for project in projects:
        project_data = get_project_data(project["id"])
        tasks = project_data.get("tasks", [])

        for task in tasks:
            # Status 2 = completed
            if task.get("status") == 2:
                # Check completion date if available
                completed_time = task.get("completedTime")
                if completed_time:
                    try:
                        # Parse ISO format
                        completed_dt = datetime.fromisoformat(
                            completed_time.replace("Z", "+00:00")
                        )
                        if completed_dt.replace(tzinfo=None) < cutoff:
                            continue
                    except (ValueError, TypeError):
                        pass

                task["_project_name"] = project.get("name", "Unknown")
                task["_project_id"] = project["id"]
                completed.append(task)

    return completed


def format_task(task: dict) -> str:
    """Format a single task for display."""
    title = task.get("title", "Untitled")
    project = task.get("_project_name", "")
    priority = task.get("priority", 0)
    due_date = task.get("dueDate", "")

    priority_markers = {0: "", 1: "!", 3: "!!", 5: "!!!"}
    priority_str = priority_markers.get(priority, "")

    parts = []
    if priority_str:
        parts.append(f"[{priority_str}]")
    parts.append(title)
    if project:
        parts.append(f"({project})")
    if due_date:
        try:
            dt = datetime.fromisoformat(due_date.replace("Z", "+00:00"))
            parts.append(f"— due {dt.strftime('%Y-%m-%d')}")
        except (ValueError, TypeError):
            pass

    return " ".join(parts)


def get_upcoming_tasks(days_ahead: int = 7) -> list[dict]:
    """Get tasks due today or in the next N days."""
    tasks = get_all_tasks()
    now = datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    cutoff = today + timedelta(days=days_ahead + 1)

    upcoming = []
    for task in tasks:
        if task.get("status") == 2:  # Skip completed
            continue

        due_date = task.get("dueDate")
        if not due_date:
            continue

        try:
            due_dt = datetime.fromisoformat(due_date.replace("Z", "+00:00"))
            due_dt = due_dt.replace(tzinfo=None)

            if due_dt < cutoff:
                task["_due_dt"] = due_dt
                upcoming.append(task)
        except (ValueError, TypeError):
            continue

    # Sort by due date
    upcoming.sort(key=lambda t: t.get("_due_dt", datetime.max))
    return upcoming


def get_tasks_summary() -> str:
    """Get a formatted summary of relevant tasks for Claude."""
    output = []
    now = datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = today + timedelta(days=1)

    try:
        upcoming = get_upcoming_tasks(days_ahead=7)

        # Split into overdue, today, and upcoming
        overdue = []
        due_today = []
        due_soon = []

        for task in upcoming:
            due_dt = task.get("_due_dt")
            if due_dt < today:
                overdue.append(task)
            elif due_dt < tomorrow:
                due_today.append(task)
            else:
                due_soon.append(task)

        # Overdue
        if overdue:
            output.append("## ⚠️ Просрочено\n")
            for task in overdue:
                output.append(f"- {format_task(task)}")
            output.append("")

        # Today
        if due_today:
            output.append("## 📅 На сегодня\n")
            for task in due_today:
                output.append(f"- {format_task(task)}")
            output.append("")

        # Upcoming week
        if due_soon:
            output.append("## 🗓 Ближайшие 7 дней\n")
            for task in due_soon:
                output.append(f"- {format_task(task)}")
            output.append("")

        if not overdue and not due_today and not due_soon:
            output.append("Нет задач с дедлайнами на ближайшую неделю.\n")

    except Exception as e:
        output.append(f"Error fetching tasks: {e}\n")

    # Recently completed
    output.append("## ✅ Выполнено (7 дней)\n")
    try:
        completed = get_completed_tasks(days=7)
        if completed:
            for task in completed:
                output.append(f"- {format_task(task)}")
        else:
            output.append("Нет выполненных задач за последние 7 дней.")
    except Exception as e:
        output.append(f"Error: {e}")

    return "\n".join(output)


def get_tasks_json() -> str:
    """Get tasks as JSON for programmatic use."""
    try:
        active = get_all_tasks()
        completed = get_completed_tasks(days=7)
        return json.dumps({
            "active": [t for t in active if t.get("status") != 2],
            "completed": completed,
        }, indent=2, default=str)
    except Exception as e:
        return json.dumps({"error": str(e)})


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="TickTick tasks for PersonalOS")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--projects", action="store_true", help="List projects only")
    args = parser.parse_args()

    if args.projects:
        projects = get_projects()
        for p in projects:
            print(f"- {p['name']} (id: {p['id']})")
    elif args.json:
        print(get_tasks_json())
    else:
        print(get_tasks_summary())

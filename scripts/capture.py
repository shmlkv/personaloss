#!/usr/bin/env python3
"""Capture screenshots from ActivityWatch and Grafana dashboards."""

import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Config
SCRIPT_DIR = Path(__file__).parent
ROOT_DIR = SCRIPT_DIR.parent
SCREENSHOTS_DIR = ROOT_DIR / "data" / "screenshots"
TODAY = datetime.now().strftime("%Y-%m-%d")
# Use today's data (ActivityWatch shows current day)
ANALYSIS_DATE = TODAY

# Get hostname for ActivityWatch URL
HOSTNAME = os.getenv("ACTIVITYWATCH_HOSTNAME", "localhost")

# URLs for today's data
URLS = {
    "activitywatch": f"http://localhost:5600/#/activity/{HOSTNAME}/view/?date={ANALYSIS_DATE}",
    "grafana": os.getenv("GRAFANA_DASHBOARD_URL", "http://localhost:3000/d/dashboard/stats?from=now-1d&to=now"),
}

GRAFANA_AUTH = (
    os.getenv("GRAFANA_USER", "admin"),
    os.getenv("GRAFANA_PASSWORD", "")
)


def capture_with_playwright():
    """Use playwright to capture screenshots."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Installing playwright...")
        subprocess.run([sys.executable, "-m", "pip", "install", "playwright"], check=True)
        subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
        from playwright.sync_api import sync_playwright

    SCREENSHOTS_DIR.mkdir(exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ActivityWatch - capture today (script runs at end of day)
        print("Capturing ActivityWatch...")
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.goto(f"http://localhost:5600/#/activity/{HOSTNAME}/view/", wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(3000)  # Let charts render

        aw_path = SCREENSHOTS_DIR / f"{TODAY}-activitywatch.png"
        page.screenshot(path=str(aw_path), full_page=False)
        print(f"  Saved: {aw_path}")
        page.close()

        # Grafana (with auth)
        print("Capturing Grafana...")
        page = browser.new_page(viewport={"width": 1400, "height": 900})

        # Login to Grafana
        page.goto("http://localhost:3000/login", wait_until="networkidle", timeout=30000)
        page.fill('input[name="user"]', GRAFANA_AUTH[0])
        page.fill('input[name="password"]', GRAFANA_AUTH[1])
        page.click('button[type="submit"]')
        page.wait_for_timeout(2000)

        # Go to dashboard
        page.goto(URLS["grafana"], wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(3000)  # Let panels load
        grafana_path = SCREENSHOTS_DIR / f"{TODAY}-grafana.png"
        page.screenshot(path=str(grafana_path), full_page=False)
        print(f"  Saved: {grafana_path}")

        browser.close()

    return {
        "activitywatch": str(aw_path),
        "grafana": str(grafana_path),
    }


def get_obsidian_note(date=None):
    """Read Obsidian daily note for given date."""
    if date is None:
        date = ANALYSIS_DATE
    obsidian_dir = Path(os.getenv("OBSIDIAN_DAILY_DIR", "~/Documents/Obsidian/Daily")).expanduser()
    obsidian_path = obsidian_dir / f"{date}.md"
    if obsidian_path.exists():
        return obsidian_path.read_text()
    return None


if __name__ == "__main__":
    print(f"Capturing data for {ANALYSIS_DATE} (today)...\n")

    screenshots = capture_with_playwright()
    obsidian = get_obsidian_note()

    print(f"\nScreenshots saved:")
    for name, path in screenshots.items():
        print(f"  {name}: {path}")

    if obsidian:
        print(f"\nObsidian note found ({len(obsidian)} chars)")
    else:
        print("\nNo Obsidian note for today")

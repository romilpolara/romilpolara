"""Fetch GitHub contribution calendar without a token and save structured JSON.

Scrapes https://github.com/users/<username>/contributions and extracts daily
counts, contribution levels, streaks, best day, and monthly totals into
data/contributions.json.

Usage:
    python scripts/fetch_contributions.py
    python scripts/fetch_contributions.py --username romilpolara
"""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

DEFAULT_USERNAME = "romilpolara"
COUNT_RE = re.compile(r"^(\d+)\s+contribution", re.IGNORECASE)
TOTAL_RE = re.compile(r"([\d,]+)\s+contribution", re.IGNORECASE)


def parse_tooltip_count(text: str, level: int) -> int:
    """Extract numeric contribution count from GitHub's tooltip string."""
    cleaned = text.strip()
    if cleaned.lower().startswith("no contribution"):
        return 0
    match = COUNT_RE.match(cleaned)
    if match:
        return int(match.group(1))
    # Fallback heuristic if tooltip markup ever omits the number
    return level


def compute_streaks(days: list[dict[str, object]], today: date) -> tuple[int, int]:
    """Compute (current_streak, longest_streak) from chronologically sorted days."""
    longest = 0
    running = 0
    for day in days:
        if int(day["count"]) > 0:
            running += 1
            if running > longest:
                longest = running
        else:
            running = 0

    by_date = {str(d["date"]): int(d["count"]) for d in days}
    # Current streak may end today or yesterday if today has 0 commits so far
    current = 0
    cursor = today
    if by_date.get(cursor.isoformat(), 0) == 0:
        yesterday = date.fromordinal(cursor.toordinal() - 1)
        if by_date.get(yesterday.isoformat(), 0) > 0:
            cursor = yesterday

    while by_date.get(cursor.isoformat(), 0) > 0:
        current += 1
        cursor = date.fromordinal(cursor.toordinal() - 1)

    return current, longest


def fetch_contributions(username: str) -> dict[str, object]:
    """Fetch and parse GitHub's public contributions HTML fragment."""
    url = f"https://github.com/users/{username}/contributions"
    resp = requests.get(
        url,
        headers={
            "User-Agent": f"{username}-profile-heatmap/1.0",
            "Accept": "text/html",
        },
        timeout=20,
    )
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")

    tooltips: dict[str, str] = {}
    for tip in soup.select("tool-tip[for]"):
        target_id = tip.get("for")
        if target_id:
            tooltips[str(target_id)] = tip.get_text(" ", strip=True)

    days: list[dict[str, object]] = []
    for cell in soup.select("td[data-date]"):
        day_str = cell.get("data-date")
        if not day_str:
            continue
        level = int(cell.get("data-level") or 0)
        cell_id = str(cell.get("id") or "")
        tip_text = tooltips.get(cell_id, "")
        count = parse_tooltip_count(tip_text, level)
        days.append(
            {
                "date": str(day_str),
                "count": count,
                "level": level,
            }
        )

    days.sort(key=lambda d: str(d["date"]))

    header = soup.find("h2")
    header_total: int | None = None
    if header:
        match = TOTAL_RE.search(header.get_text(" ", strip=True))
        if match:
            header_total = int(match.group(1).replace(",", ""))

    computed_total = sum(int(d["count"]) for d in days)
    total_contributions = header_total if header_total is not None else computed_total

    today = datetime.now(timezone.utc).date()
    current_streak, longest_streak = compute_streaks(days, today)

    best_day = max(days, key=lambda d: (int(d["count"]), str(d["date"])), default=None)
    active_days = sum(1 for d in days if int(d["count"]) > 0)

    monthly_totals: dict[str, int] = defaultdict(int)
    for d in days:
        month_key = str(d["date"])[:7]
        monthly_totals[month_key] += int(d["count"])

    return {
        "username": username,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total_contributions": total_contributions,
        "computed_total": computed_total,
        "active_days": active_days,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "best_day": best_day,
        "monthly_totals": dict(sorted(monthly_totals.items())),
        "days": days,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch GitHub contributions into JSON.")
    parser.add_argument(
        "-u",
        "--username",
        default=os.environ.get("GITHUB_USERNAME", DEFAULT_USERNAME),
        help=f"GitHub username (default: {DEFAULT_USERNAME})",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("data/contributions.json"),
        help="Output JSON path (default: data/contributions.json)",
    )
    args = parser.parse_args()

    payload = fetch_contributions(args.username)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        f"Saved {len(payload['days'])} days for {args.username} "
        f"({payload['total_contributions']} contributions) -> {args.output}"
    )


if __name__ == "__main__":
    main()

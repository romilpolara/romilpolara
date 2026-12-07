"""Fetch GitHub contributions and public repository telemetry without a token.

Scrapes:
- https://github.com/users/<username>/contributions
- https://github.com/<username>?tab=repositories

Writes data/contributions.json with daily cells, streaks, best day, monthly
totals, source repo breakdown, and language percentages.

Usage:
    python scripts/fetch_contributions.py
    python scripts/fetch_contributions.py --username romilpolara
"""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter, defaultdict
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


def fetch_repositories(username: str, headers: dict[str, str]) -> dict[str, object]:
    """Scrape public repository list and compute source-repo language breakdown."""
    url = f"https://github.com/{username}?tab=repositories"
    resp = requests.get(url, headers=headers, timeout=20)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    repos: list[dict[str, object]] = []
    for li in soup.select("#user-repositories-list li"):
        link = li.select_one("h3 a")
        if not link:
            continue
        name = link.get_text(strip=True)
        href = str(link.get("href") or f"/{username}/{name}")
        is_fork = "Forked from" in li.get_text(" ")
        lang_el = li.select_one('span[itemprop="programmingLanguage"]')
        lang = lang_el.get_text(strip=True) if lang_el else ""
        desc_el = li.select_one('p[itemprop="description"]')
        desc = desc_el.get_text(" ", strip=True) if desc_el else ""
        repos.append(
            {
                "name": name,
                "url": f"https://github.com{href}" if href.startswith("/") else href,
                "fork": is_fork,
                "language": lang,
                "description": desc,
            }
        )

    source_repos = [r for r in repos if not r["fork"]]
    lang_counts = Counter(str(r["language"]) for r in source_repos if r["language"])
    total_lang = sum(lang_counts.values()) or 1
    languages = [
        {
            "name": lang,
            "count": count,
            "pct": round(count * 100.0 / total_lang, 1),
        }
        for lang, count in lang_counts.most_common()
    ]

    return {
        "total_public_repos": len(repos),
        "source_repos_count": len(source_repos),
        "fork_repos_count": len(repos) - len(source_repos),
        "languages": languages,
        "repositories": repos,
    }


def fetch_contributions(username: str) -> dict[str, object]:
    """Fetch and parse GitHub's public contributions + repositories HTML."""
    headers = {
        "User-Agent": f"{username}-profile-telemetry/2.0",
        "Accept": "text/html",
    }

    contrib_url = f"https://github.com/users/{username}/contributions"
    resp = requests.get(contrib_url, headers=headers, timeout=20)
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
    weekday_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    weekday_totals: dict[str, int] = {name: 0 for name in weekday_names}
    for d in days:
        month_key = str(d["date"])[:7]
        count = int(d["count"])
        monthly_totals[month_key] += count
        dt = date.fromisoformat(str(d["date"]))
        weekday_totals[weekday_names[dt.weekday()]] += count

    repo_telemetry = fetch_repositories(username, headers)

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
        "weekday_totals": weekday_totals,
        **repo_telemetry,
        "days": days,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch GitHub contributions and repos into JSON.")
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
        f"Saved {len(payload['days'])} days, {payload['total_public_repos']} repos "
        f"({payload['total_contributions']} contributions) -> {args.output}"
    )


if __name__ == "__main__":
    main()

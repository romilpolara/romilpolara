"""Fetch GitHub contributions, repos, and live recent activity without a token.

Scrapes:
- https://github.com/users/<username>/contributions
- https://github.com/<username>?tab=repositories
- https://github.com/<username>.atom (plus public Events API & local git log)

Timestamps are normalized to IST (UTC+05:30) and events are sorted strictly
newest-first, filtering out automated `[skip ci]` telemetry commits.

Usage:
    python scripts/fetch_contributions.py
    python scripts/fetch_contributions.py --username romilpolara
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

DEFAULT_USERNAME = "romilpolara"
IST = timezone(timedelta(hours=5, minutes=30))
COUNT_RE = re.compile(r"^(\d+)\s+contribution", re.IGNORECASE)
TOTAL_RE = re.compile(r"([\d,]+)\s+contribution", re.IGNORECASE)


def parse_iso_dt(raw: str) -> datetime:
    """Parse ISO/GitHub timestamp strings into timezone-aware UTC datetime."""
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    # Handle Atom format like "2026-12-07 08:08:32 -0800"
    for fmt in ("%Y-%m-%d %H:%M:%S %z", "%Y-%m-%d %H:%M:%S UTC"):
        try:
            dt = datetime.strptime(text, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except ValueError:
            pass
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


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


def is_bot_telemetry_commit(text: str) -> bool:
    """Ignore automated telemetry refresh commits so real work stays visible."""
    lower = text.lower()
    return "[skip ci]" in lower or "chore: refresh contribution graph" in lower


def fetch_atom_events(username: str, headers: dict[str, str]) -> list[dict[str, object]]:
    """Parse GitHub public Atom feed into timestamped event dicts."""
    url = f"https://github.com/{username}.atom"
    try:
        resp = requests.get(url, headers=headers, timeout=20)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
    except Exception:
        return []

    ns = {"a": "http://www.w3.org/2005/Atom"}
    events: list[dict[str, object]] = []
    for entry in root.findall("a:entry", ns)[:15]:
        upd_el = entry.find("a:updated", ns)
        pub_el = entry.find("a:published", ns)
        title_el = entry.find("a:title", ns)
        content_el = entry.find("a:content", ns)

        raw_ts = ""
        if upd_el is not None and upd_el.text:
            raw_ts = upd_el.text
        elif pub_el is not None and pub_el.text:
            raw_ts = pub_el.text

        try:
            dt_utc = parse_iso_dt(raw_ts)
        except Exception:
            continue

        title = " ".join((title_el.text or "").split()) if title_el is not None else ""
        detail = ""
        if content_el is not None and content_el.text:
            detail = BeautifulSoup(content_el.text, "html.parser").get_text(" ", strip=True)

        if is_bot_telemetry_commit(title + " " + detail):
            continue

        lower = (title + " " + detail).lower()
        if "merged" in lower:
            kind = "MERGE"
        elif "opened" in lower:
            kind = "PR"
        elif "pushed" in lower or "commit" in lower:
            kind = "PUSH"
        elif "created" in lower:
            kind = "BRANCH"
        elif "deleted" in lower:
            kind = "CLEAN"
        elif "starred" in lower:
            kind = "STAR"
        else:
            kind = "EVENT"

        summary = detail or title
        prefix = f"{username} "
        if summary.lower().startswith(prefix.lower()):
            summary = summary[len(prefix) :]
        summary = re.sub(
            r"\s*·\s*[A-Za-z]+\s+\d{1,2},\s+\d{4}\s+\d{1,2}:\d{2}\s*",
            " · ",
            summary,
        )
        summary = " ".join(summary.split())

        dt_ist = dt_utc.astimezone(IST)
        events.append(
            {
                "ts": dt_utc.timestamp(),
                "date": dt_ist.strftime("%Y-%m-%d"),
                "time_ist": dt_ist.strftime("%m-%d %H:%M"),
                "kind": kind,
                "title": title,
                "summary": summary[:140],
            }
        )
    return events


def fetch_api_events(username: str, headers: dict[str, str]) -> list[dict[str, object]]:
    """Fetch public events from GitHub REST API (uses GITHUB_TOKEN if present)."""
    api_headers = {**headers, "Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        api_headers["Authorization"] = f"Bearer {token}"

    try:
        resp = requests.get(
            f"https://api.github.com/users/{username}/events/public?per_page=15",
            headers=api_headers,
            timeout=15,
        )
        if resp.status_code != 200:
            return []
        raw_events = resp.json()
    except Exception:
        return []

    events: list[dict[str, object]] = []
    for ev in raw_events:
        if not isinstance(ev, dict):
            continue
        ev_type = str(ev.get("type") or "")
        repo = str((ev.get("repo") or {}).get("name") or "")
        created = str(ev.get("created_at") or "")
        payload = ev.get("payload") or {}
        try:
            dt_utc = parse_iso_dt(created)
        except Exception:
            continue

        kind = "EVENT"
        summary = f"{ev_type} in {repo}"
        if ev_type == "PushEvent":
            kind = "PUSH"
            ref = str(payload.get("ref") or "").replace("refs/heads/", "") or "main"
            commits = payload.get("commits") or []
            msg = str(commits[-1].get("message") or "").splitlines()[0] if commits else ""
            sha = str(commits[-1].get("sha") or "")[:7] if commits else ""
            if is_bot_telemetry_commit(msg):
                continue
            detail = f" · {sha} {msg}".strip() if msg else ""
            summary = f"pushed to {ref} in {repo}{detail}"
        elif ev_type == "PullRequestEvent":
            action = str(payload.get("action") or "updated")
            pr = payload.get("pull_request") or {}
            num = pr.get("number") or ""
            title = str(pr.get("title") or "")
            merged = bool(pr.get("merged"))
            kind = "MERGE" if merged else "PR"
            verb = "merged" if merged else action
            summary = f"{verb} {repo}#{num} · {title}".strip()
        elif ev_type == "CreateEvent":
            kind = "BRANCH"
            ref_type = str(payload.get("ref_type") or "branch")
            ref = str(payload.get("ref") or "")
            summary = f"created {ref_type} {ref} in {repo}".strip()
        elif ev_type == "DeleteEvent":
            kind = "CLEAN"
            ref = str(payload.get("ref") or "")
            summary = f"deleted branch {ref} in {repo}".strip()
        elif ev_type == "WatchEvent":
            kind = "STAR"
            summary = f"starred {repo}"
        else:
            continue

        if is_bot_telemetry_commit(summary):
            continue

        dt_ist = dt_utc.astimezone(IST)
        events.append(
            {
                "ts": dt_utc.timestamp(),
                "date": dt_ist.strftime("%Y-%m-%d"),
                "time_ist": dt_ist.strftime("%m-%d %H:%M"),
                "kind": kind,
                "title": summary,
                "summary": summary[:140],
            }
        )
    return events


def fetch_local_git_events(username: str) -> list[dict[str, object]]:
    """Include recent non-bot commits from the local repo so current pushes appear immediately."""
    try:
        out = subprocess.check_output(
            ["git", "log", "-n", "6", "--format=%h|%cI|%s"],
            text=True,
            timeout=5,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return []

    events: list[dict[str, object]] = []
    for line in out.splitlines():
        parts = line.split("|", 2)
        if len(parts) != 3:
            continue
        sha, iso_ts, msg = parts
        if is_bot_telemetry_commit(msg):
            continue
        try:
            dt_utc = parse_iso_dt(iso_ts)
        except Exception:
            continue
        dt_ist = dt_utc.astimezone(IST)
        events.append(
            {
                "ts": dt_utc.timestamp(),
                "date": dt_ist.strftime("%Y-%m-%d"),
                "time_ist": dt_ist.strftime("%m-%d %H:%M"),
                "kind": "PUSH",
                "title": f"pushed {username}/{username}",
                "summary": f"pushed to main in {username}/{username} · {sha} {msg}"[:140],
            }
        )
    return events


def fetch_recent_activity(username: str, headers: dict[str, str], limit: int = 6) -> list[dict[str, object]]:
    """Combine REST Events API, Atom feed, and local git log sorted newest-first."""
    combined = (
        fetch_api_events(username, headers)
        + fetch_atom_events(username, headers)
        + fetch_local_git_events(username)
    )
    # Sort newest first, preferring entries with commit messages/SHAs on ties
    combined.sort(
        key=lambda e: (float(e.get("ts") or 0.0), len(str(e.get("summary") or ""))),
        reverse=True,
    )

    deduped: list[dict[str, object]] = []
    seen_shas: set[str] = set()
    seen_slots: list[tuple[str, str, float]] = []
    repo_re = re.compile(r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)")
    sha_re = re.compile(r"\b([0-9a-f]{7})\b")

    for ev in combined:
        summary = str(ev.get("summary") or "")
        kind = str(ev.get("kind") or "EVENT")
        ts = float(ev.get("ts") or 0.0)

        sha_m = sha_re.search(summary)
        if sha_m:
            sha = sha_m.group(1)
            if sha in seen_shas:
                continue
            seen_shas.add(sha)

        repo_m = repo_re.search(summary)
        repo = repo_m.group(1).lower() if repo_m else ""
        # Collapse duplicate events for the same (kind, repo) within 120 seconds
        if repo and any(
            sk == kind and sr == repo and abs(sts - ts) <= 120.0
            for sk, sr, sts in seen_slots
        ):
            continue
        if repo:
            seen_slots.append((kind, repo, ts))

        deduped.append(
            {
                "date": ev["date"],
                "time_ist": ev["time_ist"],
                "kind": kind,
                "title": ev["title"],
                "summary": summary,
            }
        )
        if len(deduped) >= limit:
            break
    return deduped


def fetch_contributions(username: str) -> dict[str, object]:
    """Fetch and parse GitHub's public contributions + repositories + activity."""
    headers = {
        "User-Agent": f"{username}-profile-telemetry/2.1",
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

    now_utc = datetime.now(timezone.utc)
    now_ist = now_utc.astimezone(IST)
    current_streak, longest_streak = compute_streaks(days, now_ist.date())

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
    recent_activity = fetch_recent_activity(username, headers)

    return {
        "username": username,
        "fetched_at": now_utc.isoformat(),
        "fetched_at_ist": now_ist.strftime("%Y-%m-%d %H:%M IST"),
        "total_contributions": total_contributions,
        "computed_total": computed_total,
        "active_days": active_days,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "best_day": best_day,
        "monthly_totals": dict(sorted(monthly_totals.items())),
        "weekday_totals": weekday_totals,
        "recent_activity": recent_activity,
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
        f"Saved {len(payload['days'])} days, {payload['total_public_repos']} repos, "
        f"{len(payload['recent_activity'])} events ({payload['total_contributions']} contributions) -> {args.output}"
    )


if __name__ == "__main__":
    main()

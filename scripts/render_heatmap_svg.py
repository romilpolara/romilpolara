"""Render data/contributions.json into an animated GitHub-style heatmap SVG.

Includes peak-day callout ring, diagonal slide-down reveal, Less -> More legend,
and enriched streak/active-days stats footer.

Usage:
    python scripts/render_heatmap_svg.py
    STATIC=1 python scripts/render_heatmap_svg.py
"""

from __future__ import annotations

import argparse
import html
import json
import os
from datetime import date
from pathlib import Path

PALETTE = [
    "#161b22",  # 0: none
    "#0e4429",  # 1
    "#006d32",  # 2
    "#26a641",  # 3
    "#39d353",  # 4
    "#69f0a0",  # 5: neon top-end peak
]

MONTH_NAMES = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]


def pick_palette_index(level: int, count: int, peak_threshold: int) -> int:
    """Map GitHub level (0..4) plus peak count to our 6-stop green ramp."""
    clamped = max(0, min(4, level))
    if clamped == 4 and count > 0 and count >= peak_threshold:
        return 5
    return clamped


def organize_weeks(days: list[dict[str, object]]) -> list[list[dict[str, object] | None]]:
    """Group sorted day dicts into Sunday-start columns (up to 53 weeks)."""
    if not days:
        return []

    weeks: list[list[dict[str, object] | None]] = []
    current_week: list[dict[str, object] | None] = [None] * 7

    for entry in days:
        dt = date.fromisoformat(str(entry["date"]))
        dow = (dt.weekday() + 1) % 7
        if dow == 0 and any(current_week):
            weeks.append(current_week)
            current_week = [None] * 7
        current_week[dow] = entry

    if any(current_week):
        weeks.append(current_week)

    return weeks[-53:]


def build_svg(data: dict[str, object], static: bool = False) -> str:
    """Render the 53x7 rounded contribution grid with diagonal slide-down reveal."""
    days = list(data.get("days", []))
    weeks = organize_weeks(days)

    width = 860
    height = 226
    header_h = 32
    grid_x = 48
    grid_y = 66
    cell_size = 12
    cell_gap = 3
    step = cell_size + cell_gap

    font_family = (
        "'JetBrains Mono', 'SFMono-Regular', 'DejaVu Sans Mono', "
        "'Liberation Mono', 'Courier New', monospace"
    )

    best_day = data.get("best_day") or {}
    best_count = int(best_day.get("count") or 0) if isinstance(best_day, dict) else 0
    best_date = str(best_day.get("date") or "") if isinstance(best_day, dict) else ""
    peak_threshold = max(8, int(best_count * 0.75)) if best_count > 0 else 8

    # Month labels aligned to the week where each month starts
    month_labels: list[str] = []
    last_month = -1
    for w_idx, week in enumerate(weeks):
        first_day = next((d for d in week if d is not None), None)
        if not first_day:
            continue
        dt = date.fromisoformat(str(first_day["date"]))
        if dt.month != last_month and (w_idx > 0 or dt.day <= 7):
            x = grid_x + w_idx * step
            month_labels.append(
                f'  <text x="{x}" y="{grid_y - 10}" fill="#8b949e" '
                f'font-family="{font_family}" font-size="10.5">{MONTH_NAMES[dt.month - 1]}</text>'
            )
            last_month = dt.month

    # Weekday labels (Mon, Wed, Fri)
    weekday_labels = []
    for dow, label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        y = grid_y + dow * step + 9.5
        weekday_labels.append(
            f'  <text x="{grid_x - 8}" y="{y:.1f}" text-anchor="end" fill="#8b949e" '
            f'font-family="{font_family}" font-size="10">{label}</text>'
        )

    # Day cells + peak-day highlight ring
    cells_svg: list[str] = []
    peak_ring = ""
    for w_idx, week in enumerate(weeks):
        for dow, entry in enumerate(week):
            if entry is None:
                continue
            x = grid_x + w_idx * step
            y = grid_y + dow * step
            count = int(entry["count"])
            level = int(entry["level"])
            color = PALETTE[pick_palette_index(level, count, peak_threshold)]
            day_str = html.escape(str(entry["date"]))
            noun = "contribution" if count == 1 else "contributions"

            if static:
                anim = ""
            else:
                delay = (w_idx + dow) * 0.014
                anim = f' class="cell" style="animation-delay: {delay:.3f}s"'

            cells_svg.append(
                f'  <rect x="{x}" y="{y}" width="{cell_size}" height="{cell_size}" '
                f'rx="2.5" fill="{color}" stroke="#0d1117" stroke-opacity="0.35"{anim}>'
                f"<title>{count} {noun} on {day_str}</title></rect>"
            )

            if best_date and str(entry["date"]) == best_date and best_count > 0:
                ring_anim = "" if static else ' class="cell" style="animation-delay: 0.95s"'
                peak_ring = (
                    f'  <rect x="{x - 1.5}" y="{y - 1.5}" width="{cell_size + 3}" '
                    f'height="{cell_size + 3}" rx="3.5" fill="none" stroke="#69f0a0" '
                    f'stroke-width="1.3"{ring_anim} />'
                )

    footer_y = grid_y + 7 * step + 29
    total = int(data.get("total_contributions") or 0)
    active_days = int(data.get("active_days") or 0)
    current_streak = int(data.get("current_streak") or 0)
    longest_streak = int(data.get("longest_streak") or 0)
    username = html.escape(str(data.get("username") or "romilpolara"))
    synced_ist = html.escape(str(data.get("fetched_at_ist") or ""))

    stats_text = (
        f"{total:,} contributions · {active_days} active days · "
        f"streak: {current_streak}d (best {longest_streak}d)"
    )
    if synced_ist:
        stats_text += f" · {synced_ist}"

    legend_x = width - 48 - (len(PALETTE) * 15) - 38
    legend_parts = [
        f'  <text x="{legend_x - 8}" y="{footer_y}" text-anchor="end" fill="#8b949e" '
        f'font-family="{font_family}" font-size="10.5">Less</text>'
    ]
    for idx, swatch in enumerate(PALETTE):
        sx = legend_x + idx * 15
        legend_parts.append(
            f'  <rect x="{sx}" y="{footer_y - 9.5}" width="11" height="11" rx="2.2" fill="{swatch}" />'
        )
    legend_parts.append(
        f'  <text x="{legend_x + len(PALETTE) * 15 + 4}" y="{footer_y}" fill="#8b949e" '
        f'font-family="{font_family}" font-size="10.5">More</text>'
    )

    style_block = ""
    if not static:
        style_block = """  <style>
    @keyframes dropIn {
      from { opacity: 0; transform: translateY(-8px); }
      to   { opacity: 1; transform: translateY(0); }
    }
    .cell {
      opacity: 0;
      animation: dropIn 0.32s cubic-bezier(0.22, 1, 0.36, 1) forwards;
    }
  </style>
"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{username} GitHub contribution heatmap">
{style_block}  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="#0d1117" stroke="#30363d" />
  <path d="M 1 10.5 Q 1 1 10.5 1 L {width - 10.5} 1 Q {width - 1} 1 {width - 1} 10.5 L {width - 1} {header_h} L 1 {header_h} Z" fill="#161b22" />
  <line x1="1" y1="{header_h}" x2="{width - 1}" y2="{header_h}" stroke="#30363d" />
  <circle cx="18" cy="{header_h / 2}" r="5" fill="#ff5f56" />
  <circle cx="34" cy="{header_h / 2}" r="5" fill="#ffbd2e" />
  <circle cx="50" cy="{header_h / 2}" r="5" fill="#27c93f" />
  <text x="{width / 2}" y="{header_h / 2 + 4}" text-anchor="middle" fill="#8b949e" font-family="{font_family}" font-size="11.5">{username}@github: ~/contributions ({total:,} this year · peak {best_count} on {html.escape(best_date)})</text>
{chr(10).join(month_labels)}
{chr(10).join(weekday_labels)}
{chr(10).join(cells_svg)}
{peak_ring}
  <text x="{grid_x}" y="{footer_y}" fill="#8b949e" font-family="{font_family}" font-size="11">{stats_text}</text>
{chr(10).join(legend_parts)}
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Render contrib-heatmap.svg from JSON.")
    parser.add_argument(
        "-i",
        "--input",
        type=Path,
        default=Path("data/contributions.json"),
        help="Input JSON path (default: data/contributions.json)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("contrib-heatmap.svg"),
        help="Output SVG path (default: contrib-heatmap.svg)",
    )
    args = parser.parse_args()

    static = os.environ.get("STATIC", "").strip() in {"1", "true", "TRUE", "yes"}
    data = json.loads(args.input.read_text(encoding="utf-8"))
    svg = build_svg(data, static=static)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} ({len(data.get('days', []))} days, static={static})")


if __name__ == "__main__":
    main()

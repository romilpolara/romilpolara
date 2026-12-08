"""Render Monthly Commit Velocity & Weekday Cadence SVG from data/contributions.json.

Usage:
    python scripts/render_activity_pulse.py
    STATIC=1 python scripts/render_activity_pulse.py
"""

from __future__ import annotations

import argparse
import html
import json
import os
from datetime import date
from pathlib import Path

MONTH_SHORT = {
    "01": "Jan",
    "02": "Feb",
    "03": "Mar",
    "04": "Apr",
    "05": "May",
    "06": "Jun",
    "07": "Jul",
    "08": "Aug",
    "09": "Sep",
    "10": "Oct",
    "11": "Nov",
    "12": "Dec",
}

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def compute_weekday_totals(data: dict[str, object]) -> dict[str, int]:
    """Use stored weekday_totals or derive directly from days list."""
    existing = data.get("weekday_totals")
    if isinstance(existing, dict) and existing:
        return {k: int(existing.get(k, 0)) for k in WEEKDAYS}

    totals = {name: 0 for name in WEEKDAYS}
    for entry in data.get("days") or []:
        if not isinstance(entry, dict):
            continue
        dt = date.fromisoformat(str(entry["date"]))
        totals[WEEKDAYS[dt.weekday()]] += int(entry.get("count") or 0)
    return totals


def build_svg(data: dict[str, object], static: bool = False) -> str:
    """Render an 860x200 dual telemetry chart (monthly curve + weekday cadence)."""
    width = 860
    height = 200
    header_h = 32
    font_family = (
        "'JetBrains Mono', 'SFMono-Regular', 'DejaVu Sans Mono', "
        "'Liberation Mono', 'Courier New', monospace"
    )

    monthly_raw = dict(data.get("monthly_totals") or {})
    months = sorted(monthly_raw.items())[-12:]
    if not months:
        months = [("2026-01", 0)]

    max_month = max((int(v) for _, v in months), default=1) or 1

    # Left panel: Monthly Velocity Sparkline + Area
    lx, ly, lw, lh = 22, 48, 510, 134
    plot_x = lx + 20
    plot_y = ly + 42
    plot_w = lw - 40
    plot_h = lh - 66

    points: list[tuple[float, float, str, int]] = []
    n = len(months)
    for idx, (ym, val) in enumerate(months):
        px = plot_x + (idx * plot_w / max(n - 1, 1))
        py = plot_y + plot_h - (int(val) / max_month) * plot_h
        label = MONTH_SHORT.get(ym.split("-")[-1], ym)
        points.append((px, py, label, int(val)))

    line_pts = " ".join(f"{px:.1f},{py:.1f}" for px, py, _, _ in points)
    area_pts = (
        f"{points[0][0]:.1f},{plot_y + plot_h:.1f} "
        + line_pts
        + f" {points[-1][0]:.1f},{plot_y + plot_h:.1f}"
    )

    grid_lines = []
    for frac in (0.0, 0.5, 1.0):
        gy = plot_y + plot_h * frac
        grid_lines.append(
            f'    <line x1="{plot_x}" y1="{gy:.1f}" x2="{plot_x + plot_w}" y2="{gy:.1f}" stroke="#21262d" stroke-dasharray="3 3" />'
        )

    dots_and_labels = []
    for idx, (px, py, label, val) in enumerate(points):
        dots_and_labels.append(
            f'    <text x="{px:.1f}" y="{plot_y + plot_h + 15}" text-anchor="middle" fill="#8b949e" font-family="{font_family}" font-size="9.5">{html.escape(label)}</text>'
        )
        if val > 0:
            dots_and_labels.append(
                f'    <circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="#39d353" stroke="#0d1117" stroke-width="1.2"><title>{label}: {val}</title></circle>\n'
                f'    <text x="{px:.1f}" y="{py - 7:.1f}" text-anchor="middle" fill="#69f0a0" font-family="{font_family}" font-size="9">{val}</text>'
            )
        else:
            dots_and_labels.append(
                f'    <circle cx="{px:.1f}" cy="{py:.1f}" r="2" fill="#30363d" />'
            )

    # Right panel: Weekday Cadence Bars
    rx, ry, rw, rh = 550, 48, 288, 134
    weekday_totals = compute_weekday_totals(data)
    max_wd = max(weekday_totals.values(), default=1) or 1
    top_day = max(weekday_totals.items(), key=lambda kv: kv[1])[0]

    wd_bars: list[str] = []
    bar_x = rx + 52
    bar_max_w = rw - 104
    row_y = ry + 36
    for idx, day_name in enumerate(WEEKDAYS):
        val = weekday_totals[day_name]
        bw = max(2.0, (val / max_wd) * bar_max_w) if val > 0 else 2.0
        fill = "#39d353" if day_name == top_day and val > 0 else "#26a641" if val > 0 else "#21262d"
        bar_cls = "" if static else ' class="bar-grow"'
        bar_sty = "" if static else f' style="animation-delay: {0.15 + idx * 0.06:.2f}s"'
        wd_bars.append(
            f'    <text x="{rx + 16}" y="{row_y + 8}" fill="#c9d1d9" font-family="{font_family}" font-size="10">{day_name}</text>\n'
            f'    <rect x="{bar_x}" y="{row_y}" width="{bar_max_w}" height="8" rx="4" fill="#0d1117" />\n'
            f'    <rect x="{bar_x}" y="{row_y}" width="{bw:.1f}" height="8" rx="4" fill="{fill}"{bar_cls}{bar_sty} />\n'
            f'    <text x="{rx + rw - 16}" y="{row_y + 8}" text-anchor="end" fill="#8b949e" font-family="{font_family}" font-size="10">{val}</text>'
        )
        row_y += 12.5

    total_contribs = int(data.get("total_contributions") or 0)
    active_days = max(1, int(data.get("active_days") or 1))
    avg_active = total_contribs / active_days
    synced_ist = html.escape(str(data.get("fetched_at_ist") or ""))
    sync_suffix = f" · {synced_ist}" if synced_ist else ""

    style_block = ""
    line_cls = ""
    if not static:
        style_block = """  <style>
    @keyframes drawLine {
      from { stroke-dashoffset: 1200; }
      to   { stroke-dashoffset: 0; }
    }
    @keyframes growBar {
      from { transform: scaleX(0); }
      to   { transform: scaleX(1); }
    }
    .pulse-line {
      stroke-dasharray: 1200;
      stroke-dashoffset: 1200;
      animation: drawLine 1.1s ease-out forwards;
    }
    .bar-grow {
      transform-box: fill-box;
      transform-origin: left center;
      transform: scaleX(0);
      animation: growBar 0.55s cubic-bezier(0.22, 1, 0.36, 1) forwards;
    }
  </style>
"""
        line_cls = ' class="pulse-line"'

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Monthly commit velocity and weekday cadence">
  <defs>
    <linearGradient id="areaGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#39d353" stop-opacity="0.32" />
      <stop offset="100%" stop-color="#39d353" stop-opacity="0.02" />
    </linearGradient>
  </defs>
{style_block}  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="#0d1117" stroke="#30363d" />
  <path d="M 1 10.5 Q 1 1 10.5 1 L {width - 10.5} 1 Q {width - 1} 1 {width - 1} 10.5 L {width - 1} {header_h} L 1 {header_h} Z" fill="#161b22" />
  <line x1="1" y1="{header_h}" x2="{width - 1}" y2="{header_h}" stroke="#30363d" />
  <circle cx="18" cy="{header_h / 2}" r="5" fill="#ff5f56" />
  <circle cx="34" cy="{header_h / 2}" r="5" fill="#ffbd2e" />
  <circle cx="50" cy="{header_h / 2}" r="5" fill="#27c93f" />
  <text x="{width / 2}" y="{header_h / 2 + 4}" text-anchor="middle" fill="#8b949e" font-family="{font_family}" font-size="11.5">romil@github: ~/telemetry --velocity (avg {avg_active:.1f}/active day · top: {top_day}{sync_suffix})</text>

  <g>
    <rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" rx="7" fill="#161b22" stroke="#30363d" />
    <text x="{lx + 16}" y="{ly + 21}" fill="#f0f6fc" font-family="{font_family}" font-size="11.5" font-weight="700">MONTHLY COMMIT VELOCITY</text>
{chr(10).join(grid_lines)}
    <polygon points="{area_pts}" fill="url(#areaGrad)" />
    <polyline points="{line_pts}" fill="none" stroke="#39d353" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"{line_cls} />
{chr(10).join(dots_and_labels)}
  </g>

  <g>
    <rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="7" fill="#161b22" stroke="#30363d" />
    <text x="{rx + 16}" y="{ry + 21}" fill="#f0f6fc" font-family="{font_family}" font-size="11.5" font-weight="700">WEEKDAY CADENCE</text>
{chr(10).join(wd_bars)}
  </g>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Render activity-pulse.svg from contributions.json.")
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
        default=Path("activity-pulse.svg"),
        help="Output SVG path (default: activity-pulse.svg)",
    )
    args = parser.parse_args()

    static = os.environ.get("STATIC", "").strip() in {"1", "true", "TRUE", "yes"}
    data = json.loads(args.input.read_text(encoding="utf-8"))
    svg = build_svg(data, static=static)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} (static={static})")


if __name__ == "__main__":
    main()

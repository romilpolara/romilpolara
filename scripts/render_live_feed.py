"""Render Live GitHub Activity Stream SVG from data/contributions.json.

Reads recent_activity from data/contributions.json (scraped token-free from
GitHub's public Atom feed) and renders it inside an 860x232 terminal window
as live-feed.svg.

Usage:
    python scripts/render_live_feed.py
    STATIC=1 python scripts/render_live_feed.py
"""

from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path

KIND_COLORS = {
    "MERGE": "#d2a8ff",
    "PR": "#39d353",
    "PUSH": "#58a6ff",
    "BRANCH": "#79c0ff",
    "CLEAN": "#8b949e",
    "STAR": "#ffa657",
    "EVENT": "#58a6ff",
}


def build_svg(data: dict[str, object], static: bool = False) -> str:
    """Render an 860x232 full-width Live GitHub Activity Feed card."""
    width = 860
    height = 232
    header_h = 32
    font_family = (
        "'JetBrains Mono', 'SFMono-Regular', 'DejaVu Sans Mono', "
        "'Liberation Mono', 'Courier New', monospace"
    )

    rx, ry, rw, rh = 22, 48, width - 44, 166

    events = list(data.get("recent_activity") or [])[:5]
    if not events:
        events = [
            {
                "date": str(data.get("fetched_at") or "")[:10],
                "kind": "EVENT",
                "summary": "Synced live GitHub contribution & repo telemetry",
            }
        ]

    rows_svg: list[str] = []
    row_y = ry + 42
    for idx, ev in enumerate(events):
        kind = str(ev.get("kind") or "EVENT")
        color = KIND_COLORS.get(kind, "#58a6ff")
        time_label = str(ev.get("time_ist") or str(ev.get("date") or "")[5:])
        summary = str(ev.get("summary") or ev.get("title") or "")
        if len(summary) > 88:
            summary = summary[:85].rstrip() + "..."

        anim = "" if static else f' class="feed-row" style="animation-delay: {0.10 + idx * 0.10:.2f}s"'
        rows_svg.append(
            f'  <g{anim}>\n'
            f'    <rect x="{rx + 16}" y="{row_y - 10}" width="52" height="15" rx="3.5" fill="#0d1117" stroke="{color}" stroke-opacity="0.55" />\n'
            f'    <text x="{rx + 42}" y="{row_y + 1}" text-anchor="middle" fill="{color}" font-family="{font_family}" font-size="9" font-weight="700">{html.escape(kind)}</text>\n'
            f'    <text x="{rx + 78}" y="{row_y + 1}" fill="#6e7681" font-family="{font_family}" font-size="10">{html.escape(time_label)}</text>\n'
            f'    <text x="{rx + 158}" y="{row_y + 1}" fill="#e6edf3" font-family="{font_family}" font-size="10.6">{html.escape(summary)}</text>\n'
            f"  </g>"
        )
        row_y += 22

    cursor_anim = "" if static else ' class="blink"'
    prompt_y = ry + rh - 12
    synced_ist = html.escape(str(data.get("fetched_at_ist") or "live"))

    style_block = ""
    if not static:
        style_block = """  <style>
    @keyframes feedIn {
      from { opacity: 0; transform: translateX(-8px); }
      to   { opacity: 1; transform: translateX(0); }
    }
    @keyframes blink {
      0%, 49% { opacity: 1; }
      50%, 100% { opacity: 0; }
    }
    .feed-row {
      opacity: 0;
      animation: feedIn 0.36s cubic-bezier(0.22, 1, 0.36, 1) forwards;
    }
    .blink {
      animation: blink 1.1s steps(1, end) infinite;
    }
  </style>
"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Live GitHub activity stream">
{style_block}  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="#0d1117" stroke="#30363d" />
  <path d="M 1 10.5 Q 1 1 10.5 1 L {width - 10.5} 1 Q {width - 1} 1 {width - 1} 10.5 L {width - 1} {header_h} L 1 {header_h} Z" fill="#161b22" />
  <line x1="1" y1="{header_h}" x2="{width - 1}" y2="{header_h}" stroke="#30363d" />
  <circle cx="18" cy="{header_h / 2}" r="5" fill="#ff5f56" />
  <circle cx="34" cy="{header_h / 2}" r="5" fill="#ffbd2e" />
  <circle cx="50" cy="{header_h / 2}" r="5" fill="#27c93f" />
  <text x="{width / 2}" y="{header_h / 2 + 4}" text-anchor="middle" fill="#8b949e" font-family="{font_family}" font-size="11.5">romil@github: ~/stream --live (github.atom)</text>

  <rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="7" fill="#161b22" stroke="#30363d" />
  <text x="{rx + 16}" y="{ry + 20}" fill="#f0f6fc" font-family="{font_family}" font-size="11" font-weight="700">LIVE GITHUB EVENT STREAM</text>
  <text x="{rx + rw - 16}" y="{ry + 20}" text-anchor="end" fill="#39d353" font-family="{font_family}" font-size="10">● SYNCED {synced_ist}</text>
{chr(10).join(rows_svg)}
  <text x="{rx + 16}" y="{prompt_y}" fill="#8b949e" font-family="{font_family}" font-size="10.2">$ tail -f /users/romilpolara.atom</text>
  <rect x="{rx + 226}" y="{prompt_y - 9}" width="6.5" height="11" fill="#39d353"{cursor_anim} />
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Render live-feed.svg from contributions.json.")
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
        default=Path("live-feed.svg"),
        help="Output SVG path (default: live-feed.svg)",
    )
    args = parser.parse_args()

    static = os.environ.get("STATIC", "").strip() in {"1", "true", "TRUE", "yes"}
    data = json.loads(args.input.read_text(encoding="utf-8"))
    svg = build_svg(data, static=static)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} (static={static})")


if __name__ == "__main__":
    main()

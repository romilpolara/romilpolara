"""Render featured repositories & live Language DNA telemetry SVG.

Reads data/contributions.json (populated by fetch_contributions.py) and
generates repo-spotlight.svg (860x226).

Usage:
    python scripts/render_repo_spotlight.py
    STATIC=1 python scripts/render_repo_spotlight.py
"""

from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path

LANG_COLORS = {
    "Python": "#3572A5",
    "Jupyter Notebook": "#DA5B0B",
    "HTML": "#e34c26",
    "Shell": "#89e051",
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
}

FEATURED_SPECS = [
    ("DataLense", "AI Analytics", "Data exploration & analytics", "#39d353"),
    ("GenTrace-AI", "Forensics", "Generative trace & forensics", "#58a6ff"),
    ("garbage-detection", "YOLOv8 Vision", "Automated waste detection", "#ffa657"),
    ("Air-Quality-and-Health-Impact-Data---Delhi", "ML Research", "Delhi AQI & health modeling", "#d2a8ff"),
]


def build_svg(data: dict[str, object], static: bool = False) -> str:
    """Render 4 featured project cards + live source-repo Language DNA panel."""
    width = 860
    height = 228
    header_h = 32
    font_family = (
        "'JetBrains Mono', 'SFMono-Regular', 'DejaVu Sans Mono', "
        "'Liberation Mono', 'Courier New', monospace"
    )

    repos_by_name = {
        str(r.get("name")): r
        for r in (data.get("repositories") or [])
        if isinstance(r, dict)
    }

    cards_svg: list[str] = []
    card_w = 242
    card_h = 74
    gap = 12
    start_x = 22
    start_y = 52

    for idx, (repo_name, tag, subtitle, accent) in enumerate(FEATURED_SPECS):
        col = idx % 2
        row = idx // 2
        cx = start_x + col * (card_w + gap)
        cy = start_y + row * (card_h + gap)
        repo_meta = repos_by_name.get(repo_name, {})
        lang = str(repo_meta.get("language") or "Python")
        lang_color = LANG_COLORS.get(lang, "#8b949e")
        display_name = repo_name if len(repo_name) <= 22 else "Air-Quality-Delhi"
        anim = "" if static else f' class="fade-in" style="animation-delay: {0.10 + idx * 0.09:.2f}s"'

        cards_svg.append(
            f'  <g{anim}>\n'
            f'    <rect x="{cx}" y="{cy}" width="{card_w}" height="{card_h}" rx="7" fill="#161b22" stroke="#30363d" />\n'
            f'    <rect x="{cx}" y="{cy}" width="3.5" height="{card_h}" rx="1.5" fill="{accent}" />\n'
            f'    <text x="{cx + 14}" y="{cy + 22}" fill="#f0f6fc" font-family="{font_family}" font-size="12.5" font-weight="700">{html.escape(display_name)}</text>\n'
            f'    <rect x="{cx + card_w - 86}" y="{cy + 9}" width="76" height="17" rx="4" fill="#0d1117" stroke="{accent}" stroke-opacity="0.45" />\n'
            f'    <text x="{cx + card_w - 48}" y="{cy + 21}" text-anchor="middle" fill="{accent}" font-family="{font_family}" font-size="9.5">{html.escape(tag)}</text>\n'
            f'    <text x="{cx + 14}" y="{cy + 42}" fill="#8b949e" font-family="{font_family}" font-size="10.2">{html.escape(subtitle[:33])}</text>\n'
            f'    <circle cx="{cx + 19}" cy="{cy + 58}" r="4" fill="{lang_color}" />\n'
            f'    <text x="{cx + 29}" y="{cy + 61.5}" fill="#c9d1d9" font-family="{font_family}" font-size="10.2">{html.escape(lang)}</text>\n'
            f'    <text x="{cx + card_w - 12}" y="{cy + 61.5}" text-anchor="end" fill="#6e7681" font-family="{font_family}" font-size="10">SRC</text>\n'
            f"  </g>"
        )

    # Right panel: Live Language DNA + Repo Telemetry
    rx = 542
    rw = width - rx - 22
    ry = 52
    rh = 160

    languages = list(data.get("languages") or [])
    if not languages:
        languages = [{"name": "Python", "count": 6, "pct": 100.0}]

    bar_x = rx + 16
    bar_y = ry + 42
    bar_w = rw - 32
    bar_segments: list[str] = []
    cur_x = float(bar_x)
    for item in languages:
        pct = float(item.get("pct") or 0.0)
        seg_w = max(4.0, bar_w * (pct / 100.0))
        if cur_x + seg_w > bar_x + bar_w:
            seg_w = max(0.0, bar_x + bar_w - cur_x)
        lcolor = LANG_COLORS.get(str(item.get("name")), "#8b949e")
        bar_segments.append(
            f'    <rect x="{cur_x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="12" fill="{lcolor}" />'
        )
        cur_x += seg_w

    lang_legend: list[str] = []
    ly = bar_y + 30
    for item in languages[:4]:
        lname = str(item.get("name"))
        lpct = float(item.get("pct") or 0.0)
        lcount = int(item.get("count") or 0)
        lcolor = LANG_COLORS.get(lname, "#8b949e")
        lang_legend.append(
            f'    <circle cx="{bar_x + 5}" cy="{ly - 3.5}" r="4" fill="{lcolor}" />\n'
            f'    <text x="{bar_x + 16}" y="{ly}" fill="#e6edf3" font-family="{font_family}" font-size="11">{html.escape(lname)}</text>\n'
            f'    <text x="{rx + rw - 16}" y="{ly}" text-anchor="end" fill="#8b949e" font-family="{font_family}" font-size="11">{lpct:.1f}% ({lcount})</text>'
        )
        ly += 20

    source_count = int(data.get("source_repos_count") or 0)
    total_repos = int(data.get("total_public_repos") or 0)
    best_day = data.get("best_day") or {}
    best_count = int(best_day.get("count") or 0) if isinstance(best_day, dict) else 0
    best_date = str(best_day.get("date") or "-") if isinstance(best_day, dict) else "-"

    style_block = ""
    if not static:
        style_block = """  <style>
    @keyframes fadeUp {
      from { opacity: 0; transform: translateY(8px); }
      to   { opacity: 1; transform: translateY(0); }
    }
    .fade-in {
      opacity: 0;
      animation: fadeUp 0.4s cubic-bezier(0.22, 1, 0.36, 1) forwards;
    }
  </style>
"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Featured repositories and language telemetry">
  <defs>
    <clipPath id="langBarClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="12" rx="6" />
    </clipPath>
  </defs>
{style_block}  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="#0d1117" stroke="#30363d" />
  <path d="M 1 10.5 Q 1 1 10.5 1 L {width - 10.5} 1 Q {width - 1} 1 {width - 1} 10.5 L {width - 1} {header_h} L 1 {header_h} Z" fill="#161b22" />
  <line x1="1" y1="{header_h}" x2="{width - 1}" y2="{header_h}" stroke="#30363d" />
  <circle cx="18" cy="{header_h / 2}" r="5" fill="#ff5f56" />
  <circle cx="34" cy="{header_h / 2}" r="5" fill="#ffbd2e" />
  <circle cx="50" cy="{header_h / 2}" r="5" fill="#27c93f" />
  <text x="{width / 2}" y="{header_h / 2 + 4}" text-anchor="middle" fill="#8b949e" font-family="{font_family}" font-size="11.5">romil@github: ~/projects --telemetry ({source_count} source / {total_repos} public)</text>

{chr(10).join(cards_svg)}

  <g{"" if static else ' class="fade-in" style="animation-delay: 0.30s"'}>
    <rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="7" fill="#161b22" stroke="#30363d" />
    <text x="{bar_x}" y="{ry + 24}" fill="#f0f6fc" font-family="{font_family}" font-size="12" font-weight="700">LANGUAGE DNA (SOURCE REPOS)</text>
    <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="12" rx="6" fill="#0d1117" />
    <g clip-path="url(#langBarClip)">
{chr(10).join(bar_segments)}
    </g>
{chr(10).join(lang_legend)}
    <line x1="{bar_x}" y1="{ry + rh - 28}" x2="{rx + rw - 16}" y2="{ry + rh - 28}" stroke="#30363d" />
    <text x="{bar_x}" y="{ry + rh - 11}" fill="#8b949e" font-family="{font_family}" font-size="10.5">Peak day: {best_count} on {html.escape(best_date)}</text>
  </g>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Render repo-spotlight.svg from contributions.json.")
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
        default=Path("repo-spotlight.svg"),
        help="Output SVG path (default: repo-spotlight.svg)",
    )
    args = parser.parse_args()

    static = os.environ.get("STATIC", "").strip() in {"1", "true", "TRUE", "yes"}
    data = json.loads(args.input.read_text(encoding="utf-8"))
    svg = build_svg(data, static=static)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} (static={static})")


if __name__ == "__main__":
    main()

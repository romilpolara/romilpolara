"""Generate a neofetch-style profile info card SVG.

Customize PROFILE below to update your card details, then run:
    python scripts/make_info_card.py
    STATIC=1 python scripts/make_info_card.py   # frozen preview without animations
"""

from __future__ import annotations

import argparse
import html
import os
import textwrap
from pathlib import Path

PROFILE = {
    "user": "romil",
    "host": "github",
    "name": "Romil Polara",
    "handle": "@romilpolara",
    "rows": [
        ("Now", "M.Tech AI & ML @ MIT-WPU | DataLense & TruthLens"),
        ("Prev", "B.Tech Computer Engineering | Computer Vision & YOLO"),
        ("Stack", "Python, PyTorch, YOLOv8/v11, OpenCV, FastAPI, Pandas, SQL, Docker"),
        ("Highlights", "Waste Detection System, TruthLens Forensics, MARL Cyber Defense"),
    ],
    "footer": "https://github.com/romilpolara",
}

ROW_COLORS = {
    "Now": "#39d353",
    "Prev": "#58a6ff",
    "Stack": "#d2a8ff",
    "Highlights": "#ffa657",
}

SWATCHES = [
    "#161b22",
    "#ff5f56",
    "#39d353",
    "#ffbd2e",
    "#58a6ff",
    "#d2a8ff",
    "#79c0ff",
    "#d0d7de",
]


def wrap_rows(
    rows: list[tuple[str, str]], max_chars: int = 50
) -> list[tuple[str, str, bool]]:
    """Wrap long value strings across lines while keeping key alignment."""
    expanded: list[tuple[str, str, bool]] = []
    for key, value in rows:
        wrapped = textwrap.wrap(value, width=max_chars) or [""]
        for idx, segment in enumerate(wrapped):
            expanded.append((key, segment, idx == 0))
    return expanded


def build_svg(static: bool = False) -> str:
    """Author the neofetch SVG card with staggered fade+slide-in lines."""
    width = 640
    header_h = 34
    pad_x = 24
    font_family = (
        "'JetBrains Mono', 'Fira Code', 'SFMono-Regular', "
        "Consolas, 'Liberation Mono', Menlo, monospace"
    )

    expanded_rows = wrap_rows(PROFILE["rows"], max_chars=48)
    line_h = 26
    top_y = header_h + 34
    # Title + divider + rows + gap + swatches + bottom padding
    height = top_y + 52 + len(expanded_rows) * line_h + 74

    lines_svg: list[str] = []
    step = 0

    def anim_attr(delay_idx: int) -> str:
        if static:
            return ""
        delay = 0.12 + delay_idx * 0.08
        return f' class="line" style="animation-delay: {delay:.2f}s"'

    # Command prompt line
    prompt_user = html.escape(PROFILE["user"])
    prompt_host = html.escape(PROFILE["host"])
    lines_svg.append(
        f'  <g{anim_attr(step)}>\n'
        f'    <text x="{pad_x}" y="{top_y}" font-size="14" font-weight="700">'
        f'<tspan fill="#39d353">{prompt_user}</tspan>'
        f'<tspan fill="#8b949e">@</tspan>'
        f'<tspan fill="#58a6ff">{prompt_host}</tspan>'
        f'<tspan fill="#8b949e">  ({html.escape(PROFILE["name"])} · {html.escape(PROFILE["handle"])})</tspan>'
        f"</text>\n"
        f"  </g>"
    )
    step += 1

    # Divider line
    div_y = top_y + 20
    dashes = "-" * 42
    lines_svg.append(
        f'  <g{anim_attr(step)}>\n'
        f'    <text x="{pad_x}" y="{div_y}" fill="#30363d" font-size="13">{dashes}</text>\n'
        f"  </g>"
    )
    step += 1

    # Key-value rows
    row_y = div_y + 30
    key_x = pad_x
    val_x = pad_x + 114
    for key, segment, is_first in expanded_rows:
        color = ROW_COLORS.get(key, "#79c0ff")
        label = f"{html.escape(key)}:" if is_first else ""
        lines_svg.append(
            f'  <g{anim_attr(step)}>\n'
            f'    <text x="{key_x}" y="{row_y}" fill="{color}" font-size="13.5" font-weight="700">{label}</text>\n'
            f'    <text x="{val_x}" y="{row_y}" fill="#e6edf3" font-size="13.5">{html.escape(segment)}</text>\n'
            f"  </g>"
        )
        row_y += line_h
        step += 1

    # Neofetch color palette swatches + footer
    swatch_y = row_y + 16
    swatch_rects = []
    for idx, swatch in enumerate(SWATCHES):
        sx = pad_x + idx * 28
        swatch_rects.append(
            f'    <rect x="{sx}" y="{swatch_y}" width="24" height="14" rx="3" fill="{swatch}" stroke="#30363d" stroke-width="0.6" />'
        )
    lines_svg.append(
        f'  <g{anim_attr(step)}>\n'
        + "\n".join(swatch_rects)
        + f'\n    <text x="{width - pad_x}" y="{swatch_y + 11}" text-anchor="end" fill="#8b949e" font-size="11.5">{html.escape(PROFILE["footer"])}</text>'
        + "\n  </g>"
    )

    style_block = ""
    if not static:
        style_block = """  <style>
    @keyframes lineIn {
      from { opacity: 0; transform: translateX(-10px); }
      to   { opacity: 1; transform: translateX(0); }
    }
    .line {
      opacity: 0;
      animation: lineIn 0.36s cubic-bezier(0.22, 1, 0.36, 1) forwards;
    }
  </style>
"""

    body = "\n".join(lines_svg)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Neofetch info card for {html.escape(PROFILE['name'])}">
{style_block}  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="#0d1117" stroke="#30363d" />
  <path d="M 1 10.5 Q 1 1 10.5 1 L {width - 10.5} 1 Q {width - 1} 1 {width - 1} 10.5 L {width - 1} {header_h} L 1 {header_h} Z" fill="#161b22" />
  <line x1="1" y1="{header_h}" x2="{width - 1}" y2="{header_h}" stroke="#30363d" />
  <circle cx="18" cy="{header_h / 2}" r="5" fill="#ff5f56" />
  <circle cx="34" cy="{header_h / 2}" r="5" fill="#ffbd2e" />
  <circle cx="50" cy="{header_h / 2}" r="5" fill="#27c93f" />
  <text x="{width / 2}" y="{header_h / 2 + 4}" text-anchor="middle" fill="#8b949e" font-family="{font_family}" font-size="11.5">{prompt_user}@{prompt_host}: ~/neofetch</text>
  <g font-family="{font_family}">
{body}
  </g>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate neofetch-style info-card.svg.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("info-card.svg"),
        help="Output SVG path (default: info-card.svg)",
    )
    args = parser.parse_args()

    static = os.environ.get("STATIC", "").strip() in {"1", "true", "TRUE", "yes"}
    svg = build_svg(static=static)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} (static={static})")


if __name__ == "__main__":
    main()

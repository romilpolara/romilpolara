"""Render the top HUD hero banner SVG using live data/contributions.json telemetry.

Usage:
    python scripts/render_hero_banner.py
    STATIC=1 python scripts/render_hero_banner.py
"""

from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path


def build_svg(data: dict[str, object], static: bool = False) -> str:
    """Render an 860x118 neural-vision HUD header with live stats pills."""
    width = 860
    height = 118
    font_family = (
        "'JetBrains Mono', 'SFMono-Regular', 'DejaVu Sans Mono', "
        "'Liberation Mono', 'Courier New', monospace"
    )
    sans_family = (
        "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
    )

    total_contribs = int(data.get("total_contributions") or 0)
    active_days = int(data.get("active_days") or 0)
    source_repos = int(data.get("source_repos_count") or 0)

    pills = [
        (f"{total_contribs:,} contribs / yr", "#39d353"),
        (f"{active_days} active days", "#58a6ff"),
        (f"{source_repos} source repos", "#d2a8ff"),
    ]

    pill_svg: list[str] = []
    px = width - 24
    py = 44
    for label, dot_color in reversed(pills):
        pw = len(label) * 7.2 + 30
        px -= pw
        pill_svg.append(
            f'  <rect x="{px:.1f}" y="{py}" width="{pw:.1f}" height="28" rx="6" fill="#161b22" stroke="#30363d" />\n'
            f'  <circle cx="{px + 13:.1f}" cy="{py + 14}" r="3.5" fill="{dot_color}" />\n'
            f'  <text x="{px + 23:.1f}" y="{py + 18}" fill="#e6edf3" font-family="{font_family}" font-size="11.5">{html.escape(label)}</text>'
        )
        px -= 10

    scan_anim = ""
    pulse_anim = ""
    if not static:
        scan_anim = """  <style>
    @keyframes scanSweep {
      0%   { transform: translateX(-220px); opacity: 0; }
      15%  { opacity: 0.55; }
      85%  { opacity: 0.55; }
      100% { transform: translateX(920px); opacity: 0; }
    }
    @keyframes pulseDot {
      0%, 100% { opacity: 1; }
      50%      { opacity: 0.35; }
    }
    .scan { animation: scanSweep 5.5s ease-in-out infinite; }
    .pulse { animation: pulseDot 2.2s ease-in-out infinite; }
  </style>
"""
        pulse_anim = ' class="pulse"'

    scan_rect = (
        '  <rect x="0" y="1" width="180" height="116" fill="url(#scanGrad)" clip-path="url(#bannerClip)" class="scan" />'
        if not static
        else ""
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Romil Polara AI/ML Engineer HUD Banner">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0d1117" />
      <stop offset="55%" stop-color="#111924" />
      <stop offset="100%" stop-color="#0d1117" />
    </linearGradient>
    <linearGradient id="scanGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#39d353" stop-opacity="0" />
      <stop offset="50%" stop-color="#39d353" stop-opacity="0.09" />
      <stop offset="100%" stop-color="#39d353" stop-opacity="0" />
    </linearGradient>
    <clipPath id="bannerClip">
      <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="10" />
    </clipPath>
  </defs>
{scan_anim}  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="url(#bgGrad)" stroke="#30363d" />
{scan_rect}
  <path d="M 16 24 L 16 14 L 26 14" fill="none" stroke="#39d353" stroke-width="1.6" />
  <path d="M {width - 26} 14 L {width - 16} 14 L {width - 16} 24" fill="none" stroke="#39d353" stroke-width="1.6" />
  <path d="M 16 {height - 24} L 16 {height - 14} L 26 {height - 14}" fill="none" stroke="#39d353" stroke-width="1.6" />
  <path d="M {width - 26} {height - 14} L {width - 16} {height - 14} L {width - 16} {height - 24}" fill="none" stroke="#39d353" stroke-width="1.6" />

  <circle cx="34" cy="29" r="4" fill="#39d353"{pulse_anim} />
  <text x="45" y="33" fill="#39d353" font-family="{font_family}" font-size="11" font-weight="700">ROMIL.VISION // M.TECH AI &amp; ML @ MIT-WPU</text>

  <text x="30" y="69" fill="#f0f6fc" font-family="{sans_family}" font-size="28" font-weight="800" letter-spacing="0.5">Romil Polara</text>
  <text x="30" y="93" fill="#8b949e" font-family="{font_family}" font-size="12.5">Computer Vision (YOLO) · Forensics (TruthLens) · MARL Cyber Defense</text>

{chr(10).join(pill_svg)}
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Render hero-banner.svg from contributions.json.")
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
        default=Path("hero-banner.svg"),
        help="Output SVG path (default: hero-banner.svg)",
    )
    args = parser.parse_args()

    static = os.environ.get("STATIC", "").strip() in {"1", "true", "TRUE", "yes"}
    data = json.loads(args.input.read_text(encoding="utf-8"))
    svg = build_svg(data, static=static)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} (static={static})")


if __name__ == "__main__":
    main()

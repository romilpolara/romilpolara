"""Render Animated Neural Network + Live GitHub Activity Stream SVG.

Reads recent_activity from data/contributions.json (scraped token-free from
GitHub's public Atom feed) and pairs it with an animated multi-layer neural
network visualization in live-feed.svg (860x218).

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


def build_neural_net(
    x0: float, y0: float, w: float, h: float, font_family: str, static: bool
) -> str:
    """Build a 4-layer animated neural network graph with flowing signal pulses."""
    layers = [3, 4, 4, 2]
    layer_labels = ["IN", "H1", "H2", "OUT"]
    layer_colors = ["#39d353", "#58a6ff", "#d2a8ff", "#ffa657"]

    pad_x = 34.0
    pad_top = 42.0
    pad_bot = 26.0
    usable_w = w - pad_x * 2
    usable_h = h - pad_top - pad_bot

    positions: list[list[tuple[float, float]]] = []
    for li, count in enumerate(layers):
        lx = x0 + pad_x + li * (usable_w / (len(layers) - 1))
        col_pts: list[tuple[float, float]] = []
        for ni in range(count):
            if count == 1:
                ny = y0 + pad_top + usable_h / 2
            else:
                step = usable_h / (count - 1)
                # Slightly center smaller layers
                shrink = 0.72 if count < 4 else 1.0
                span = usable_h * shrink
                top = y0 + pad_top + (usable_h - span) / 2
                ny = top + ni * (span / (count - 1))
            col_pts.append((lx, ny))
        positions.append(col_pts)

    edges: list[str] = []
    pulses: list[str] = []
    pulse_idx = 0

    for li in range(len(positions) - 1):
        src_col = positions[li]
        dst_col = positions[li + 1]
        color = layer_colors[li]
        for si, (sx, sy) in enumerate(src_col):
            for di, (dx, dy) in enumerate(dst_col):
                edges.append(
                    f'    <line x1="{sx:.1f}" y1="{sy:.1f}" x2="{dx:.1f}" y2="{dy:.1f}" '
                    f'stroke="#30363d" stroke-width="1" stroke-opacity="0.7" />'
                )
                # Animate a subset of edges so signal flow looks organic and crisp
                if not static and (si + di + li) % 3 == 0:
                    delay = (pulse_idx * 0.28) % 2.4
                    pulses.append(
                        f'    <circle r="2.3" fill="{color}">\n'
                        f'      <animate attributeName="cx" values="{sx:.1f};{dx:.1f}" begin="{delay:.2f}s" dur="1.4s" repeatCount="indefinite" />\n'
                        f'      <animate attributeName="cy" values="{sy:.1f};{dy:.1f}" begin="{delay:.2f}s" dur="1.4s" repeatCount="indefinite" />\n'
                        f'      <animate attributeName="opacity" values="0;0.95;0" begin="{delay:.2f}s" dur="1.4s" repeatCount="indefinite" />\n'
                        f"    </circle>"
                    )
                    pulse_idx += 1

    nodes: list[str] = []
    for li, col_pts in enumerate(positions):
        color = layer_colors[li]
        lx = col_pts[0][0]
        nodes.append(
            f'    <text x="{lx:.1f}" y="{y0 + h - 8:.1f}" text-anchor="middle" fill="#6e7681" font-family="{font_family}" font-size="9">{layer_labels[li]}</text>'
        )
        for ni, (nx, ny) in enumerate(col_pts):
            pulse_cls = "" if static else ' class="node-pulse"'
            pulse_sty = "" if static else f' style="animation-delay: {(li * 0.25 + ni * 0.12):.2f}s"'
            nodes.append(
                f'    <circle cx="{nx:.1f}" cy="{ny:.1f}" r="6.5" fill="#0d1117" stroke="{color}" stroke-width="1.8"{pulse_cls}{pulse_sty} />\n'
                f'    <circle cx="{nx:.1f}" cy="{ny:.1f}" r="2.2" fill="{color}" />'
            )

    return "\n".join(edges + pulses + nodes)


def build_svg(data: dict[str, object], static: bool = False) -> str:
    """Render an 860x232 Neural Net + Live GitHub Activity Feed card."""
    width = 860
    height = 232
    header_h = 32
    font_family = (
        "'JetBrains Mono', 'SFMono-Regular', 'DejaVu Sans Mono', "
        "'Liberation Mono', 'Courier New', monospace"
    )

    lx, ly, lw, lh = 22, 48, 296, 166
    rx, ry, rw, rh = 334, 48, 504, 166

    neural_svg = build_neural_net(lx, ly, lw, lh, font_family, static)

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
        day_str = str(ev.get("date") or "")[5:]  # MM-DD
        summary = str(ev.get("summary") or ev.get("title") or "")
        if len(summary) > 56:
            summary = summary[:53].rstrip() + "..."

        anim = "" if static else f' class="feed-row" style="animation-delay: {0.10 + idx * 0.10:.2f}s"'
        rows_svg.append(
            f'  <g{anim}>\n'
            f'    <rect x="{rx + 14}" y="{row_y - 10}" width="48" height="15" rx="3.5" fill="#0d1117" stroke="{color}" stroke-opacity="0.55" />\n'
            f'    <text x="{rx + 38}" y="{row_y + 1}" text-anchor="middle" fill="{color}" font-family="{font_family}" font-size="9" font-weight="700">{html.escape(kind)}</text>\n'
            f'    <text x="{rx + 70}" y="{row_y + 1}" fill="#6e7681" font-family="{font_family}" font-size="10">{html.escape(day_str)}</text>\n'
            f'    <text x="{rx + 110}" y="{row_y + 1}" fill="#e6edf3" font-family="{font_family}" font-size="10.5">{html.escape(summary)}</text>\n'
            f"  </g>"
        )
        row_y += 22

    cursor_anim = "" if static else ' class="blink"'
    prompt_y = ry + rh - 12

    style_block = ""
    if not static:
        style_block = """  <style>
    @keyframes feedIn {
      from { opacity: 0; transform: translateX(-8px); }
      to   { opacity: 1; transform: translateX(0); }
    }
    @keyframes nodePulse {
      0%, 100% { stroke-opacity: 0.95; }
      50%      { stroke-opacity: 0.45; }
    }
    @keyframes blink {
      0%, 49% { opacity: 1; }
      50%, 100% { opacity: 0; }
    }
    .feed-row {
      opacity: 0;
      animation: feedIn 0.36s cubic-bezier(0.22, 1, 0.36, 1) forwards;
    }
    .node-pulse {
      animation: nodePulse 2.6s ease-in-out infinite;
    }
    .blink {
      animation: blink 1.1s steps(1, end) infinite;
    }
  </style>
"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Neural forward pass visualizer and live GitHub activity stream">
{style_block}  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="#0d1117" stroke="#30363d" />
  <path d="M 1 10.5 Q 1 1 10.5 1 L {width - 10.5} 1 Q {width - 1} 1 {width - 1} 10.5 L {width - 1} {header_h} L 1 {header_h} Z" fill="#161b22" />
  <line x1="1" y1="{header_h}" x2="{width - 1}" y2="{header_h}" stroke="#30363d" />
  <circle cx="18" cy="{header_h / 2}" r="5" fill="#ff5f56" />
  <circle cx="34" cy="{header_h / 2}" r="5" fill="#ffbd2e" />
  <circle cx="50" cy="{header_h / 2}" r="5" fill="#27c93f" />
  <text x="{width / 2}" y="{header_h / 2 + 4}" text-anchor="middle" fill="#8b949e" font-family="{font_family}" font-size="11.5">romil@github: ~/stream --live (neural.forward + github.atom)</text>

  <rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" rx="7" fill="#161b22" stroke="#30363d" />
  <text x="{lx + 14}" y="{ly + 20}" fill="#f0f6fc" font-family="{font_family}" font-size="11" font-weight="700">NEURAL SIGNAL GRAPH</text>
{neural_svg}

  <rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="7" fill="#161b22" stroke="#30363d" />
  <text x="{rx + 14}" y="{ry + 20}" fill="#f0f6fc" font-family="{font_family}" font-size="11" font-weight="700">LIVE GITHUB EVENT STREAM</text>
  <text x="{rx + rw - 14}" y="{ry + 20}" text-anchor="end" fill="#39d353" font-family="{font_family}" font-size="10">● LIVE ATOM</text>
{chr(10).join(rows_svg)}
  <text x="{rx + 14}" y="{prompt_y}" fill="#8b949e" font-family="{font_family}" font-size="10.2">$ tail -f /users/romilpolara.atom</text>
  <rect x="{rx + 224}" y="{prompt_y - 9}" width="6.5" height="11" fill="#39d353"{cursor_anim} />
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

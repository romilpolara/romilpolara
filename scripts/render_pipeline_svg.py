"""Render an animated AI/ML & Vision System Architecture Pipeline SVG.

Visualizes Romil Polara's core engineering pillars with flowing signal pulses:
Vision (YOLOv8/v11, OpenCV) -> Forensics (TruthLens, GenTrace-AI)
-> MARL (Cyber Defense) -> Production (FastAPI, Docker).

Usage:
    python scripts/render_pipeline_svg.py
    STATIC=1 python scripts/render_pipeline_svg.py
"""

from __future__ import annotations

import argparse
import html
import os
from pathlib import Path

STAGES = [
    {
        "tag": "01 // PERCEPTION",
        "title": "Computer Vision",
        "line1": "YOLOv8/v11 · OpenCV",
        "line2": "Waste Detection System",
        "accent": "#39d353",
    },
    {
        "tag": "02 // VERIFY",
        "title": "AI Forensics",
        "line1": "PyTorch · TruthLens",
        "line2": "GenTrace-AI & Authenticity",
        "accent": "#58a6ff",
    },
    {
        "tag": "03 // DEFEND",
        "title": "Multi-Agent RL",
        "line1": "MARL · Policy Agents",
        "line2": "Autonomous Cyber Defense",
        "accent": "#d2a8ff",
    },
    {
        "tag": "04 // SHIP",
        "title": "MLOps & APIs",
        "line1": "FastAPI · Docker · SQL",
        "line2": "DataLense & Pipelines",
        "accent": "#ffa657",
    },
]


def build_svg(static: bool = False) -> str:
    """Render an 860x186 animated 4-stage AI system pipeline SVG."""
    width = 860
    height = 186
    header_h = 32
    font_family = (
        "'JetBrains Mono', 'SFMono-Regular', 'DejaVu Sans Mono', "
        "'Liberation Mono', 'Courier New', monospace"
    )

    node_w = 184
    node_h = 104
    gap = 24
    start_x = 26
    node_y = 54

    nodes_svg: list[str] = []
    edges_svg: list[str] = []

    for idx, stage in enumerate(STAGES):
        nx = start_x + idx * (node_w + gap)
        accent = stage["accent"]

        # Connector edge to next stage
        if idx < len(STAGES) - 1:
            ex1 = nx + node_w
            ex2 = nx + node_w + gap
            ey = node_y + node_h / 2
            edges_svg.append(
                f'  <line x1="{ex1}" y1="{ey:.1f}" x2="{ex2}" y2="{ey:.1f}" stroke="#30363d" stroke-width="2" />\n'
                f'  <polygon points="{ex2 - 5},{ey - 4:.1f} {ex2},{ey:.1f} {ex2 - 5},{ey + 4:.1f}" fill="{accent}" />'
            )
            if not static:
                edges_svg.append(
                    f'  <circle cy="{ey:.1f}" r="3" fill="{accent}">\n'
                    f'    <animate attributeName="cx" values="{ex1 + 2};{ex2 - 4}" begin="{idx * 0.45:.2f}s" dur="1.35s" repeatCount="indefinite" />\n'
                    f'    <animate attributeName="opacity" values="0;1;1;0" begin="{idx * 0.45:.2f}s" dur="1.35s" repeatCount="indefinite" />\n'
                    f"  </circle>"
                )

        anim = "" if static else f' class="node" style="animation-delay: {0.08 + idx * 0.12:.2f}s"'
        nodes_svg.append(
            f'  <g{anim}>\n'
            f'    <rect x="{nx}" y="{node_y}" width="{node_w}" height="{node_h}" rx="8" fill="#161b22" stroke="#30363d" />\n'
            f'    <rect x="{nx}" y="{node_y}" width="{node_w}" height="3" rx="1.5" fill="{accent}" />\n'
            f'    <text x="{nx + 12}" y="{node_y + 22}" fill="{accent}" font-family="{font_family}" font-size="9.5" font-weight="700">{html.escape(stage["tag"])}</text>\n'
            f'    <text x="{nx + 12}" y="{node_y + 44}" fill="#f0f6fc" font-family="{font_family}" font-size="13.5" font-weight="700">{html.escape(stage["title"])}</text>\n'
            f'    <line x1="{nx + 12}" y1="{node_y + 56}" x2="{nx + node_w - 12}" y2="{node_y + 56}" stroke="#21262d" />\n'
            f'    <text x="{nx + 12}" y="{node_y + 74}" fill="#c9d1d9" font-family="{font_family}" font-size="10.2">{html.escape(stage["line1"])}</text>\n'
            f'    <text x="{nx + 12}" y="{node_y + 91}" fill="#8b949e" font-family="{font_family}" font-size="9.8">{html.escape(stage["line2"])}</text>\n'
            f"  </g>"
        )

    style_block = ""
    if not static:
        style_block = """  <style>
    @keyframes nodeIn {
      from { opacity: 0; transform: translateY(8px); }
      to   { opacity: 1; transform: translateY(0); }
    }
    .node {
      opacity: 0;
      animation: nodeIn 0.38s cubic-bezier(0.22, 1, 0.36, 1) forwards;
    }
  </style>
"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Romil Polara AI and Computer Vision Architecture Pipeline">
{style_block}  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="#0d1117" stroke="#30363d" />
  <path d="M 1 10.5 Q 1 1 10.5 1 L {width - 10.5} 1 Q {width - 1} 1 {width - 1} 10.5 L {width - 1} {header_h} L 1 {header_h} Z" fill="#161b22" />
  <line x1="1" y1="{header_h}" x2="{width - 1}" y2="{header_h}" stroke="#30363d" />
  <circle cx="18" cy="{header_h / 2}" r="5" fill="#ff5f56" />
  <circle cx="34" cy="{header_h / 2}" r="5" fill="#ffbd2e" />
  <circle cx="50" cy="{header_h / 2}" r="5" fill="#27c93f" />
  <text x="{width / 2}" y="{header_h / 2 + 4}" text-anchor="middle" fill="#8b949e" font-family="{font_family}" font-size="11.5">romil@github: ~/architecture --pipeline (Vision -&gt; Forensics -&gt; MARL -&gt; Prod)</text>
{chr(10).join(edges_svg)}
{chr(10).join(nodes_svg)}
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Render pipeline-hud.svg.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("pipeline-hud.svg"),
        help="Output SVG path (default: pipeline-hud.svg)",
    )
    args = parser.parse_args()

    static = os.environ.get("STATIC", "").strip() in {"1", "true", "TRUE", "yes"}
    svg = build_svg(static=static)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} (static={static})")


if __name__ == "__main__":
    main()

"""Convert a prepped RGBA portrait into a self-typing color ASCII SVG with YOLO HUD overlay.

Dark background (#0d1117) design:
- Transparent background (alpha < 110) becomes spaces so only the subject prints.
- Foreground luminance maps dark -> sparse and bright -> dense (no negative
  inversion of faces on dark terminals).
- True foreground RGB colors are gently saturated and shadow-lifted so eyes,
  glasses, hair, beard, and skin tones stay crisp and vivid on #0d1117.
- After the row-by-row SMIL typewriter reveal finishes, a YOLO-style object
  detection bounding box locks onto the subject's face with corner reticles
  and a confidence badge (`person 0.99 | AI/ML`).

Usage:
    python scripts/make_ascii_svg.py
    python scripts/make_ascii_svg.py --input source-prepped.png --output romil-ascii.svg
    STATIC=1 python scripts/make_ascii_svg.py
"""

from __future__ import annotations

import argparse
import html
import os
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

# Dark foreground -> sparse glyphs; bright highlights -> dense glyphs
COLOR_RAMP = ".:-=+*#%@"


def compute_grid_size(
    img_w: int,
    img_h: int,
    max_cols: int = 112,
    max_rows: int = 62,
    char_aspect: float = 0.54,
) -> tuple[int, int]:
    """Compute (cols, rows) preserving visual aspect ratio for monospace glyphs."""
    visual_ratio = img_w / max(img_h, 1)
    cols = max_cols
    rows = max(1, round(cols / visual_ratio * char_aspect))
    if rows > max_rows:
        rows = max_rows
        cols = max(1, round(rows * visual_ratio / char_aspect))
    return cols, rows


def lift_color(r: int, g: int, b: int, step: int = 8) -> str:
    """Lift deep shadows slightly for dark-mode visibility and quantize to hex."""
    def adj(c: int) -> int:
        lifted = 42 + int(((c / 255.0) ** 0.88) * 213)
        return min(255, max(0, round(lifted / step) * step))

    return f"#{adj(r):02x}{adj(g):02x}{adj(b):02x}"


def lum_to_char(lum: float) -> str:
    """Map luminance 0..255 (dark -> bright) to ASCII density ramp."""
    norm = max(0.0, min(1.0, lum / 255.0))
    idx = int(norm * (len(COLOR_RAMP) - 1) + 0.5)
    return COLOR_RAMP[idx]


def image_to_color_rows(
    input_path: Path, cols: int = 112, rows: int = 62
) -> list[list[tuple[str, str | None]]]:
    """Convert RGBA image to rows of (char, hex_color_or_None) tuples."""
    with Image.open(input_path) as img:
        rgba = img.convert("RGBA")
        alpha_chan = rgba.getchannel("A")
        rgb = rgba.convert("RGB")
        rgb = rgb.filter(ImageFilter.UnsharpMask(radius=1.2, percent=135, threshold=2))
        rgb = ImageEnhance.Color(rgb).enhance(1.25)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.12)
        enhanced = Image.merge("RGBA", (*rgb.split(), alpha_chan))

        grid_cols, grid_rows = compute_grid_size(enhanced.width, enhanced.height, cols, rows)
        resized = enhanced.resize((grid_cols, grid_rows), Image.Resampling.LANCZOS)

    if hasattr(resized, "get_flattened_data"):
        pixels = list(resized.get_flattened_data())
    else:
        pixels = list(resized.getdata())

    grid: list[list[tuple[str, str | None]]] = []
    for r in range(grid_rows):
        row_pixels = pixels[r * grid_cols : (r + 1) * grid_cols]
        row_cells: list[tuple[str, str | None]] = []
        for red, green, blue, alpha in row_pixels:
            if alpha < 110:
                row_cells.append((" ", None))
            else:
                lum = 0.299 * red + 0.587 * green + 0.114 * blue
                ch = lum_to_char(lum)
                color = lift_color(red, green, blue)
                row_cells.append((ch, color))
        grid.append(row_cells)
    return grid


def group_row_runs(row: list[tuple[str, str | None]]) -> tuple[int, list[tuple[str, str | None]]]:
    """Trim trailing spaces and merge adjacent cells sharing the same fill color."""
    last_fg = -1
    for idx, (ch, color) in enumerate(row):
        if color is not None and ch != " ":
            last_fg = idx
    if last_fg == -1:
        return 0, []

    trimmed = row[: last_fg + 1]
    runs: list[tuple[str, str | None]] = []
    cur_text: list[str] = []
    cur_color: str | None = trimmed[0][1]

    for ch, color in trimmed:
        if color == cur_color:
            cur_text.append(ch)
        else:
            runs.append(("".join(cur_text), cur_color))
            cur_text = [ch]
            cur_color = color
    if cur_text:
        runs.append(("".join(cur_text), cur_color))

    return len(trimmed), runs


def detect_head_bbox(grid: list[list[tuple[str, str | None]]]) -> tuple[int, int, int, int]:
    """Locate the face/head region in grid coordinates for the YOLO HUD box."""
    fg_coords = [
        (c, r)
        for r, row in enumerate(grid)
        for c, (_, color) in enumerate(row)
        if color is not None
    ]
    if not fg_coords:
        return (20, 4, 80, 40)

    min_r = min(r for _, r in fg_coords)
    max_r = max(r for _, r in fg_coords)
    head_bottom = min_r + int((max_r - min_r) * 0.64)

    head_xs = [c for c, r in fg_coords if r <= head_bottom]
    min_c = max(0, min(head_xs) - 2)
    max_c = min(len(grid[0]) - 1, max(head_xs) + 2)
    return (min_c, max(0, min_r - 1), max_c, head_bottom)


def build_yolo_overlay(
    bbox: tuple[int, int, int, int],
    pad_x: float,
    pad_top: float,
    char_w: float,
    line_h: float,
    font_family: str,
    appear_at: float,
    static: bool,
) -> str:
    """Build corner-reticle YOLO detection box and confidence tag."""
    c1, r1, c2, r2 = bbox
    bx = pad_x + c1 * char_w
    by = pad_top + r1 * line_h
    bw = max(40.0, (c2 - c1 + 1) * char_w)
    bh = max(40.0, (r2 - r1 + 1) * line_h)
    reticle = 16.0

    opacity_attr = 'opacity="1"' if static else 'opacity="0"'
    anim_tag = ""
    if not static:
        anim_tag = (
            f'    <animate attributeName="opacity" from="0" to="1" '
            f'begin="{appear_at:.2f}s" dur="0.28s" fill="freeze" />\n'
        )

    x1, y1 = bx, by
    x2, y2 = bx + bw, by + bh
    label_y = max(pad_top - 2.0, y1 - 19.0)

    return f"""  <g {opacity_attr}>
{anim_tag}    <rect x="{x1:.1f}" y="{y1:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="none" stroke="#39d353" stroke-width="1.1" stroke-dasharray="4 3" stroke-opacity="0.55" rx="2" />
    <path d="M {x1:.1f} {y1 + reticle:.1f} L {x1:.1f} {y1:.1f} L {x1 + reticle:.1f} {y1:.1f}" fill="none" stroke="#69f0a0" stroke-width="2.2" stroke-linecap="square" />
    <path d="M {x2 - reticle:.1f} {y1:.1f} L {x2:.1f} {y1:.1f} L {x2:.1f} {y1 + reticle:.1f}" fill="none" stroke="#69f0a0" stroke-width="2.2" stroke-linecap="square" />
    <path d="M {x1:.1f} {y2 - reticle:.1f} L {x1:.1f} {y2:.1f} L {x1 + reticle:.1f} {y2:.1f}" fill="none" stroke="#69f0a0" stroke-width="2.2" stroke-linecap="square" />
    <path d="M {x2 - reticle:.1f} {y2:.1f} L {x2:.1f} {y2:.1f} L {x2:.1f} {y2 - reticle:.1f}" fill="none" stroke="#69f0a0" stroke-width="2.2" stroke-linecap="square" />
    <rect x="{x1:.1f}" y="{label_y:.1f}" width="152" height="17" rx="3" fill="#39d353" />
    <text x="{x1 + 6:.1f}" y="{label_y + 12:.1f}" fill="#0d1117" font-family="{font_family}" font-size="10" font-weight="700">person 0.99 · AI/ML</text>
  </g>"""


def build_svg(grid: list[list[tuple[str, str | None]]], static: bool = False) -> str:
    """Render color ASCII rows into a terminal-framed SVG with SMIL wipe + YOLO HUD."""
    cols = max((len(row) for row in grid), default=1)
    rows = len(grid)

    font_size = 9.2
    char_w = 5.52
    line_h = 10.2
    pad_x = 18.0
    header_h = 32.0
    pad_top = header_h + 14.0
    footer_h = 26.0
    pad_bottom = 12.0 + footer_h

    content_w = cols * char_w
    width = round(content_w + pad_x * 2, 1)
    height = round(pad_top + rows * line_h + pad_bottom, 1)

    font_family = (
        "'JetBrains Mono', 'SFMono-Regular', 'DejaVu Sans Mono', "
        "'Liberation Mono', 'Courier New', monospace"
    )

    defs_parts: list[str] = []
    body_parts: list[str] = []

    row_stagger = 0.034
    row_dur = 0.24
    last_row_end = 0.0

    for r, row in enumerate(grid):
        char_len, runs = group_row_runs(row)
        if not runs:
            continue

        y_baseline = pad_top + (r + 0.82) * line_h
        clip_y = pad_top + r * line_h - 1.0
        clip_h = line_h + 2.0

        tspans: list[str] = []
        for text_chunk, color in runs:
            escaped = html.escape(text_chunk)
            if color is None:
                tspans.append(f'<tspan fill="#0d1117">{escaped}</tspan>')
            else:
                tspans.append(f'<tspan fill="{color}">{escaped}</tspan>')
        row_inner = "".join(tspans)

        if static:
            body_parts.append(
                f'  <text x="{pad_x:.1f}" y="{y_baseline:.1f}" '
                f'xml:space="preserve">{row_inner}</text>'
            )
            continue

        delay = r * row_stagger
        last_row_end = max(last_row_end, delay + row_dur)
        end_x = pad_x + char_len * char_w
        wipe_w = char_len * char_w + 4.0

        defs_parts.append(
            f'    <clipPath id="clip-{r}">\n'
            f'      <rect x="{pad_x:.1f}" y="{clip_y:.1f}" width="0" height="{clip_h:.1f}">\n'
            f'        <animate attributeName="width" from="0" to="{wipe_w:.1f}" '
            f'begin="{delay:.3f}s" dur="{row_dur:.3f}s" fill="freeze" />\n'
            f"      </rect>\n"
            f"    </clipPath>"
        )

        body_parts.append(
            f'  <text x="{pad_x:.1f}" y="{y_baseline:.1f}" '
            f'clip-path="url(#clip-{r})" xml:space="preserve">{row_inner}</text>'
        )

        cursor_y = pad_top + r * line_h + 1.0
        body_parts.append(
            f'  <rect x="{pad_x:.1f}" y="{cursor_y:.1f}" width="{char_w:.1f}" '
            f'height="{line_h - 2.0:.1f}" fill="#39d353" opacity="0">\n'
            f'    <set attributeName="opacity" to="0.9" begin="{delay:.3f}s" dur="{row_dur:.3f}s" />\n'
            f'    <animate attributeName="x" from="{pad_x:.1f}" to="{end_x:.1f}" '
            f'begin="{delay:.3f}s" dur="{row_dur:.3f}s" fill="freeze" />\n'
            f"  </rect>"
        )

    bbox = detect_head_bbox(grid)
    yolo_overlay = build_yolo_overlay(
        bbox=bbox,
        pad_x=pad_x,
        pad_top=pad_top,
        char_w=char_w,
        line_h=line_h,
        font_family=font_family,
        appear_at=last_row_end + 0.08,
        static=static,
    )

    defs_block = ""
    if defs_parts:
        defs_block = "  <defs>\n" + "\n".join(defs_parts) + "\n  </defs>\n"

    text_group = "\n".join(body_parts)
    footer_y = height - 10.0
    footer_line_y = height - footer_h

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Color ASCII portrait of Romil Polara with YOLO vision overlay">
{defs_block}  <rect x="0.5" y="0.5" width="{width - 1:.1f}" height="{height - 1:.1f}" rx="10" fill="#0d1117" stroke="#30363d" />
  <path d="M 1 10.5 Q 1 1 10.5 1 L {width - 10.5:.1f} 1 Q {width - 1:.1f} 1 {width - 1:.1f} 10.5 L {width - 1:.1f} {header_h:.1f} L 1 {header_h:.1f} Z" fill="#161b22" />
  <line x1="1" y1="{header_h:.1f}" x2="{width - 1:.1f}" y2="{header_h:.1f}" stroke="#30363d" />
  <circle cx="18" cy="{header_h / 2:.1f}" r="5" fill="#ff5f56" />
  <circle cx="34" cy="{header_h / 2:.1f}" r="5" fill="#ffbd2e" />
  <circle cx="50" cy="{header_h / 2:.1f}" r="5" fill="#27c93f" />
  <text x="{width / 2:.1f}" y="{header_h / 2 + 4:.1f}" text-anchor="middle" fill="#8b949e" font-family="{font_family}" font-size="11.5">vision://romil@github · stream.ascii</text>
  <g font-family="{font_family}" font-size="{font_size}" letter-spacing="0">
{text_group}
  </g>
{yolo_overlay}
  <line x1="1" y1="{footer_line_y:.1f}" x2="{width - 1:.1f}" y2="{footer_line_y:.1f}" stroke="#21262d" />
  <circle cx="18" cy="{footer_y - 3.5:.1f}" r="3.5" fill="#39d353" />
  <text x="28" y="{footer_y:.1f}" fill="#8b949e" font-family="{font_family}" font-size="10.5">YOLOv11-ASCII · {cols}x{rows} · RGB-CLAHE</text>
  <text x="{width - 16:.1f}" y="{footer_y:.1f}" text-anchor="end" fill="#39d353" font-family="{font_family}" font-size="10.5">LOCKED [0.99]</text>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert prepped PNG into self-typing color ASCII SVG.")
    parser.add_argument(
        "-i",
        "--input",
        type=Path,
        default=Path("source-prepped.png"),
        help="Input prepped RGBA PNG (default: source-prepped.png)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("romil-ascii.svg"),
        help="Output SVG path (default: romil-ascii.svg)",
    )
    parser.add_argument("--cols", type=int, default=112, help="Max columns (default: 112)")
    parser.add_argument("--rows", type=int, default=62, help="Max rows (default: 62)")
    args = parser.parse_args()

    static = os.environ.get("STATIC", "").strip() in {"1", "true", "TRUE", "yes"}
    grid = image_to_color_rows(args.input, cols=args.cols, rows=args.rows)
    svg = build_svg(grid, static=static)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output} ({len(grid)} rows, {len(svg) // 1024} KB, static={static})")


if __name__ == "__main__":
    main()

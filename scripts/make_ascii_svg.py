"""Convert a prepped RGBA portrait into a self-typing color ASCII SVG.

Dark background (#0d1117) design:
- Transparent background (alpha < 110) becomes spaces so only the subject prints.
- Foreground luminance maps dark -> sparse and bright -> dense (no negative
  inversion of faces on dark terminals).
- True foreground RGB colors are gently saturated and shadow-lifted so eyes,
  glasses, hair, beard, and skin tones stay crisp and vivid on #0d1117.
- Adjacent cells sharing the same quantized hex color are grouped into <tspan>
  runs for compact SVG output.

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
        # Crisp facial details (eyes, glasses, beard) before downsampling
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


def build_svg(grid: list[list[tuple[str, str | None]]], static: bool = False) -> str:
    """Render color ASCII rows into a terminal-framed SVG with SMIL wipe."""
    cols = max((len(row) for row in grid), default=1)
    rows = len(grid)

    font_size = 9.2
    char_w = 5.52
    line_h = 10.2
    pad_x = 18.0
    header_h = 32.0
    pad_top = header_h + 12.0
    pad_bottom = 16.0

    content_w = cols * char_w
    width = round(content_w + pad_x * 2, 1)
    height = round(pad_top + rows * line_h + pad_bottom, 1)

    # 0.60em monospace fonts first so grid spacing aligns across OSes
    font_family = (
        "'JetBrains Mono', 'SFMono-Regular', 'DejaVu Sans Mono', "
        "'Liberation Mono', 'Courier New', monospace"
    )

    defs_parts: list[str] = []
    body_parts: list[str] = []

    row_stagger = 0.036
    row_dur = 0.26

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

    defs_block = ""
    if defs_parts:
        defs_block = "  <defs>\n" + "\n".join(defs_parts) + "\n  </defs>\n"

    text_group = "\n".join(body_parts)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Color ASCII portrait of Romil Polara">
{defs_block}  <rect x="0.5" y="0.5" width="{width - 1:.1f}" height="{height - 1:.1f}" rx="10" fill="#0d1117" stroke="#30363d" />
  <path d="M 1 10.5 Q 1 1 10.5 1 L {width - 10.5:.1f} 1 Q {width - 1:.1f} 1 {width - 1:.1f} 10.5 L {width - 1:.1f} {header_h:.1f} L 1 {header_h:.1f} Z" fill="#161b22" />
  <line x1="1" y1="{header_h:.1f}" x2="{width - 1:.1f}" y2="{header_h:.1f}" stroke="#30363d" />
  <circle cx="18" cy="{header_h / 2:.1f}" r="5" fill="#ff5f56" />
  <circle cx="34" cy="{header_h / 2:.1f}" r="5" fill="#ffbd2e" />
  <circle cx="50" cy="{header_h / 2:.1f}" r="5" fill="#27c93f" />
  <text x="{width / 2:.1f}" y="{header_h / 2 + 4:.1f}" text-anchor="middle" fill="#8b949e" font-family="{font_family}" font-size="11.5">romil@github: ~/portrait.ascii</text>
  <g font-family="{font_family}" font-size="{font_size}" letter-spacing="0">
{text_group}
  </g>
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

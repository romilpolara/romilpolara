"""Prepare a portrait photo for color or monochrome ASCII conversion.

Steps:
1. Remove background with rembg so only the subject remains.
2. Boost local contrast on the luminance channel (LAB + OpenCV CLAHE) while
   preserving natural skin, hair, and clothing colors.
3. Save RGBA source-prepped.png with a clean alpha cutout mask.

Usage:
    python scripts/prep_photo.py source-photo.jpg
    python scripts/prep_photo.py source-photo.jpg --output source-prepped.png
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps
from rembg import remove


def prep_photo(input_path: Path, output_path: Path) -> None:
    """Isolate subject, enhance local contrast in LAB space, and save RGBA PNG."""
    with Image.open(input_path) as img:
        img = ImageOps.exif_transpose(img).convert("RGBA")

    # 1. Remove background
    cutout = remove(img)
    rgba = np.array(cutout)
    rgb = rgba[:, :, :3]
    alpha = rgba[:, :, 3]

    # 2. Boost local contrast with CLAHE on L channel only (preserves natural colors)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l_enhanced = clahe.apply(l_chan)

    # Blend slightly with original luminance so skin texture stays natural
    l_blended = cv2.addWeighted(l_enhanced, 0.72, l_chan, 0.28, 0)
    enhanced_rgb = cv2.cvtColor(cv2.merge((l_blended, a_chan, b_chan)), cv2.COLOR_LAB2RGB)

    # Zero out fully transparent pixels to keep PNG clean and compressible
    out_rgba = np.dstack((enhanced_rgb, alpha))
    out_rgba[alpha == 0] = [0, 0, 0, 0]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out_rgba, mode="RGBA").save(output_path)
    print(f"Saved prepped portrait to {output_path} ({out_rgba.shape[1]}x{out_rgba.shape[0]} RGBA)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare a photo for ASCII SVG generation.")
    parser.add_argument("input", type=Path, help="Path to source photo (e.g. source-photo.jpg)")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("source-prepped.png"),
        help="Output RGBA PNG path (default: source-prepped.png)",
    )
    args = parser.parse_args()
    prep_photo(args.input, args.output)


if __name__ == "__main__":
    main()

"""Stamp a fresh ?v=<epoch> cache-buster on SVG URLs in README.md.

GitHub's Camo image proxy caches README SVGs aggressively when their src URL
stays unchanged. Updating the query parameter whenever SVGs are regenerated
forces GitHub to fetch the latest rendered SVGs immediately.

Usage:
    python scripts/update_readme_cache.py
"""

from __future__ import annotations

import argparse
import re
import time
from pathlib import Path

URL_RE = re.compile(
    r"(https://raw\.githubusercontent\.com/[^/]+/[^/]+/[^/]+/[^\"'\s?]+\.svg)(?:\?v=\d+)?"
)


def bump_cache_buster(readme_path: Path, version: int) -> bool:
    """Replace or append ?v=<version> on raw.githubusercontent.com SVG URLs."""
    original = readme_path.read_text(encoding="utf-8")
    updated = URL_RE.sub(rf"\1?v={version}", original)
    if updated == original:
        return False
    readme_path.write_text(updated, encoding="utf-8")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Update ?v=<timestamp> on SVG URLs in README.md.")
    parser.add_argument(
        "-r",
        "--readme",
        type=Path,
        default=Path("README.md"),
        help="Path to README.md (default: README.md)",
    )
    parser.add_argument(
        "--version",
        type=int,
        default=int(time.time()),
        help="Numeric cache-buster version (default: current Unix timestamp)",
    )
    args = parser.parse_args()

    changed = bump_cache_buster(args.readme, args.version)
    print(f"Updated {args.readme} SVG cache-buster -> v={args.version} (changed={changed})")


if __name__ == "__main__":
    main()

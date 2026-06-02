"""Resize generated brand assets to the exact YouTube-spec dimensions.

Re-run any time you regenerate logo/banner/thumbnail with an AI tool that
emits a non-conforming aspect ratio. Idempotent.
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image

ASSETS = Path(__file__).parent / "assets"

SPECS = {
    "logo.png":              (1024, 1024),   # square avatar
    "banner.png":            (2560, 1440),   # 16:9 channel banner
    "thumbnail_template.png": (1280, 720),    # 16:9 thumbnail
}


def fit_to_spec(src: Path, target_w: int, target_h: int) -> None:
    im = Image.open(src).convert("RGB")
    sw, sh = im.size
    target_ratio = target_w / target_h
    src_ratio = sw / sh

    if abs(src_ratio - target_ratio) < 0.001:
        resized = im.resize((target_w, target_h), Image.LANCZOS)
    elif src_ratio > target_ratio:
        new_w = int(sh * target_ratio)
        left = (sw - new_w) // 2
        cropped = im.crop((left, 0, left + new_w, sh))
        resized = cropped.resize((target_w, target_h), Image.LANCZOS)
    else:
        new_h = int(sw / target_ratio)
        top = (sh - new_h) // 2
        cropped = im.crop((0, top, sw, top + new_h))
        resized = cropped.resize((target_w, target_h), Image.LANCZOS)

    resized.save(src, "PNG", optimize=True)
    print(f"  {src.name}: {sw}x{sh} -> {target_w}x{target_h}")


def main() -> None:
    print(f"resizing assets in {ASSETS}")
    for name, (w, h) in SPECS.items():
        path = ASSETS / name
        if not path.exists():
            print(f"  {name}: MISSING, skipping")
            continue
        fit_to_spec(path, w, h)
    print("done.")


if __name__ == "__main__":
    main()

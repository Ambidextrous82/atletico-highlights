"""Generate all PWA, Android maskable, iOS, and favicon icons from the official crest master PNG.

Usage: python scripts/generate_icons.py

Source of truth: ``scripts/assets/crest-master.png`` (official 512x512 RGBA crest).
Outputs in ``docs/icons/``:
  - ``favicon-crest.png`` (192x192, transparent RGBA, browser tab & topbar logo)
  - ``icon-192.png`` / ``icon-512.png`` (transparent RGBA, manifest ``purpose: "any"``)
  - ``icon-maskable-192.png`` / ``icon-maskable-512.png`` (opaque #0B0E1E dark navy,
    centered inside the Android maskable safe circle so there is no white border and zero clipping)
  - ``apple-touch-icon.png`` (180x180, opaque #0B0E1E dark navy, balanced iOS safe padding)
"""
from __future__ import annotations

import math
from pathlib import Path
from PIL import Image

DARK_NAVY = (11, 14, 30, 255)  # #0B0E1E (matches manifest background_color)
TRANSPARENT = (0, 0, 0, 0)

ROOT = Path(__file__).resolve().parent.parent
MASTER_PATH = Path(__file__).resolve().parent / "assets" / "crest-master.png"
OUT_DIR = ROOT / "docs" / "icons"


def _enclosing_circle(crop: Image.Image) -> tuple[float, float, float]:
    """Find a tight enclosing circle (cx, cy, radius) for all opaque pixels."""
    cw, ch = crop.size
    px = crop.load()
    pts: list[tuple[int, int]] = []
    for y in range(ch):
        xs = [x for x in range(cw) if px[x, y][3] > 20]
        if xs:
            pts.append((xs[0], y))
            pts.append((xs[-1], y))

    best_r2 = float("inf")
    best_c = (cw / 2.0, ch / 2.0)
    for dx in range(-40, 41, 2):
        for dy in range(-40, 41, 2):
            cx, cy = cw / 2.0 + dx, ch / 2.0 + dy
            r2 = max((x - cx) ** 2 + (y - cy) ** 2 for x, y in pts)
            if r2 < best_r2:
                best_r2 = r2
                best_c = (cx, cy)
    return best_c[0], best_c[1], math.sqrt(best_r2)


def _save_transparent(master: Image.Image, path: Path, size: int) -> None:
    """Keep transparent RGBA crest for browser tabs, topbar, and ``purpose: any``."""
    img = master.resize((size, size), Image.Resampling.LANCZOS) if master.size != (size, size) else master.copy()
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG", optimize=True)
    print(f"wrote {path} ({size}x{size} RGBA transparent, {path.stat().st_size} bytes)")


def _save_maskable(
    crop: Image.Image,
    circle: tuple[float, float, float],
    path: Path,
    size: int,
    safe_radius_ratio: float = 0.355,
) -> None:
    """Place crest inside solid #0B0E1E background within Android maskable safe circle.

    W3C maskable safe zone is diameter 80% (radius 0.40). Using 0.355 (71% diameter)
    guarantees full logo visibility across circle, squircle, and rounded-square masks
    with zero white adaptive-icon border.
    """
    cx, cy, radius = circle
    cw, ch = crop.size
    scale = (safe_radius_ratio * size) / radius
    nw, nh = round(cw * scale), round(ch * scale)
    resized = crop.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), DARK_NAVY)
    ox = round(size / 2.0 - cx * scale)
    oy = round(size / 2.0 - cy * scale)
    canvas.alpha_composite(resized, (ox, oy))
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path, format="PNG", optimize=True)
    print(f"wrote {path} ({size}x{size} opaque #0B0E1E maskable, {path.stat().st_size} bytes)")


def _save_apple_touch(crop: Image.Image, path: Path, size: int = 180, fill_ratio: float = 0.78) -> None:
    """iOS home icon: solid #0B0E1E background with balanced padding for rounded-square mask."""
    cw, ch = crop.size
    scale = (size * fill_ratio) / max(cw, ch)
    nw, nh = round(cw * scale), round(ch * scale)
    resized = crop.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), DARK_NAVY)
    ox = round((size - nw) / 2.0)
    oy = round((size - nh) / 2.0)
    canvas.alpha_composite(resized, (ox, oy))
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path, format="PNG", optimize=True)
    print(f"wrote {path} ({size}x{size} opaque #0B0E1E iOS, {path.stat().st_size} bytes)")


def main() -> None:
    if not MASTER_PATH.exists():
        raise FileNotFoundError(f"Master crest PNG not found: {MASTER_PATH}")
    master = Image.open(MASTER_PATH).convert("RGBA")
    bbox = master.getbbox()
    if not bbox:
        raise ValueError("Master crest PNG is completely transparent")
    crop = master.crop(bbox)
    circle = _enclosing_circle(crop)

    _save_transparent(master, OUT_DIR / "favicon-crest.png", 192)
    _save_transparent(master, OUT_DIR / "icon-192.png", 192)
    _save_transparent(master, OUT_DIR / "icon-512.png", 512)
    _save_maskable(crop, circle, OUT_DIR / "icon-maskable-192.png", 192)
    _save_maskable(crop, circle, OUT_DIR / "icon-maskable-512.png", 512)
    _save_apple_touch(crop, OUT_DIR / "apple-touch-icon.png", 180)


if __name__ == "__main__":
    main()


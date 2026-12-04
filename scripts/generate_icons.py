"""Generate PWA / iOS icons (Draft A: Classic Crest, stdlib only).

Usage: python scripts/generate_icons.py
"""
import math
import struct
import zlib
from pathlib import Path

NAVY = (39, 46, 97)
RED = (203, 53, 36)
WHITE = (255, 255, 255)
GREEN = (15, 123, 63)
BROWN = (124, 77, 43)
DARK = (17, 24, 39)
SS = 3  # supersampling per axis

# 5-pointed stars along the top-left & diagonal navy band (normalized [0, 1])
STARS = [
    (0.21, 0.19, 0.040),
    (0.47, 0.175, 0.034),
    (0.73, 0.175, 0.034),
    (0.51, 0.365, 0.032),
    (0.32, 0.525, 0.032),
]


def in_star(x: float, y: float, cx: float, cy: float, r: float) -> bool:
    dx, dy = x - cx, y - cy
    dist = math.hypot(dx, dy)
    if dist > r:
        return False
    ang = math.atan2(dy, dx) + math.pi / 2.0
    sector = (ang % (2.0 * math.pi / 5.0)) / (2.0 * math.pi / 5.0)
    # Linear interpolation between outer radius r and inner radius 0.4*r
    t = abs(sector - 0.5) * 2.0
    return dist <= r * (0.4 + 0.6 * t)


def in_shield(x: float, y: float, inset: float = 0.0) -> bool:
    """Shield matching Draft A SVG: M18,14 H102 V68 C102,90 60,108 60,108 C18,90 18,68 Z (in /120)."""
    left = 0.15 + inset
    right = 0.85 - inset
    top = 0.117 + inset
    mid_y = 0.567 - inset * 0.4
    bot_y = 0.90 - inset * 1.15
    if x < left or x > right or y < top or y > bot_y:
        return False
    if y <= mid_y:
        return True
    # Lower curved V-taper
    t = (y - mid_y) / max(1e-6, bot_y - mid_y)
    half_w = (right - left) * 0.5 * (1.0 - t * t * 0.35 - t * 0.65)
    return abs(x - 0.5) <= half_w


def color_at(x: float, y: float):
    # Bottom-right play badge (drawn over shield edge)
    px, py = 0.733, 0.733
    pr = math.hypot(x - px, y - py)
    if pr <= 0.133:
        # White play triangle inside crimson circle
        if 0.700 <= x <= 0.800:
            half = (0.800 - x) / 0.100 * 0.058
            if abs(y - py) <= half:
                return WHITE
        return RED
    if pr <= 0.154:
        return WHITE

    # Outer navy background
    if not in_shield(x, y, 0.0):
        return NAVY
    # White shield border
    if not in_shield(x, y, 0.028):
        return WHITE

    # Diagonal navy sash: line from (0.85, 0.117) to (0.15, 0.717)
    sash_y = 0.117 + (0.85 - x) * (0.60 / 0.70)
    if y <= sash_y:
        # White triangle (Madrid bear & strawberry tree)
        if x >= 0.267 and y >= 0.233 and y <= 0.233 + (0.617 - x) * (0.30 / 0.35):
            # Tree trunk
            if 0.325 <= x <= 0.350 and 0.330 <= y <= 0.440:
                return BROWN
            # Tree crown + berries
            if math.hypot(x - 0.337, y - 0.305) <= 0.055:
                for bx, by in ((0.318, 0.297), (0.354, 0.292), (0.342, 0.322)):
                    if math.hypot(x - bx, y - by) <= 0.009:
                        return RED
                return GREEN
            # Bear silhouette
            if 0.358 <= x <= 0.405 and 0.375 <= y <= 0.440:
                if math.hypot(x - 0.382, y - 0.398) <= 0.022 or (0.364 <= x <= 0.398 and 0.395 <= y <= 0.440):
                    return DARK
            return WHITE

        # White stars on navy band
        for sx, sy, sr in STARS:
            if in_star(x, y, sx, sy, sr):
                return WHITE
        return NAVY

    # Lower-right vertical Rojiblanco stripes
    stripe_idx = int((x - 0.15) / 0.10)
    return RED if stripe_idx % 2 == 1 else WHITE


def render(size: int):
    rows = []
    n = SS * SS
    for j in range(size):
        row = bytearray([0])
        for i in range(size):
            r = g = b = 0
            for sj in range(SS):
                for si in range(SS):
                    c = color_at((i + (si + 0.5) / SS) / size, (j + (sj + 0.5) / SS) / size)
                    r += c[0]
                    g += c[1]
                    b += c[2]
            row += bytes((r // n, g // n, b // n))
        rows.append(bytes(row))
    return rows


def write_png(path: Path, size: int):
    raw = b"".join(render(size))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    print(f"wrote {path} ({size}x{size}, {len(png)} bytes)")


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "docs" / "icons"
    write_png(out / "icon-192.png", 192)
    write_png(out / "icon-512.png", 512)
    write_png(out / "apple-touch-icon.png", 180)

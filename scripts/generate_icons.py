"""Generate PWA / iOS icons (Draft A: Classic Crest, transparent RGBA for web/favicon, stdlib only).

Usage: python scripts/generate_icons.py
"""
import math
import struct
import zlib
from pathlib import Path

NAVY = (39, 46, 97, 255)
RED = (203, 53, 36, 255)
WHITE = (255, 255, 255, 255)
GREEN = (15, 123, 63, 255)
BROWN = (124, 77, 43, 255)
DARK = (17, 24, 39, 255)
TRANSPARENT = (0, 0, 0, 0)
IOS_BG = (11, 14, 30, 255)
SS = 3  # supersampling per axis

# 5-pointed stars along the top-left & diagonal navy band (normalized [0, 1])
STARS = [
    (0.18, 0.16, 0.044),
    (0.47, 0.145, 0.038),
    (0.76, 0.145, 0.038),
    (0.51, 0.355, 0.036),
    (0.30, 0.535, 0.036),
]


def in_star(x: float, y: float, cx: float, cy: float, r: float) -> bool:
    dx, dy = x - cx, y - cy
    dist = math.hypot(dx, dy)
    if dist > r:
        return False
    ang = math.atan2(dy, dx) + math.pi / 2.0
    sector = (ang % (2.0 * math.pi / 5.0)) / (2.0 * math.pi / 5.0)
    t = abs(sector - 0.5) * 2.0
    return dist <= r * (0.4 + 0.6 * t)


def in_shield(x: float, y: float, inset: float = 0.0) -> bool:
    """Full-size shield (x in [0.10, 0.90], y in [0.07, 0.94])."""
    left = 0.10 + inset
    right = 0.90 - inset
    top = 0.07 + inset
    mid_y = 0.57 - inset * 0.4
    bot_y = 0.94 - inset * 1.15
    if x < left or x > right or y < top or y > bot_y:
        return False
    if y <= mid_y:
        return True
    t = (y - mid_y) / max(1e-6, bot_y - mid_y)
    half_w = (right - left) * 0.5 * (1.0 - t * t * 0.35 - t * 0.65)
    return abs(x - 0.5) <= half_w


def color_at(x: float, y: float, bg=TRANSPARENT, scale: float = 1.0):
    if scale != 1.0:
        nx = (x - 0.5) / scale + 0.5
        ny = (y - 0.5) / scale + 0.5
        if nx < 0.0 or nx > 1.0 or ny < 0.0 or ny > 1.0:
            return bg
        x, y = nx, ny

    # Bottom-right play badge (drawn over shield edge)
    px, py = 0.76, 0.75
    pr = math.hypot(x - px, y - py)
    if pr <= 0.145:
        if 0.722 <= x <= 0.832:
            half = (0.832 - x) / 0.110 * 0.064
            if abs(y - py) <= half:
                return WHITE
        return RED
    if pr <= 0.168:
        return WHITE

    if not in_shield(x, y, 0.0):
        return bg
    if not in_shield(x, y, 0.032):
        return WHITE

    # Diagonal navy sash: from (0.90, 0.07) to (0.10, 0.75)
    sash_y = 0.07 + (0.90 - x) * (0.68 / 0.80)
    if y <= sash_y:
        # White triangle (Madrid bear & strawberry tree)
        if x >= 0.23 and y >= 0.20 and y <= 0.20 + (0.63 - x) * (0.34 / 0.40):
            if 0.295 <= x <= 0.323 and 0.305 <= y <= 0.425:
                return BROWN
            if math.hypot(x - 0.309, y - 0.280) <= 0.060:
                for bx, by in ((0.288, 0.270), (0.328, 0.265), (0.314, 0.298)):
                    if math.hypot(x - bx, y - by) <= 0.010:
                        return RED
                return GREEN
            if 0.332 <= x <= 0.385 and 0.355 <= y <= 0.425:
                if math.hypot(x - 0.358, y - 0.380) <= 0.024 or (0.338 <= x <= 0.378 and 0.376 <= y <= 0.425):
                    return DARK
            return WHITE

        for sx, sy, sr in STARS:
            if in_star(x, y, sx, sy, sr):
                return WHITE
        return NAVY

    stripe_idx = int((x - 0.10) / 0.114)
    return RED if stripe_idx % 2 == 1 else WHITE


def render(size: int, bg=TRANSPARENT, scale: float = 1.0):
    rows = []
    n = SS * SS
    for j in range(size):
        row = bytearray([0])
        for i in range(size):
            r = g = b = a = 0
            for sj in range(SS):
                for si in range(SS):
                    c = color_at((i + (si + 0.5) / SS) / size, (j + (sj + 0.5) / SS) / size, bg, scale=scale)
                    # Premultiply alpha for clean transparent edges
                    ca = c[3]
                    r += c[0] * ca
                    g += c[1] * ca
                    b += c[2] * ca
                    a += ca
            if a == 0:
                row += b"\x00\x00\x00\x00"
            else:
                row += bytes((r // a, g // a, b // a, a // n))
        rows.append(bytes(row))
    return rows


def write_png(path: Path, size: int, bg=TRANSPARENT, scale: float = 1.0):
    raw = b"".join(render(size, bg, scale=scale))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    # Color type 6 = RGBA
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    print(f"wrote {path} ({size}x{size} RGBA, {len(png)} bytes)")


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "docs" / "icons"
    # scale=0.66 ensures the shield fits within the 80% circle safe zone for Android maskable icons
    write_png(out / "icon-192.png", 192, TRANSPARENT, scale=0.66)
    write_png(out / "icon-512.png", 512, TRANSPARENT, scale=0.66)
    # iOS turns transparent apple-touch-icon into black, so keep solid dark navy background with safe margin
    write_png(out / "apple-touch-icon.png", 180, IOS_BG, scale=0.70)
    write_png(out / "favicon-crest.png", 192, TRANSPARENT, scale=0.88)

"""Generate circular PWA / iOS icons (stdlib only).
Rojiblancos red/white stripes + official navy/blue crest ring + compact play mark.

Usage: python scripts/generate_icons.py
"""
import struct
import zlib
from pathlib import Path

RED = (203, 53, 36)       # #CB3524 Atlético Crimson Red
WHITE = (255, 255, 255)   # #FFFFFF
NAVY = (39, 46, 97)       # #272E61 Atlético Navy Blue
BLUE = (29, 78, 168)      # #1D4EA8 Vibrant Royal Blue accent
BG_DARK = (11, 16, 38)    # #0B1026 Deep Midnight backdrop
SS = 3  # supersampling per axis


def color_at(x: float, y: float):
    """x, y in [0, 1]. Circular crest emblem on deep navy backdrop."""
    dx, dy = x - 0.5, y - 0.5
    r2 = dx * dx + dy * dy

    # Outer backdrop outside circular badge
    if r2 > 0.455 ** 2:
        return BG_DARK
    # Outer white trim ring
    if r2 > 0.43 ** 2:
        return WHITE
    # Official Atlético navy outer ring
    if r2 > 0.365 ** 2:
        return NAVY

    # Inner circular field:
    # Top-left diagonal / upper area: Rojiblancos red & white stripes
    # Lower/right crest block: Atlético blue (#1D4EA8 -> #272E61)
    # Compact white play triangle dead-center
    if 0.455 <= x <= 0.585:
        half = (0.585 - x) / (0.585 - 0.455) * 0.082
        if abs(y - 0.5) <= half:
            return WHITE

    if x + y * 0.55 < 0.72:
        return RED if int(x * 8) % 2 == 0 else WHITE
    return BLUE if r2 < 0.25 ** 2 else NAVY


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

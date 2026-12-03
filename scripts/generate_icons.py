"""Generate PWA / iOS icons (stdlib only). Rojiblancos stripes + navy badge + play symbol.

Usage: python scripts/generate_icons.py
"""
import struct
import zlib
from pathlib import Path

RED = (203, 53, 36)
WHITE = (255, 255, 255)
NAVY = (39, 46, 97)
SS = 3  # supersampling per axis


def color_at(x: float, y: float):
    """x, y in [0,1]. Full-bleed design so it stays safe for maskable icons."""
    dx, dy = x - 0.5, y - 0.5
    r2 = dx * dx + dy * dy
    # Navy badge (radius .31) with white ring (.31-.345); content within maskable safe zone (.4)
    if r2 <= 0.31 ** 2:
        # play triangle: vertices (.41,.34) (.41,.66) (.69,.50) -> centered visually
        px, py = x, y
        if 0.405 <= px <= 0.675:
            half = (0.675 - px) / (0.675 - 0.405) * 0.165
            if abs(py - 0.5) <= half:
                return WHITE
        return NAVY
    if r2 <= 0.345 ** 2:
        return WHITE
    # Rojiblanco vertical stripes (7 bands, red first)
    return RED if int(x * 7) % 2 == 0 else WHITE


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
                    r += c[0]; g += c[1]; b += c[2]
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

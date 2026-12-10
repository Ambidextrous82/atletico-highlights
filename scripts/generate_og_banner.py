"""Generate 1200x630 Open Graph / KakaoTalk Share banner (docs/icons/og-banner.png).

Uses the official master crest (`scripts/assets/crest-master.png`) and Broadcast Dark
Rojiblancos styling with subtle football pitch geometry.

Usage: python scripts/generate_og_banner.py
"""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
MASTER_PATH = Path(__file__).resolve().parent / "assets" / "crest-master.png"
OUT_PATH = ROOT / "docs" / "icons" / "og-banner.png"

FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
KR_INDEX = 1

W, H = 1200, 630


def _gradient_bg() -> Image.Image:
    bg = Image.new("RGBA", (W, H), (7, 9, 20, 255))
    px = bg.load()
    for y in range(H):
        ty = y / (H - 1)
        for x in range(W):
            tx = x / (W - 1)
            r = int(7 + 15 * tx + 5 * ty)
            g = int(10 + 18 * tx + 6 * ty)
            b = int(24 + 34 * tx + 10 * ty)
            px[x, y] = (r, g, b, 255)

    # Subtle crimson radial glow behind left crest & subtle navy glow top-right
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-80, -100, 560, 520), fill=(203, 53, 36, 52))
    gd.ellipse((740, -140, 1340, 440), fill=(39, 76, 178, 48))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=95))
    return Image.alpha_composite(bg, glow)


def _draw_pitch_wireframe(canvas: Image.Image) -> Image.Image:
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    line = (255, 255, 255, 26)
    accent = (255, 255, 255, 18)

    # Half-pitch technical outline on the right side
    x0, y0, x1, y1 = 760, 58, 1146, 540
    d.rectangle((x0, y0, x1, y1), outline=line, width=2)
    # Center line & circle
    mid_y = (y0 + y1) // 2
    d.line((x0, mid_y, x1, mid_y), fill=accent, width=2)
    d.ellipse((x0 + 115, mid_y - 72, x1 - 115, mid_y + 72), outline=line, width=2)
    d.ellipse((x0 + 189, mid_y - 4, x0 + 197, mid_y + 4), fill=line)
    # Top penalty box
    d.rectangle((x0 + 78, y0, x1 - 78, y0 + 96), outline=accent, width=2)
    d.rectangle((x0 + 132, y0, x1 - 132, y0 + 38), outline=accent, width=2)
    # Bottom penalty box
    d.rectangle((x0 + 78, y1 - 96, x1 - 78, y1), outline=accent, width=2)
    d.rectangle((x0 + 132, y1 - 38, x1 - 132, y1), outline=accent, width=2)

    return Image.alpha_composite(canvas, overlay)


def main() -> None:
    if not MASTER_PATH.exists():
        raise FileNotFoundError(f"Master crest not found: {MASTER_PATH}")

    canvas = _gradient_bg()
    canvas = _draw_pitch_wireframe(canvas)

    # Paste crisp official crest on top-left
    master = Image.open(MASTER_PATH).convert("RGBA")
    bbox = master.getbbox()
    crest = master.crop(bbox) if bbox else master
    target_h = 192
    scale = target_h / crest.height
    crest = crest.resize((round(crest.width * scale), target_h), Image.Resampling.LANCZOS)
    canvas.alpha_composite(crest, (76, 86))

    draw = ImageDraw.Draw(canvas)

    f_title = ImageFont.truetype(FONT_BOLD, 76, index=KR_INDEX)
    f_sub = ImageFont.truetype(FONT_BOLD, 34, index=KR_INDEX)
    f_meta = ImageFont.truetype(FONT_REG, 24, index=KR_INDEX)
    f_pill = ImageFont.truetype(FONT_BOLD, 24, index=KR_INDEX)

    # Brand Headline next to crest
    tx = 76 + crest.width + 34
    draw.text((tx, 88), "ATLETI", font=f_title, fill=(255, 255, 255, 255))
    draw.text((tx, 174), "HIGHLIGHTS", font=f_title, fill=(239, 77, 60, 255))

    # Subtitle & sources
    draw.text((82, 336), "아틀레티코 마드리드 경기 하이라이트 모음", font=f_sub, fill=(242, 245, 252, 255))
    draw.text((82, 396), "공식 채널 · 쿠팡플레이 스포츠 · SPOTV · LaLiga · UCL", font=f_meta, fill=(156, 168, 200, 255))

    # Pill badge at bottom-left
    pill_text = "30분마다 자동 업데이트"
    pb = draw.textbbox((0, 0), pill_text, font=f_pill)
    pw, ph = pb[2] - pb[0], pb[3] - pb[1]
    px0, py0 = 82, 474
    px1, py1 = px0 + pw + 48, py0 + ph + 28
    draw.rounded_rectangle((px0, py0, px1, py1), radius=(py1 - py0) // 2, fill=(203, 53, 36, 255))
    draw.text((px0 + 24, py0 + 10), pill_text, font=f_pill, fill=(255, 255, 255, 255))

    # Bottom Rojiblancos tri-color broadcast accent bar
    bar_h = 10
    draw.rectangle((0, H - bar_h, W // 3, H), fill=(203, 53, 36, 255))
    draw.rectangle((W // 3, H - bar_h, (W * 2) // 3, H), fill=(245, 247, 252, 255))
    draw.rectangle(((W * 2) // 3, H - bar_h, W, H), fill=(39, 46, 97, 255))

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(OUT_PATH, format="PNG", optimize=True)
    print(f"wrote {OUT_PATH} ({W}x{H}, {OUT_PATH.stat().st_size} bytes)")


if __name__ == "__main__":
    main()

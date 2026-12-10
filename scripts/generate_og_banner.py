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
PLAYER_PATH = Path(__file__).resolve().parent / "assets" / "player-cutout.png"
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
            r = int(7 + 16 * tx + 5 * ty)
            g = int(10 + 18 * tx + 6 * ty)
            b = int(24 + 36 * tx + 10 * ty)
            px[x, y] = (r, g, b, 255)

    # Broadcast studio radial glows: crimson behind crest + dramatic rim glow behind player on right
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-80, -100, 540, 500), fill=(203, 53, 36, 48))
    gd.ellipse((680, 40, 1240, 620), fill=(203, 53, 36, 62))
    gd.ellipse((780, -80, 1320, 460), fill=(39, 90, 200, 58))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=90))
    return Image.alpha_composite(bg, glow)


def _draw_pitch_wireframe(canvas: Image.Image) -> Image.Image:
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    line = (255, 255, 255, 20)
    accent = (255, 255, 255, 14)

    x0, y0, x1, y1 = 760, 48, 1156, 550
    d.rectangle((x0, y0, x1, y1), outline=line, width=2)
    mid_y = (y0 + y1) // 2
    d.line((x0, mid_y, x1, mid_y), fill=accent, width=2)
    d.ellipse((x0 + 115, mid_y - 72, x1 - 115, mid_y + 72), outline=line, width=2)
    d.ellipse((x0 + 194, mid_y - 4, x0 + 202, mid_y + 4), fill=line)
    d.rectangle((x0 + 78, y0, x1 - 78, y0 + 96), outline=accent, width=2)
    d.rectangle((x0 + 132, y0, x1 - 132, y0 + 38), outline=accent, width=2)
    d.rectangle((x0 + 78, y1 - 96, x1 - 78, y1), outline=accent, width=2)
    d.rectangle((x0 + 132, y1 - 38, x1 - 132, y1), outline=accent, width=2)

    return Image.alpha_composite(canvas, overlay)


def _composite_player(canvas: Image.Image) -> Image.Image:
    if not PLAYER_PATH.exists():
        return canvas
    from PIL import ImageEnhance

    player = Image.open(PLAYER_PATH).convert("RGBA")
    # Subtle broadcast polish: slight contrast & saturation boost
    rgb = player.convert("RGB")
    rgb = ImageEnhance.Contrast(rgb).enhance(1.08)
    rgb = ImageEnhance.Color(rgb).enhance(1.06)
    rgb = ImageEnhance.Sharpness(rgb).enhance(1.15)
    alpha = player.getchannel("A")
    player = Image.merge("RGBA", (*rgb.split(), alpha))

    # Scale player upper body to ~572px tall so he commands the right side cleanly
    target_h = 572
    scale = target_h / player.height
    pw, ph = round(player.width * scale), target_h
    player = player.resize((pw, ph), Image.Resampling.LANCZOS)

    # Gentle 1px edge defringe to remove bright stadium-banner halo on dark navy bg
    p_alpha = player.getchannel("A")
    p_alpha = p_alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(radius=0.8))

    # Smooth fade on the very bottom 105px so waist blends seamlessly into dark navy background
    a_px = p_alpha.load()
    fade_h = 105
    for y in range(ph - fade_h, ph):
        factor = max(0.0, (ph - y) / fade_h) ** 1.45
        for x in range(pw):
            a_px[x, y] = int(a_px[x, y] * factor)
    player.putalpha(p_alpha)

    # Position on the right side (centered around x=950, anchored cleanly above bottom bar)
    px0 = min(W - pw + 24, max(675, 955 - pw // 2))
    py0 = H - ph - 6

    # Soft silhouette drop shadow behind player for broadcast depth
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh_alpha = p_alpha.point(lambda v: int(v * 0.55))
    sh_solid = Image.new("RGBA", (pw, ph), (5, 7, 16, 255))
    sh_solid.putalpha(sh_alpha)
    shadow.alpha_composite(sh_solid, (px0 - 10, py0 + 8))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=18))
    canvas = Image.alpha_composite(canvas, shadow)

    # Composite player
    canvas.alpha_composite(player, (px0, py0))

    # Seamless full-width bottom dark vignette tying player waist into the tri-color bar
    vig = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    for y in range(H - 120, H):
        t = (y - (H - 120)) / 120.0
        vd.line((0, y, W, y), fill=(7, 9, 20, int(175 * (t ** 1.7))))
    return Image.alpha_composite(canvas, vig)


def main() -> None:
    if not MASTER_PATH.exists():
        raise FileNotFoundError(f"Master crest not found: {MASTER_PATH}")

    canvas = _gradient_bg()
    canvas = _draw_pitch_wireframe(canvas)
    canvas = _composite_player(canvas)

    # Paste crisp official crest on top-left
    master = Image.open(MASTER_PATH).convert("RGBA")
    bbox = master.getbbox()
    crest = master.crop(bbox) if bbox else master
    target_h = 186
    scale = target_h / crest.height
    crest = crest.resize((round(crest.width * scale), target_h), Image.Resampling.LANCZOS)
    canvas.alpha_composite(crest, (70, 84))

    draw = ImageDraw.Draw(canvas)

    f_title = ImageFont.truetype(FONT_BOLD, 74, index=KR_INDEX)
    f_sub = ImageFont.truetype(FONT_BOLD, 33, index=KR_INDEX)
    f_meta = ImageFont.truetype(FONT_REG, 23, index=KR_INDEX)
    f_pill = ImageFont.truetype(FONT_BOLD, 24, index=KR_INDEX)

    # Brand Headline next to crest
    tx = 70 + crest.width + 30
    draw.text((tx, 86), "ATLETI", font=f_title, fill=(255, 255, 255, 255))
    draw.text((tx, 168), "HIGHLIGHTS", font=f_title, fill=(239, 77, 60, 255))

    # Subtitle & sources
    draw.text((74, 332), "아틀레티코 마드리드 경기 하이라이트 모음", font=f_sub, fill=(242, 245, 252, 255))
    draw.text((74, 392), "공식 채널 · 쿠팡플레이 스포츠 · SPOTV · LaLiga · UCL", font=f_meta, fill=(162, 174, 206, 255))

    # Pill badge at bottom-left
    pill_text = "경기종료 직후 가장 빠른 업데이트"
    pb = draw.textbbox((0, 0), pill_text, font=f_pill)
    pw, ph = pb[2] - pb[0], pb[3] - pb[1]
    px0, py0 = 74, 470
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

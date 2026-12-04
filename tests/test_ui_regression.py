"""UI regression guards so visual/theme edits never roll back confirmed features."""
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"


def _read(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


def test_no_embedded_players():
    html = _read("index.html").lower()
    js = _read("app.js").lower()
    for tag in ("<iframe", "<video", "<embed"):
        assert tag not in html
        assert tag not in js


def test_removed_elements_stay_removed():
    html = _read("index.html")
    js = _read("app.js")
    assert "다음 예정 체크" not in html
    assert "next-check" not in html
    assert "nextEightKst" not in js
    assert "<footer" not in html
    assert "영상은 재생되지 않으며" not in html


def test_no_visible_youtube_cta_text_on_cards():
    js = _read("app.js")
    css = _read("styles.css")
    assert "card__cta" not in js
    assert "card__cta" not in css
    # Only aria-label may mention YouTube에서 보기; never visible textContent/el(..., 'YouTube에서 보기 ↗')
    assert "YouTube에서 보기 ↗" not in js


def test_duration_and_official_competition_badges_present():
    js = _read("app.js").upper()
    css = _read("styles.css")
    assert "BADGE-DURATION" in js and ".badge-duration" in css
    for comp in ("LALIGA", "UCL", "COPA", "EUROPA"):
        assert comp in js


def test_cache_versions_match_between_html_and_sw():
    html = _read("index.html")
    sw = _read("sw.js")
    css_v = re.search(r"styles\.css\?v=(\d+)", html)
    js_v = re.search(r"app\.js\?v=(\d+)", html)
    assert css_v and js_v
    assert f"styles.css?v={css_v.group(1)}" in sw
    assert f"app.js?v={js_v.group(1)}" in sw

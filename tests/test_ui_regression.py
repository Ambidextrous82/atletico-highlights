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


def test_sw_bypasses_api_and_admin_routes():
    sw = _read("sw.js")
    assert '"/api/"' in sw
    assert '"/admin"' in sw


def test_manifest_separates_any_and_maskable_icons():
    import json

    manifest = json.loads(_read("manifest.webmanifest"))
    purposes = {icon.get("purpose") for icon in manifest.get("icons", [])}
    assert "any" in purposes
    assert "maskable" in purposes
    assert "any maskable" not in purposes


def test_admin_page_present_and_safe():
    admin_html = _read("admin/index.html")
    admin_js = _read("admin/admin.js")
    assert 'content="noindex, nofollow"' in admin_html
    assert "innerHTML" not in admin_js
    for tag in ("<iframe", "<video", "<embed"):
        assert tag not in admin_html.lower()
        assert tag not in admin_js.lower()


def test_og_and_kakao_share_present():
    html = _read("index.html")
    js = _read("app.js")
    assert 'property="og:image"' in html
    assert "og-banner.png" in html
    assert 'id="share-toggle"' in html
    assert 'id="share-link"' in html
    assert 'id="share-kakao"' in html
    assert 'id="more-toggle"' in html
    assert html.index('id="share-link"') < html.index('id="share-kakao"')
    assert "Kakao.Share.sendDefault" in js
    assert "하이라이트 보기" in js
    assert (DOCS / "icons" / "og-banner.png").exists()


def test_install_banner_no_confusing_three_dots():
    html = _read("index.html")
    js = _read("app.js")
    assert "브라우저 메뉴 ⋮" not in js
    assert 'id="install-modal"' in html
    assert 'id="install-action"' in html
    assert 'id="menu-install"' not in html
    assert "__deferredInstallPrompt" in html and "__deferredInstallPrompt" in js


def test_web_push_menu_toggle_without_banner_and_sw_handlers():
    html = _read("index.html")
    js = _read("app.js")
    sw = _read("sw.js")
    assert 'id="push-toggle"' in html
    assert 'id="push-banner"' not in html
    assert "./api/push/subscribe" in js
    assert "./api/push/unsubscribe" in js
    assert 'addEventListener("push"' in sw
    assert 'addEventListener("notificationclick"' in sw


def test_brand_logo_and_title_reload_page():
    html = _read("index.html")
    js = _read("app.js")
    assert 'id="brand-reload"' in html
    assert "brand-reload" in js and "location.reload" in js


def test_match_grouping_carousel_present():
    js = _read("app.js")
    css = _read("styles.css")
    assert "groupHighlightsByMatch" in js
    assert "match-section" in js and ".match-section" in css
    assert "match-section__top" in js and ".match-section__top" in css
    assert "match-track" in js and ".match-track" in css
    assert "match-dots" in js and ".match-dots" in css
    assert "badge-channel" in js and ".badge-channel" in css
    assert "쿠팡플레이" in js


def test_pinch_zoom_disabled_and_channel_priority():
    html = _read("index.html")
    css = _read("styles.css")
    js = _read("app.js")
    assert "user-scalable=no" in html
    assert "maximum-scale=1" in html
    assert "touch-action: pan-x pan-y" in css
    assert "gesturestart" in js
    assert "key: 'spotv', label: 'SPOTV', cls: 'badge-channel--spotv', priority: 1" in js
    assert "key: 'official', label: '공식', cls: 'badge-channel--official', priority: 4" in js


def test_hide_score_toggle_present():
    html = _read("index.html")
    css = _read("styles.css")
    js = _read("app.js")
    assert 'id="score-hide-toggle"' in html
    assert "스코어 숨기기" in html
    assert 'html[data-hide-score="true"] .badge-score' in css
    assert "maskTitleScore" in js
    assert "data-hide-score" in js
    assert "data-raw-title" in js
    assert "(?<!" not in js and "(?<=" not in js










import re
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from send_push import (  # noqa: E402
    build_spoiler_free_payload,
    deduplicate_highlights_by_match,
    extract_spoiler_free_matchup,
    match_dedup_key,
    send_web_push_batch,
)

SCORE_RE = re.compile(r"(?<!\d)\d{1,2}\s*[-:]\s*\d{1,2}(?!\d)")


def test_extract_spoiler_free_matchup_strips_scores_and_scorers():
    cases = [
        (
            "PSV 1-1 Atlético de Madrid | ⚽ Grimaldo | HIGHLIGHTS, 2026/27 UCL - MD6",
            "PSV vs Atlético de Madrid",
        ),
        (
            "Atlético de Madrid 5-6 Betis | ⚽ Pubill, Giuliano, Baena, J. David & Grimaldo | HIGHLIGHTS",
            "Atlético de Madrid vs Betis",
        ),
        (
            "[26/27 UCL] PSV vs AT 마드리드 하이라이트｜SPOTV FOOTBALL",
            "PSV vs AT 마드리드",
        ),
        (
            "[라리가] 15R AT. 마드리드 vs 레알 베티스 2분 하이라이트",
            "AT. 마드리드 vs 레알 베티스",
        ),
        (
            "[라리가] 15R AT. 마드리드 vs 레알 베티스 이강인 주요장면",
            "AT. 마드리드 vs 레알 베티스",
        ),
        (
            "[La Liga] Round 14 Elche vs AT. Madrid 2-Minute Highlights",
            "Elche vs AT. Madrid",
        ),
    ]
    for raw_title, expected in cases:
        got = extract_spoiler_free_matchup(raw_title)
        assert got == expected, f"{raw_title!r} -> {got!r}"
        assert not SCORE_RE.search(got)
        assert "⚽" not in got


def test_build_spoiler_free_payload_never_leaks_score_or_scorers():
    h = {
        "video_id": "ytgVIVLoN9c",
        "title": "Atlético de Madrid 5-6 Betis | ⚽ Pubill, Giuliano | HIGHLIGHTS",
        "competition": "LaLiga",
        "score_badge": "5-6",
        "match_id": "espn:401882784",
        "published_at": "2026-12-06T22:23:56Z",
    }
    payload = build_spoiler_free_payload(h, env_name="prod")
    assert payload["title"] == "새 경기 하이라이트 등록 (LaLiga)"
    assert "Atlético de Madrid vs Betis" in payload["body"]
    assert "5-6" not in payload["title"] and "5-6" not in payload["body"]
    assert "Pubill" not in payload["body"] and "⚽" not in payload["body"]
    assert payload["url"] == "https://atletico-highlights.pages.dev/"
    assert payload["matchKey"] == "espn:401882784"
    dev_payload = build_spoiler_free_payload(
        h, env_name="dev", base_url="https://atletico-highlights.pages.dev/dev"
    )
    assert dev_payload["url"] == "https://atletico-highlights.pages.dev/dev/"


def test_deduplicate_highlights_by_match_keeps_one_per_match():
    batch = [
        {
            "video_id": "K-Gt_HGZ03M",
            "title": "[라리가] 15R AT. 마드리드 vs 레알 베티스 2분 하이라이트",
            "competition": "LaLiga",
            "match_id": "espn:401882784",
            "published_at": "2026-12-06T23:51:49Z",
        },
        {
            "video_id": "QIRDlLIaL4s",
            "title": "[라리가] 15R AT. 마드리드 vs 레알 베티스 이강인 주요장면",
            "competition": "LaLiga",
            "match_id": "espn:401882784",
            "published_at": "2026-12-06T23:51:46Z",
        },
        {
            "video_id": "pyZUnqImZQ8",
            "title": "[26/27 UCL] PSV vs AT 마드리드 하이라이트｜SPOTV FOOTBALL",
            "competition": "UCL",
            "match_id": "espn:401915366",
            "published_at": "2026-12-09T22:37:07Z",
        },
    ]
    unique = deduplicate_highlights_by_match(batch)
    assert [u["video_id"] for u in unique] == ["K-Gt_HGZ03M", "pyZUnqImZQ8"]
    # Fallback dedup key when match_id is absent uses date + competition
    assert match_dedup_key({"competition": "UCL", "published_at": "2026-12-09T22:37:07Z"}) == "date:2026-12-09:ucl"


def test_send_web_push_batch_collects_410_dead_endpoints():
    subs = [
        {"id": "1", "endpoint": "https://fcm.example/ok", "keys": {"p256dh": "k1", "auth": "a1"}},
        {"id": "2", "endpoint": "https://fcm.example/gone", "keys": {"p256dh": "k2", "auth": "a2"}},
    ]

    class FakeGone(Exception):
        def __init__(self):
            self.response = SimpleNamespace(status_code=410)

    called = []

    def fake_webpush(subscription_info, data, **kwargs):
        called.append(subscription_info["endpoint"])
        if subscription_info["endpoint"].endswith("/gone"):
            raise FakeGone()

    sent, dead = send_web_push_batch(
        subs,
        {"title": "t", "body": "b"},
        vapid_private_key="dummy",
        webpush_fn=fake_webpush,
    )
    assert sent == 1
    assert dead == ["https://fcm.example/gone"]
    assert len(called) == 2

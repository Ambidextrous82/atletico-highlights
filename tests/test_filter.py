import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from filter import classify, extract_competition, extract_score, is_highlight  # noqa: E402


@pytest.mark.parametrize(
    "title",
    [
        "Atlético de Madrid vs Real Madrid | LaLiga",
        "Atlético de Madrid vs. Real Madrid",
        "ATLETICO VS BARCELONA",
        "Elche 2-3 Atlético de Madrid | HIGHLIGHTS",
        "Atlético de Madrid 1 - 0 Sevilla",
        "Resumen del partido: Atlético de Madrid - Getafe",
        "Atlético de Madrid HIGHLIGHTS | Copa del Rey",
        "Atlético de Madrid vs Inter | UEFA Champions League",
    ],
)
def test_highlights_pass(title):
    assert is_highlight(title, "https://www.youtube.com/watch?v=abc")


@pytest.mark.parametrize(
    "title",
    [
        "Atlético de Madrid vs Real Madrid | PREVIEW",
        "Previa: Atlético de Madrid vs Girona",
        "Atlético de Madrid vs Girona - Rueda de prensa de Simeone",
        "Press conference | Atlético de Madrid vs Girona",
        "Simeone interview before Atlético vs Girona",
        "Entrevista a Griezmann tras el 3-1",
        "Entrenamiento previo al Atlético vs Sevilla",
        "Training session ahead of Atlético vs Sevilla",
        "LIVE: Atlético de Madrid vs Sevilla",
        "DIRECTO | Atlético de Madrid vs Sevilla",
        "Goal of the day #shorts HIGHLIGHTS",
        "VLOG | Atlético de Madrid 2-0 Viking | Beat the Viking!",
        "Eibar 1-3 Atlético de Madrid Femenino | HIGHLIGHTS - Liga F, MD12",
        "Ibiza 3-0 Atlético Madrileño | HIGHLIGHTS, 26/27 1ªRFEF - MD14",
        "Club América 1-3 Atlético de Madrid Legends | HIGHLIGHTS",
        "[26/27 UEFA 유스리그] PSV vs AT 마드리드 하이라이트｜SPOTV FOOTBALL",
        "Atlético de Madrid 2026 Christmas Ad | 'Desmond 5-0' ❤️🤍",
        "Anuncio de Navidad 2026 | Atlético de Madrid 2-0",
        "Atlético de Madrid Official Promo 2026 | 3-1",
        "New Kit Commercial: Atlético de Madrid vs 2026",
        "Spot TV Atlético de Madrid | 1-0",
        "Season Campaign Trailer | Atlético de Madrid 4-0",
        "Matchday Teaser | Atlético de Madrid 2-1",
    ],
)
def test_non_highlights_blocked(title):
    assert not is_highlight(title, "https://www.youtube.com/watch?v=abc")


def test_shorts_url_blocked():
    assert not is_highlight("Atlético vs Sevilla 2-1 HIGHLIGHTS", "https://www.youtube.com/shorts/abc")


@pytest.mark.parametrize(
    "title",
    [
        "Welcome to the new season 2025-26",
        "Behind the scenes at the Metropolitano",
        "Player of the month",
        "ALIVE and well: express yourself",  # LIVE/PRESS must not match inside words (and no include hit)
        "vsomething else",
    ],
)
def test_irrelevant_titles_not_highlights(title):
    assert not is_highlight(title)


def test_word_boundary_does_not_exclude():
    # EXPRESS contains PRESS, ALIVE contains LIVE: must not be excluded
    assert is_highlight("Express recap: Atlético 2-0 Alavés HIGHLIGHTS")
    assert is_highlight("Alive in Europe: Atlético vs Leverkusen")


def test_extraction():
    assert extract_score("Elche 2 - 3 Atlético de Madrid | HIGHLIGHTS") == "2-3"
    assert extract_score("LaLiga 2025-26 preview") is None
    assert extract_score("26-27 LaLiga | Atlético de Madrid vs Real Madrid") is None
    assert extract_score("2026-27 SeasonMD14") is None
    assert extract_competition("Atlético vs Inter | UCL") == "UCL"
    assert extract_competition("Atlético vs Inter | UEFA Champions League") == "UCL"
    assert extract_competition("Atlético vs Girona | LALIGA EA SPORTS") == "LaLiga"
    assert extract_competition("Atlético vs Girona | Copa del Rey") == "Copa del Rey"
    assert extract_competition("Atlético vs Girona") is None


def test_classify_result():
    c = classify("Elche 2-3 Atlético de Madrid | LaLiga HIGHLIGHTS", "https://www.youtube.com/watch?v=x")
    assert c.is_highlight and c.competition == "LaLiga" and c.score_badge == "2-3"
    assert not classify("Training", "").is_highlight


@pytest.mark.parametrize(
    "title",
    [
        "[라리가] 23R 바르셀로나 vs AT. 마드리드 2분 하이라이트",
        "[La Liga] Round 14 Elche vs. AT. Madrid Lee Kang-in Highlights",
        "[La Liga] Round 14 Elche vs. AT. Madrid Julián Álvarez Highlights",
        "[라리가] 14R 엘체 vs AT. 마드리드 이강인 주요장면",
    ],
)
def test_coupang_highlights_pass(title):
    c = classify(title, "https://www.youtube.com/watch?v=x", source="coupang")
    assert c.is_highlight and c.competition == "LaLiga"


@pytest.mark.parametrize(
    "title",
    [
        "리그 4호골 노리는 이강인 l AT. 마드리드 vs 레알 베티스 l 쿠팡플레이",
        "지난 주말에 있었던 명경기를 다시 보시죠!  l 쿠팡플레이 l AT. 마드리드 vs 레알 베티스 하이라이트",
        "AT. 마드리드 vs 레알 베티스 하이라이트 | 쿠팡플레이",
        "[라리가] 15R AT. 마드리드 vs 레알 베티스 하이라이트 쇼츠",
        "[라리가] 15R AT. 마드리드 vs 레알 베티스 숏폼 하이라이트",
        "[라리가] 23R 바르셀로나 vs AT. 마드리드 라민 야말 주요장면",
        "[La Liga] 23R Barcelona vs. AT. Madrid Lamine Yamal Highlights",
        "[A매치] 대한민국 vs 요르단 이강인 주요장면",
        "Barcelona vs. AT. Madrid Preview | Coupang Play",
        "[NBA] 유타 vs 포틀랜드 스쿳 핸더슨 주요장면",
        "[라리가] 14R 레알 마드리드 vs 세비야 2분 하이라이트",
    ],
)
def test_coupang_non_highlights_blocked(title):
    assert not is_highlight(title, "https://www.youtube.com/watch?v=x", source="coupang")


def test_shorts_title_keywords_blocked_all_sources():
    assert not is_highlight("Atlético vs Betis HIGHLIGHTS Shorts", "https://www.youtube.com/watch?v=x")
    assert not is_highlight("[26/27 UCL] PSV vs AT 마드리드 쇼츠 하이라이트", "https://www.youtube.com/watch?v=x", source="spotv")
    assert not is_highlight("[26/27 UCL] PSV vs AT 마드리드 숏폼 하이라이트", "https://www.youtube.com/watch?v=x", source="spotv")


def test_sync_drops_detected_youtube_shorts(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    import fetcher
    import sync

    class FakeFetcher(fetcher.VideoFetcher):
        def fetch(self):
            return [
                fetcher.Video(
                    "SHORT01",
                    "[라리가] 16R 발렌시아 vs AT. 마드리드 2분 하이라이트",
                    "https://www.youtube.com/watch?v=SHORT01",
                    datetime(2026, 12, 13, 15, 0, tzinfo=timezone.utc),
                    source="coupang",
                ),
                fetcher.Video(
                    "REAL001",
                    "[라리가] 16R 발렌시아 vs AT. 마드리드 2분 하이라이트",
                    "https://www.youtube.com/watch?v=REAL001",
                    datetime(2026, 12, 13, 15, 1, tzinfo=timezone.utc),
                    source="coupang",
                ),
            ]

    monkeypatch.setattr(sync, "detect_youtube_shorts", lambda ids: {"SHORT01"} & set(ids))
    monkeypatch.setattr(sync, "resolve_video_durations", lambda ids: {vid: "2:59" for vid in ids})
    monkeypatch.setattr(sync, "fetch_espn_matches", lambda: [])
    monkeypatch.setattr(sync, "fetch_espn_upcoming_kickoffs", lambda: [])

    data_path = tmp_path / "highlights.json"
    res = sync.run_sync(
        FakeFetcher(),
        path=data_path,
        now=datetime(2026, 12, 13, 15, 5, tzinfo=timezone.utc),
        resolve_duration=True,
    )
    # First run initializes initialized_at=now so let's seed an earlier initialized_at
    data_path.write_text(
        '{"meta":{"initialized_at":"2026-11-03T00:00:00Z"},"highlights":[]}\n',
        encoding="utf-8",
    )
    res = sync.run_sync(
        FakeFetcher(),
        path=data_path,
        now=datetime(2026, 12, 13, 15, 5, tzinfo=timezone.utc),
        resolve_duration=True,
    )
    added_ids = [h["video_id"] for h in res["added"]]
    assert added_ids == ["REAL001"]


def test_detect_youtube_shorts_reuses_single_client(monkeypatch):
    import httpx
    import fetcher

    created = []
    seen_urls = []

    class FakeResp:
        def __init__(self, status_code):
            self.status_code = status_code

    class FakeClient:
        def __init__(self, **kwargs):
            created.append(kwargs)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def head(self, url):
            seen_urls.append(url)
            return FakeResp(200 if url.endswith("/SHORT99") else 303)

    monkeypatch.setattr(httpx, "Client", FakeClient)
    result = fetcher.detect_youtube_shorts(["SHORT99", "NORM001", "SHORT99"])
    assert result == {"SHORT99"}
    assert len(created) == 1
    assert len(seen_urls) == 2



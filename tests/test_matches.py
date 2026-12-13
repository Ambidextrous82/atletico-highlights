import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from fetcher import Video, VideoFetcher  # noqa: E402
from matches import (  # noqa: E402
    MatchRecord,
    enrich_from_official_matches,
    map_espn_competition,
    match_highlight_to_official,
    parse_espn_schedule,
)
from sync import run_sync  # noqa: E402


class _FakeFetcher(VideoFetcher):
    def __init__(self, videos):
        self.videos = videos

    def fetch(self):
        return list(self.videos)


def _espn_event(
    event_id: str,
    date_iso: str,
    slug: str,
    league_name: str,
    home_name: str,
    home_score: str,
    away_name: str,
    away_score: str,
    *,
    completed: bool = True,
    home_shootout=None,
    away_shootout=None,
):
    return {
        "id": event_id,
        "date": date_iso,
        "league": {"slug": slug, "name": league_name},
        "competitions": [
            {
                "id": event_id,
                "status": {"type": {"completed": completed, "name": "STATUS_FULL_TIME" if completed else "STATUS_IN_PROGRESS"}},
                "competitors": [
                    {
                        "homeAway": "home",
                        "team": {"displayName": home_name, "shortDisplayName": home_name, "abbreviation": home_name[:3].upper()},
                        "score": {"displayValue": home_score},
                        "shootoutScore": home_shootout,
                    },
                    {
                        "homeAway": "away",
                        "team": {"displayName": away_name, "shortDisplayName": away_name, "abbreviation": away_name[:3].upper()},
                        "score": {"displayValue": away_score},
                        "shootoutScore": away_shootout,
                    },
                ],
            }
        ],
    }


def test_parse_espn_schedule_ignores_incomplete_and_shootout_scores():
    payload = {
        "events": [
            _espn_event(
                "401915366",
                "2026-12-09T20:00Z",
                "uefa.champions",
                "UEFA Champions League",
                "PSV Eindhoven",
                "1",
                "Atlético Madrid",
                "1",
                completed=True,
                home_shootout=4,
                away_shootout=5,
            ),
            _espn_event(
                "401999999",
                "2026-12-12T20:00Z",
                "esp.1",
                "Spanish LALIGA",
                "Atlético Madrid",
                "2",
                "Sevilla",
                "0",
                completed=False,
            ),
        ]
    }
    records = parse_espn_schedule(payload)
    assert len(records) == 1
    rec = records[0]
    assert rec.match_id == "espn:401915366"
    assert rec.competition == "UCL"
    # Penalty shootout scores must NOT be included
    assert rec.score_badge == "1-1"
    assert "(" not in rec.score_badge


def test_map_espn_competition_labels():
    assert map_espn_competition("esp.1", "Spanish LALIGA") == "LaLiga"
    assert map_espn_competition("uefa.champions", "UEFA Champions League") == "UCL"
    assert map_espn_competition("uefa.europa", "UEFA Europa League") == "Europa League"
    assert map_espn_competition("esp.copa_del_rey", "Spanish Copa del Rey") == "Copa del Rey"
    assert map_espn_competition("esp.super_cup", "Spanish Supercopa") == "Supercopa"


def test_enrich_from_official_matches_corrects_stale_spotv_score_and_missing_comp():
    matches = [
        MatchRecord(
            match_id="espn:401915366",
            kickoff_at=datetime(2026, 12, 9, 20, 0, tzinfo=timezone.utc),
            competition="UCL",
            home_team="PSV Eindhoven",
            away_team="Atlético Madrid",
            home_short="PSV",
            away_short="Atlético",
            home_abbr="PSV",
            away_abbr="ATM",
            score_badge="1-1",
        ),
        MatchRecord(
            match_id="espn:401900001",
            kickoff_at=datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc),
            competition="LaLiga",
            home_team="Atlético Madrid",
            away_team="Real Betis",
            home_short="Atlético",
            away_short="Real Betis",
            home_abbr="ATM",
            away_abbr="BET",
            score_badge="5-6",
        ),
    ]
    highlights = [
        {
            "video_id": "pyZUnqImZQ8",
            "title": "[26/27 UCL] PSV vs AT 마드리드 하이라이트｜SPOTV FOOTBALL",
            "competition": "UCL",
            "score_badge": "1-0",  # Stale wrong score from legacy scraper
            "published_at": "2026-12-09T22:37:07Z",
        },
        {
            "video_id": "ytgVIVLoN9c",
            "title": "Atlético de Madrid 5-6 Betis | ⚽ Pubill | HIGHLIGHTS",
            "competition": None,  # Missing competition in YouTube title
            "score_badge": "5-6",
            "published_at": "2026-12-06T22:23:56Z",
        },
    ]

    changed = enrich_from_official_matches(highlights, matches)
    assert changed is True
    assert highlights[0]["score_badge"] == "1-1"
    assert highlights[0]["score_source"] == "espn"
    assert highlights[0]["match_id"] == "espn:401915366"
    assert highlights[0]["match_label"] == "PSV 에인트호번 vs 아틀레티코 마드리드"
    assert highlights[1]["competition"] == "LaLiga"
    assert highlights[1]["score_badge"] == "5-6"
    assert highlights[1]["score_source"] == "espn"
    assert highlights[1]["match_label"] == "아틀레티코 마드리드 vs 레알 베티스"

    # Second pass is idempotent (no unnecessary file writes)
    assert enrich_from_official_matches(highlights, matches) is False


def test_match_disambiguates_two_matches_within_72h():
    sun_laliga = MatchRecord(
        match_id="espn:1",
        kickoff_at=datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc),
        competition="LaLiga",
        home_team="Atlético Madrid",
        away_team="Real Betis",
        home_short="Atlético",
        away_short="Real Betis",
        home_abbr="ATM",
        away_abbr="BET",
        score_badge="5-6",
    )
    wed_ucl = MatchRecord(
        match_id="espn:2",
        kickoff_at=datetime(2026, 12, 9, 20, 0, tzinfo=timezone.utc),
        competition="UCL",
        home_team="PSV Eindhoven",
        away_team="Atlético Madrid",
        home_short="PSV",
        away_short="Atlético",
        home_abbr="PSV",
        away_abbr="ATM",
        score_badge="1-1",
    )
    # Uploaded 50h after Sun Betis & 2h after Wed PSV — Korean title mentions 베티스 (late upload)
    late_betis = {
        "title": "AT. 마드리드 vs 레알 베티스 비하인드 하이라이트",
        "published_at": "2026-12-09T22:00:00Z",
    }
    spotv_psv = {
        "title": "[26/27 UCL] PSV vs AT 마드리드 하이라이트｜SPOTV FOOTBALL",
        "published_at": "2026-12-09T22:37:07Z",
    }
    assert match_highlight_to_official(late_betis, [sun_laliga, wed_ucl]) == sun_laliga
    assert match_highlight_to_official(spotv_psv, [sun_laliga, wed_ucl]) == wed_ucl


def test_match_rejects_before_kickoff_and_beyond_72h():
    m = MatchRecord(
        match_id="espn:1",
        kickoff_at=datetime(2026, 12, 9, 20, 0, tzinfo=timezone.utc),
        competition="UCL",
        home_team="PSV Eindhoven",
        away_team="Atlético Madrid",
        home_short="PSV",
        away_short="Atlético",
        home_abbr="PSV",
        away_abbr="ATM",
        score_badge="1-1",
    )
    before = {"title": "PSV vs AT 마드리드 하이라이트", "published_at": "2026-12-09T19:00:00Z"}
    too_old = {"title": "PSV vs AT 마드리드 하이라이트", "published_at": "2026-12-16T00:00:00Z"}
    assert match_highlight_to_official(before, [m]) is None
    assert match_highlight_to_official(too_old, [m]) is None


def test_run_sync_enriches_spotv_immediately_from_official_matches(tmp_path):
    t0 = datetime(2026, 12, 9, 18, 0, tzinfo=timezone.utc)
    path = tmp_path / "h.json"
    run_sync(_FakeFetcher([]), path, now=t0, official_matches=[])

    spotv = Video(
        "pyZUnqImZQ8",
        "[26/27 UCL] PSV vs AT 마드리드 하이라이트｜SPOTV FOOTBALL",
        "https://www.youtube.com/watch?v=pyZUnqImZQ8",
        datetime(2026, 12, 9, 22, 37, tzinfo=timezone.utc),
        source="spotv",
    )
    espn_psv = MatchRecord(
        match_id="espn:401915366",
        kickoff_at=datetime(2026, 12, 9, 20, 0, tzinfo=timezone.utc),
        competition="UCL",
        home_team="PSV Eindhoven",
        away_team="Atlético Madrid",
        home_short="PSV",
        away_short="Atlético",
        home_abbr="PSV",
        away_abbr="ATM",
        score_badge="1-1",
    )
    res = run_sync(
        _FakeFetcher([spotv]),
        path,
        now=t0 + timedelta(hours=5),
        official_matches=[espn_psv],
    )
    item = res["data"]["highlights"][0]
    assert item["score_badge"] == "1-1"
    assert item["competition"] == "UCL"
    assert item["score_source"] == "espn"
    assert item["match_id"] == "espn:401915366"


def test_espn_team_id_disambiguates_other_atletico_clubs():
    from matches import ATLETI_ESPN_TEAM_ID, _is_atleti, _opponent_tokens

    ev = _espn_event(
        "401988888",
        "2026-08-05T19:00Z",
        "club.friendly",
        "Club Friendly",
        "Atlético Mineiro",
        "1",
        "Atlético Madrid",
        "2",
    )
    ev["competitions"][0]["competitors"][0]["team"]["id"] = "7632"
    ev["competitions"][0]["competitors"][1]["team"]["id"] = ATLETI_ESPN_TEAM_ID

    records = parse_espn_schedule({"events": [ev]})
    assert len(records) == 1
    rec = records[0]
    assert rec.home_team_id == "7632"
    assert rec.away_team_id == ATLETI_ESPN_TEAM_ID

    tokens = _opponent_tokens(rec)
    assert "mineiro" in tokens
    assert "madrid" not in tokens

    # Fallback without IDs must also reject other Atletico clubs
    assert _is_atleti("Atlético Mineiro") is False
    assert _is_atleti("Atlético Goianiense") is False
    assert _is_atleti("Atlético Madrid") is True
    assert _is_atleti("Atlético de Madrid") is True


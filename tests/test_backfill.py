import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from fetcher import Video, VideoFetcher, parse_feed  # noqa: E402
from sync import run_sync  # noqa: E402

T0 = datetime(2026, 12, 3, 13, 45, 0, tzinfo=timezone.utc)


class FakeFetcher(VideoFetcher):
    def __init__(self, videos):
        self.videos = videos

    def fetch(self):
        return list(self.videos)


def vid(i, title, dt):
    return Video(i, title, f"https://www.youtube.com/watch?v={i}", dt)


OLD = vid("old1", "Elche 2-3 Atlético de Madrid | HIGHLIGHTS", T0 - timedelta(days=3))
EQUAL = vid("eq1", "Atlético vs Girona | HIGHLIGHTS", T0)
NEW = vid("new1", "Atlético vs Sevilla | HIGHLIGHTS", T0 + timedelta(hours=5))
NEW_TRAIN = vid("new2", "Training before Atlético vs Sevilla", T0 + timedelta(hours=6))


def test_first_run_initializes_and_blocks_backfill(tmp_path):
    path = tmp_path / "data" / "highlights.json"
    res = run_sync(FakeFetcher([OLD, EQUAL]), path, now=T0)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["meta"]["initialized_at"] == "2026-12-03T13:45:00Z"
    assert data["highlights"] == []
    assert res["added"] == []


def test_only_new_highlights_added_no_duplicates(tmp_path):
    path = tmp_path / "highlights.json"
    run_sync(FakeFetcher([]), path, now=T0)
    fetcher = FakeFetcher([OLD, EQUAL, NEW, NEW_TRAIN])
    r1 = run_sync(fetcher, path, now=T0 + timedelta(hours=7))
    assert [h["video_id"] for h in r1["added"]] == ["new1"]
    r2 = run_sync(fetcher, path, now=T0 + timedelta(hours=7, minutes=30))
    assert r2["added"] == []
    data = json.loads(path.read_text(encoding="utf-8"))
    ids = [h["video_id"] for h in data["highlights"]]
    assert ids == ["new1"]
    item = data["highlights"][0]
    assert item["url"] == "https://www.youtube.com/watch?v=new1"
    assert item["thumbnail_url"] == "https://i.ytimg.com/vi/new1/maxresdefault.jpg"
    assert item["published_at"] == "2026-12-03T18:45:00Z"


def test_initialized_at_is_never_overwritten(tmp_path):
    path = tmp_path / "highlights.json"
    run_sync(FakeFetcher([]), path, now=T0)
    run_sync(FakeFetcher([NEW]), path, now=T0 + timedelta(days=2))
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["meta"]["initialized_at"] == "2026-12-03T13:45:00Z"


def test_newest_first_ordering(tmp_path):
    path = tmp_path / "highlights.json"
    run_sync(FakeFetcher([]), path, now=T0)
    a = vid("a", "A vs B HIGHLIGHTS", T0 + timedelta(hours=1))
    b = vid("b", "C vs D HIGHLIGHTS", T0 + timedelta(hours=3))
    run_sync(FakeFetcher([a]), path, now=T0 + timedelta(hours=2))
    run_sync(FakeFetcher([a, b]), path, now=T0 + timedelta(hours=4))
    data = json.loads(path.read_text(encoding="utf-8"))
    assert [h["video_id"] for h in data["highlights"]] == ["b", "a"]


def test_no_write_when_nothing_changed_within_heartbeat(tmp_path):
    path = tmp_path / "highlights.json"
    run_sync(FakeFetcher([]), path, now=T0)
    before = path.read_text(encoding="utf-8")
    res = run_sync(FakeFetcher([OLD]), path, now=T0 + timedelta(minutes=30))
    assert not res["written"]
    assert path.read_text(encoding="utf-8") == before
    res = run_sync(FakeFetcher([OLD]), path, now=T0 + timedelta(hours=7))
    assert res["written"]


ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns="http://www.w3.org/2005/Atom">
 <entry>
  <id>yt:video:AAA111</id><yt:videoId>AAA111</yt:videoId>
  <link rel="alternate" href="https://www.youtube.com/watch?v=AAA111"/>
  <title>Atlético de Madrid 2-0 Sevilla | HIGHLIGHTS</title>
  <published>2026-12-04T01:00:00+00:00</published>
 </entry>
 <entry>
  <yt:videoId>BBB222</yt:videoId>
  <link rel="alternate" href="https://www.youtube.com/shorts/BBB222"/>
  <title>Goal #shorts</title>
  <published>2026-12-04T02:00:00+09:00</published>
 </entry>
</feed>"""


def test_parse_feed():
    vids = parse_feed(ATOM)
    assert [v.video_id for v in vids] == ["AAA111", "BBB222"]
    assert vids[0].published_at == datetime(2026, 12, 4, 1, 0, tzinfo=timezone.utc)
    assert vids[1].published_at == datetime(2026, 12, 3, 17, 0, tzinfo=timezone.utc)
    assert "/shorts/" in vids[1].url


def test_enrich_missing_scores_from_official_match(tmp_path):
    path = tmp_path / "h.json"
    run_sync(FakeFetcher([]), path, now=T0)
    official = Video("off1", "FC Barcelona 2-1 Atlético de Madrid | HIGHLIGHTS, LaLiga-MD23", "u1", T0 + timedelta(hours=1), source="atletico")
    coupang = Video("cp1", "[라리가] 23R 바르셀로나 vs AT. 마드리드 2분 하이라이트", "u2", T0 + timedelta(hours=2), source="coupang")
    res = run_sync(FakeFetcher([official, coupang]), path, now=T0 + timedelta(hours=3))
    by_id = {h["video_id"]: h for h in res["data"]["highlights"]}
    assert by_id["cp1"]["score_badge"] == "2-1"


def test_enrich_missing_competition_from_matching_highlight(tmp_path):
    path = tmp_path / "h.json"
    run_sync(FakeFetcher([]), path, now=T0)
    official = Video(
        "off_betis",
        "Atlético de Madrid 5-6 Betis | ⚽ Pubill, Giuliano | HIGHLIGHTS",
        "u1",
        T0 + timedelta(hours=1),
        source="atletico",
    )
    coupang = Video(
        "cp_betis",
        "[라리가] 15R AT. 마드리드 vs 레알 베티스 2분 하이라이트",
        "u2",
        T0 + timedelta(hours=2, minutes=30),
        source="coupang",
    )
    unrelated_far = Video(
        "off_far",
        "Atlético de Madrid 1-0 Unknown | HIGHLIGHTS",
        "u3",
        T0 + timedelta(days=5),
        source="atletico",
    )
    res = run_sync(FakeFetcher([official, coupang, unrelated_far]), path, now=T0 + timedelta(days=6))
    by_id = {h["video_id"]: h for h in res["data"]["highlights"]}
    assert by_id["off_betis"]["competition"] == "LaLiga"
    assert by_id["cp_betis"]["score_badge"] == "5-6"
    assert by_id["off_far"]["competition"] is None


def test_parse_iso8601_duration():
    from fetcher import parse_iso8601_duration

    assert parse_iso8601_duration("PT2M1S") == "2:01"
    assert parse_iso8601_duration("PT11M57S") == "11:57"
    assert parse_iso8601_duration("PT3M") == "3:00"
    assert parse_iso8601_duration("PT1H2M5S") == "1:02:05"
    assert parse_iso8601_duration("PT45S") == "0:45"
    assert parse_iso8601_duration("INVALID") is None
    assert parse_iso8601_duration(None) is None


def test_enrich_missing_durations_backfills_null_entries():
    from sync import enrich_missing_durations

    highlights = [
        {"video_id": "ACuDIomeVXk", "duration": None},
        {"video_id": "pyZUnqImZQ8", "duration": ""},
        {"video_id": "already_ok", "duration": "2:58"},
    ]
    called_with = []

    def fake_resolver(vids):
        called_with.extend(vids)
        return {"ACuDIomeVXk": "2:01", "pyZUnqImZQ8": "11:57"}

    changed = enrich_missing_durations(highlights, duration_resolver=fake_resolver)
    assert changed is True
    assert called_with == ["ACuDIomeVXk", "pyZUnqImZQ8"]
    assert highlights[0]["duration"] == "2:01"
    assert highlights[1]["duration"] == "11:57"
    assert highlights[2]["duration"] == "2:58"
    assert enrich_missing_durations(highlights, duration_resolver=fake_resolver) is False



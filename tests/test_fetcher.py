"""Unit tests for YouTube Data API v3 playlistItems fetcher and RSS fallback."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fetcher  # noqa: E402


def test_uploads_playlist_id_converts_uc_to_uu():
    assert fetcher.uploads_playlist_id("UCnBht7BrOx-A328KFXgysqQ") == "UUnBht7BrOx-A328KFXgysqQ"
    assert fetcher.uploads_playlist_id("UCuzKFwdh7z2GHcIOX_tXgxA") == "UUuzKFwdh7z2GHcIOX_tXgxA"
    assert fetcher.uploads_playlist_id("PL12345") == "PL12345"


def test_parse_playlist_items_prefers_video_published_at_and_skips_private():
    payload = {
        "items": [
            {
                "snippet": {
                    "title": "[라리가] 16R AT. 마드리드 vs 발렌시아 2분 하이라이트",
                    "publishedAt": "2026-12-13T15:10:00Z",
                    "resourceId": {"videoId": "GBYbx7aoDhI"},
                },
                "contentDetails": {
                    "videoId": "GBYbx7aoDhI",
                    "videoPublishedAt": "2026-12-13T18:28:54Z",
                },
            },
            {
                "snippet": {
                    "title": "Private video",
                    "publishedAt": "2026-12-13T19:00:00Z",
                    "resourceId": {"videoId": "PRIV001"},
                },
                "contentDetails": {"videoId": "PRIV001"},
            },
        ]
    }
    videos = fetcher.parse_playlist_items(payload, source="coupang")
    assert len(videos) == 1
    assert videos[0].video_id == "GBYbx7aoDhI"
    assert videos[0].source == "coupang"
    assert videos[0].published_at == datetime(2026, 12, 13, 18, 28, 54, tzinfo=timezone.utc)


def test_api_with_rss_fallback_uses_api_first_and_falls_back_on_error(monkeypatch):
    api_vid = fetcher.Video(
        "API001",
        "API Highlight",
        "https://www.youtube.com/watch?v=API001",
        datetime(2026, 12, 13, 18, 30, tzinfo=timezone.utc),
        source="coupang",
    )
    rss_vid = fetcher.Video(
        "RSS001",
        "RSS Highlight",
        "https://www.youtube.com/watch?v=RSS001",
        datetime(2026, 12, 13, 18, 45, tzinfo=timezone.utc),
        source="coupang",
    )

    src = fetcher.ApiWithRssFallbackSource(
        channel_id="UCnBht7BrOx-A328KFXgysqQ",
        source="coupang",
        api_key="test-key",
    )
    monkeypatch.setattr(src.api_source, "fetch", lambda: [api_vid])
    monkeypatch.setattr(src.rss_source, "fetch", lambda: [rss_vid])
    assert src.fetch() == [api_vid]

    # When API raises (e.g., quota exceeded / transient 503), RSS fallback kicks in
    def boom():
        raise RuntimeError("quotaExceeded")

    monkeypatch.setattr(src.api_source, "fetch", boom)
    assert src.fetch() == [rss_vid]


def test_multi_rss_feed_source_shares_single_client(monkeypatch):
    import httpx

    created_clients = []
    seen_clients = set()

    class FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "items": [
                    {
                        "snippet": {
                            "title": "Test Highlight",
                            "publishedAt": "2026-12-13T18:00:00Z",
                            "resourceId": {"videoId": "VID01"},
                        },
                        "contentDetails": {
                            "videoId": "VID01",
                            "videoPublishedAt": "2026-12-13T18:00:00Z",
                        },
                    }
                ]
            }

    class FakeClient:
        def __init__(self, **kwargs):
            created_clients.append(self)

        def get(self, *args, **kwargs):
            seen_clients.add(id(self))
            return FakeResp()

        def close(self):
            return None

    monkeypatch.setattr(httpx, "Client", FakeClient)
    multi = fetcher.MultiRssFeedSource(
        channels=(("atletico", "UC1"), ("coupang", "UC2"), ("spotv", "UC3")),
        api_key="test-key",
    )
    videos = multi.fetch()
    assert len(videos) == 3
    assert len(created_clients) == 1
    assert len(seen_clients) == 1
    assert multi.sources[0].api_source._client is None


"""Video sources. ``VideoFetcher`` is the abstraction; ``RssFeedSource`` is the
key-less default (YouTube channel Atom feed). A ``YouTubeDataApiSource`` can
later implement the same interface using ``YOUTUBE_API_KEY``.
"""
from __future__ import annotations

import abc
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List

CHANNEL_ID = "UCuzKFwdh7z2GHcIOX_tXgxA"
COUPANG_CHANNEL_ID = "UCnBht7BrOx-A328KFXgysqQ"
SPOTV_CHANNEL_ID = "UCtm_QoN2SIxwCE-59shX7Qg"
FEED_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
DEFAULT_CHANNELS = (
    ("atletico", CHANNEL_ID),
    ("coupang", COUPANG_CHANNEL_ID),
    ("spotv", SPOTV_CHANNEL_ID),
)

_NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}


@dataclass(frozen=True)
class Video:
    video_id: str
    title: str
    url: str  # URL as given by the source (may contain /shorts/)
    published_at: datetime  # timezone-aware UTC
    source: str = "atletico"
    duration: str | None = None


def format_duration(seconds: int) -> str:
    if seconds <= 0:
        return ""
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_iso8601_duration(raw: str | None) -> str | None:
    """Parse YouTube ISO-8601 duration (e.g. 'PT2M1S', 'PT3M', 'PT1H2M5S') into '2:01'."""
    import re

    if not raw:
        return None
    m = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", str(raw).strip(), re.IGNORECASE)
    if not m:
        return None
    hours = int(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    secs = int(m.group(3) or 0)
    total = hours * 3600 + mins * 60 + secs
    return format_duration(total) or None


def fetch_video_durations_api(
    video_ids: List[str],
    api_key: str | None = None,
    timeout: float = 10.0,
) -> dict[str, str | None]:
    """Fetch official video durations in batches of 50 via YouTube Data API v3."""
    import os
    import httpx

    key = (api_key if api_key is not None else os.environ.get("YOUTUBE_API_KEY", "")).strip()
    unique_ids = [vid for vid in dict.fromkeys(video_ids) if vid]
    if not key or not unique_ids:
        return {}

    result: dict[str, str | None] = {}
    for start in range(0, len(unique_ids), 50):
        chunk = unique_ids[start : start + 50]
        try:
            resp = httpx.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={"part": "contentDetails", "id": ",".join(chunk), "key": key},
                timeout=timeout,
            )
            resp.raise_for_status()
            for item in resp.json().get("items") or []:
                vid = item.get("id")
                iso_dur = (item.get("contentDetails") or {}).get("duration")
                dur = parse_iso8601_duration(iso_dur)
                if vid and dur:
                    result[vid] = dur
        except Exception:
            continue
    return result


def fetch_video_duration(video_id: str, timeout: float = 8.0) -> str | None:
    """Fallback: fetch formatted duration (e.g. '2:15') from YouTube watch page metadata."""
    import re
    import httpx

    try:
        resp = httpx.get(
            f"https://www.youtube.com/watch?v={video_id}",
            headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en;q=0.9"},
            follow_redirects=True,
            timeout=timeout,
        )
        m = re.search(r'"lengthSeconds":"(\d+)"', resp.text)
        if m:
            return format_duration(int(m.group(1))) or None
    except Exception:
        return None
    return None


def resolve_video_durations(
    video_ids: List[str],
    api_key: str | None = None,
) -> dict[str, str | None]:
    """Resolve video durations using YouTube Data API v3 first, watch-page HTML as fallback."""
    unique_ids = [vid for vid in dict.fromkeys(video_ids) if vid]
    if not unique_ids:
        return {}

    resolved = fetch_video_durations_api(unique_ids, api_key=api_key)
    remaining = [vid for vid in unique_ids if not resolved.get(vid)]
    if remaining:
        with ThreadPoolExecutor(max_workers=min(10, len(remaining))) as executor:
            future_to_id = {executor.submit(fetch_video_duration, vid): vid for vid in remaining}
            for future in as_completed(future_to_id):
                vid = future_to_id[future]
                try:
                    dur = future.result()
                    if dur:
                        resolved[vid] = dur
                except Exception:
                    pass
    return resolved


def is_youtube_short(video_id: str, timeout: float = 5.0, client=None) -> bool:
    """Return True if YouTube serves `/shorts/<video_id>` with HTTP 200 (real Shorts).

    Regular horizontal videos return HTTP 303 redirecting to `/watch?v=<video_id>`.
    Errors fail open (False) so transient network issues never drop valid highlights.
    """
    import httpx

    if not video_id:
        return False
    url = f"https://www.youtube.com/shorts/{video_id}"
    try:
        if client is not None:
            resp = client.head(url)
        else:
            resp = httpx.head(
                url,
                headers={"User-Agent": "Mozilla/5.0"},
                follow_redirects=False,
                timeout=timeout,
            )
        return resp.status_code == 200
    except Exception:
        return False


def detect_youtube_shorts(video_ids: List[str], timeout: float = 5.0) -> set[str]:
    """Check candidate video IDs in parallel using a shared HTTP connection pool."""
    import httpx

    unique_ids = [vid for vid in dict.fromkeys(video_ids) if vid]
    if not unique_ids:
        return set()
    shorts: set[str] = set()
    with httpx.Client(
        headers={"User-Agent": "Mozilla/5.0"},
        follow_redirects=False,
        timeout=timeout,
    ) as client:
        with ThreadPoolExecutor(max_workers=min(8, len(unique_ids))) as executor:
            future_to_id = {
                executor.submit(is_youtube_short, vid, timeout, client): vid
                for vid in unique_ids
            }
            for future in as_completed(future_to_id):
                vid = future_to_id[future]
                try:
                    if future.result():
                        shorts.add(vid)
                except Exception:
                    pass
    return shorts


class VideoFetcher(abc.ABC):
    @abc.abstractmethod
    def fetch(self) -> List[Video]:
        """Return the latest videos of the channel (any order)."""


def parse_published(value: str) -> datetime:
    dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_feed(xml_text: str, source: str = "atletico") -> List[Video]:
    root = ET.fromstring(xml_text)
    videos: List[Video] = []
    for entry in root.findall("a:entry", _NS):
        vid = entry.findtext("yt:videoId", default="", namespaces=_NS).strip()
        title = entry.findtext("a:title", default="", namespaces=_NS).strip()
        published = entry.findtext("a:published", default="", namespaces=_NS).strip()
        if not vid or not published:
            continue
        url = f"https://www.youtube.com/watch?v={vid}"
        for link in entry.findall("a:link", _NS):
            if link.get("rel", "alternate") == "alternate" and link.get("href"):
                url = link.get("href")
                break
        videos.append(Video(vid, title, url, parse_published(published), source=source))
    return videos


class RssFeedSource(VideoFetcher):
    def __init__(self, feed_url: str = FEED_URL, timeout: float = 15.0, client=None, source: str = "atletico"):
        self.feed_url = feed_url
        self.timeout = timeout
        self._client = client
        self.source = source

    def fetch(self) -> List[Video]:
        import httpx  # imported lazily so parsing/filtering work without it

        headers = {
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
            "User-Agent": "atletico-highlights/1.0 (+personal use)",
        }
        client = self._client or httpx.Client(timeout=self.timeout, follow_redirects=True)
        try:
            resp = client.get(self.feed_url, headers=headers)
            resp.raise_for_status()
            return parse_feed(resp.text, source=self.source)
        finally:
            if self._client is None:
                client.close()


class MultiRssFeedSource(VideoFetcher):
    def __init__(self, channels=DEFAULT_CHANNELS, timeout: float = 15.0):
        self.sources = [
            RssFeedSource(
                feed_url=f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}",
                timeout=timeout,
                source=name,
            )
            for name, cid in channels
        ]

    def fetch(self) -> List[Video]:
        videos: List[Video] = []
        with ThreadPoolExecutor(max_workers=max(1, len(self.sources))) as executor:
            future_to_src = {executor.submit(src.fetch): src for src in self.sources}
            for future in as_completed(future_to_src):
                try:
                    videos.extend(future.result())
                except Exception:
                    pass
        return videos

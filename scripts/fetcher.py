"""Video sources. ``VideoFetcher`` is the abstraction; ``RssFeedSource`` is the
key-less default (YouTube channel Atom feed). A ``YouTubeDataApiSource`` can
later implement the same interface using ``YOUTUBE_API_KEY``.
"""
from __future__ import annotations

import abc
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List

CHANNEL_ID = "UCuzKFwdh7z2GHcIOX_tXgxA"
FEED_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"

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


class VideoFetcher(abc.ABC):
    @abc.abstractmethod
    def fetch(self) -> List[Video]:
        """Return the latest videos of the channel (any order)."""


def parse_published(value: str) -> datetime:
    dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_feed(xml_text: str) -> List[Video]:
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
        videos.append(Video(vid, title, url, parse_published(published)))
    return videos


class RssFeedSource(VideoFetcher):
    def __init__(self, feed_url: str = FEED_URL, timeout: float = 15.0, client=None):
        self.feed_url = feed_url
        self.timeout = timeout
        self._client = client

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
            return parse_feed(resp.text)
        finally:
            if self._client is None:
                client.close()

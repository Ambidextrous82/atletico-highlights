import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from fetcher import Video, VideoFetcher  # noqa: E402
from sync import run_sync  # noqa: E402

T0 = datetime(2026, 12, 3, 13, 45, 0, tzinfo=timezone.utc)


class FakeFetcher(VideoFetcher):
    def __init__(self, videos):
        self.videos = videos

    def fetch(self):
        return self.videos


def test_pipeline_latency_under_100ms(tmp_path):
    path = tmp_path / "highlights.json"
    run_sync(FakeFetcher([]), path, now=T0)
    videos = []
    for i in range(15):  # a realistic RSS page
        title = f"Atlético vs Team{i} | HIGHLIGHTS" if i % 2 == 0 else f"Training day {i}"
        videos.append(Video(f"v{i:03d}", title, f"https://www.youtube.com/watch?v=v{i:03d}", T0 + timedelta(minutes=i + 1)))
    res = run_sync(FakeFetcher(videos), path, now=T0 + timedelta(hours=1))
    assert len(res["added"]) == 8
    meta = json.loads(path.read_text(encoding="utf-8"))["meta"]
    assert meta["elapsed_ms"] < 100

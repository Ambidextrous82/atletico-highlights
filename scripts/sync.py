"""Sync official Atletico de Madrid highlights into docs/data/highlights.json.

Usage:  python scripts/sync.py [--data PATH]

* First run creates the data file and records ``meta.initialized_at`` (UTC).
* Only videos with ``published_at > initialized_at`` are ever stored (no backfill).
* ``video_id`` is the unique key (no duplicates).
* The file is rewritten only when something was added or the heartbeat is due,
  so the 30-minute Actions cron does not create a commit every run.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fetcher import CHANNEL_ID, MultiRssFeedSource, VideoFetcher, parse_published  # noqa: E402
from filter import classify  # noqa: E402

DEFAULT_DATA = Path(__file__).resolve().parent.parent / "docs" / "data" / "highlights.json"
MAX_ITEMS = 300
HEARTBEAT = timedelta(hours=6)  # refresh last_checked_at at least this often


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_data(path: Path, now: datetime) -> dict:
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        data.setdefault("meta", {})
        data.setdefault("highlights", [])
        if not data["meta"].get("initialized_at"):
            data["meta"]["initialized_at"] = iso(now)
        data["meta"].setdefault("channel_id", CHANNEL_ID)
        return data
    return {
        "meta": {
            "channel_id": CHANNEL_ID,
            "initialized_at": iso(now),
            "last_checked_at": None,
            "elapsed_ms": 0,
        },
        "highlights": [],
    }


def write_data(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def run_sync(fetcher: VideoFetcher, path: Path = DEFAULT_DATA, now: Optional[datetime] = None) -> dict:
    """Run one sync pass. Returns ``{"added": [...], "written": bool, "data": dict}``."""
    started = time.perf_counter()
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    data = load_data(path, now)
    initialized_at = parse_published(data["meta"]["initialized_at"])
    known = {h["video_id"] for h in data["highlights"]}

    added = []
    for v in fetcher.fetch():
        if v.video_id in known or v.published_at <= initialized_at:
            continue
        c = classify(v.title, v.url, source=getattr(v, "source", "atletico"))
        if not c.is_highlight:
            continue
        known.add(v.video_id)
        added.append(
            {
                "video_id": v.video_id,
                "title": v.title,
                "url": f"https://www.youtube.com/watch?v={v.video_id}",
                "thumbnail_url": f"https://i.ytimg.com/vi/{v.video_id}/hqdefault.jpg",
                "competition": c.competition,
                "score_badge": c.score_badge,
                "published_at": iso(v.published_at),
            }
        )

    if added:
        data["highlights"] = sorted(
            added + data["highlights"], key=lambda h: h["published_at"], reverse=True
        )[:MAX_ITEMS]

    last = data["meta"].get("last_checked_at")
    heartbeat_due = not last or now - parse_published(last) >= HEARTBEAT
    written = bool(added) or heartbeat_due or not path.exists()
    if written:
        data["meta"]["last_checked_at"] = iso(now)
        data["meta"]["elapsed_ms"] = round((time.perf_counter() - started) * 1000)
        write_data(path, data)
    return {"added": added, "written": written, "data": data}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    args = ap.parse_args(argv)
    try:
        result = run_sync(MultiRssFeedSource(), args.data)
    except Exception as exc:  # network/parse failure: leave data untouched
        print(f"sync failed: {exc!r}", file=sys.stderr)
        return 1
    print(f"added={len(result['added'])} written={result['written']} total={len(result['data']['highlights'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

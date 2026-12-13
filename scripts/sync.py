"""Sync official Atletico de Madrid highlights into docs/data/highlights.json.

Usage:  python scripts/sync.py [--data PATH]

* First run creates the data file and records meta.initialized_at (UTC).
* Only videos with published_at > initialized_at are ever stored (no backfill).
* video_id is the unique key (no duplicates).
* The file is rewritten only when something was added or the heartbeat is due,
  so the 30-minute Actions cron does not create a commit every run.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fetcher import (  # noqa: E402
    CHANNEL_ID,
    MultiRssFeedSource,
    RssFeedSource,
    VideoFetcher,
    detect_youtube_shorts,
    parse_published,
    resolve_video_durations,
)
from filter import classify, extract_score  # noqa: E402
from matches import (  # noqa: E402
    MatchRecord,
    enrich_from_official_matches,
    fetch_espn_matches,
    fetch_espn_upcoming_kickoffs,
)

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
    temp_path = path.with_suffix(".tmp")
    temp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8")
    temp_path.replace(path)


_ROUND_RE = re.compile(r"(?:MD|Round\s*|J)(\d+)|(\d+)R", re.IGNORECASE)


def _round_num(title: str) -> Optional[str]:
    m = _ROUND_RE.search(title or "")
    return (m.group(1) or m.group(2)) if m else None


def enrich_missing_scores(highlights: list[dict]) -> bool:
    """Fill or correct missing/stale score_badge from authoritative same-match donors.

    Authoritative donors are highlights already verified by ESPN (``score_source == "espn"``)
    or highlights whose own YouTube title explicitly contains the match score.
    Highlights verified by ESPN are never downgraded here.
    """
    donors = [
        h
        for h in highlights
        if h.get("score_badge")
        and (h.get("score_source") == "espn" or extract_score(h.get("title", "")) is not None)
    ]
    changed = False
    for h in highlights:
        if h.get("score_source") == "espn":
            continue
        title_score = extract_score(h.get("title", ""))
        if title_score is not None:
            if h.get("score_badge") != title_score:
                h["score_badge"] = title_score
                changed = True
            continue
        pub_h = parse_published(h["published_at"])
        round_h = _round_num(h.get("title", ""))
        best = None
        best_diff = timedelta(hours=36)
        for d in donors:
            if d is h:
                continue
            if h.get("competition") and d.get("competition") and h["competition"] != d["competition"]:
                continue
            round_d = _round_num(d.get("title", ""))
            if round_h and round_d and round_h != round_d:
                continue
            diff = abs(pub_h - parse_published(d["published_at"]))
            if diff <= best_diff:
                best_diff = diff
                best = d
        if best and h.get("score_badge") != best["score_badge"]:
            h["score_badge"] = best["score_badge"]
            h["score_source"] = "donor"
            changed = True
    return changed


def enrich_missing_competitions(highlights: list[dict]) -> bool:
    """Fill missing competition from a matching-match highlight within 36 hours."""
    donors = [h for h in highlights if h.get("competition")]
    changed = False
    for h in highlights:
        if h.get("competition"):
            continue
        pub_h = parse_published(h["published_at"])
        round_h = _round_num(h.get("title", ""))
        score_h = h.get("score_badge")
        best = None
        best_diff = timedelta(hours=36)
        for d in donors:
            round_d = _round_num(d.get("title", ""))
            if round_h and round_d and round_h != round_d:
                continue
            score_d = d.get("score_badge")
            if score_h and score_d and score_h != score_d:
                continue
            diff = abs(pub_h - parse_published(d["published_at"]))
            if diff <= best_diff:
                best_diff = diff
                best = d
        if best:
            h["competition"] = best["competition"]
            changed = True
    return changed


def enrich_missing_durations(
    highlights: list[dict],
    *,
    duration_resolver=None,
) -> bool:
    """Backfill missing duration fields using YouTube Data API v3 (batch) + fallback."""
    missing_ids = [h["video_id"] for h in highlights if h.get("video_id") and not h.get("duration")]
    if not missing_ids:
        return False
    resolver = duration_resolver or resolve_video_durations
    resolved = resolver(missing_ids)
    changed = False
    for h in highlights:
        if h.get("duration"):
            continue
        dur = resolved.get(h.get("video_id"))
        if dur:
            h["duration"] = dur
            changed = True
    return changed


def run_sync(
    fetcher: VideoFetcher,
    path: Path = DEFAULT_DATA,
    now: Optional[datetime] = None,
    resolve_duration: Optional[bool] = None,
    official_matches: Optional[list[MatchRecord]] = None,
) -> dict:
    """Run one sync pass. Returns {"added": [...], "written": bool, "data": dict}."""
    started = time.perf_counter()
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    data = load_data(path, now)
    initialized_at = parse_published(data["meta"]["initialized_at"])
    known = {h["video_id"] for h in data["highlights"]}
    use_net = (
        isinstance(fetcher, (RssFeedSource, MultiRssFeedSource))
        if resolve_duration is None
        else resolve_duration
    )

    candidates = []
    for v in fetcher.fetch():
        if v.video_id in known or v.published_at <= initialized_at:
            continue
        c = classify(v.title, v.url, source=getattr(v, "source", "atletico"))
        if not c.is_highlight:
            continue
        known.add(v.video_id)
        candidates.append((v, c))

    if candidates and use_net:
        short_ids = detect_youtube_shorts([v.video_id for v, _ in candidates])
        if short_ids:
            candidates = [(v, c) for v, c in candidates if v.video_id not in short_ids]

    durations = {}
    if candidates and use_net:
        needs_dur = [v.video_id for v, c in candidates if not getattr(v, "duration", None)]
        if needs_dur:
            durations = resolve_video_durations(needs_dur)

    added = []
    for v, c in candidates:
        dur = getattr(v, "duration", None) or durations.get(v.video_id)
        added.append(
            {
                "video_id": v.video_id,
                "title": v.title,
                "url": f"https://www.youtube.com/watch?v={v.video_id}",
                "thumbnail_url": f"https://i.ytimg.com/vi/{v.video_id}/maxresdefault.jpg",
                "competition": c.competition,
                "score_badge": c.score_badge,
                "duration": dur,
                "published_at": iso(v.published_at),
            }
        )

    if added:
        data["highlights"] = sorted(
            added + data["highlights"], key=lambda h: h["published_at"], reverse=True
        )[:MAX_ITEMS]

    matches = official_matches if official_matches is not None else (fetch_espn_matches() if use_net else [])
    enriched_official = enrich_from_official_matches(data["highlights"], matches)
    enriched_scores = enrich_missing_scores(data["highlights"])
    enriched_comps = enrich_missing_competitions(data["highlights"])
    enriched_durs = enrich_missing_durations(data["highlights"]) if use_net else False
    upcoming_changed = False
    if use_net:
        upcoming = fetch_espn_upcoming_kickoffs()
        if upcoming and data["meta"].get("upcoming_kickoffs") != upcoming:
            data["meta"]["upcoming_kickoffs"] = upcoming
            upcoming_changed = True
    enriched = enriched_official or enriched_scores or enriched_comps or enriched_durs or upcoming_changed
    last = data["meta"].get("last_checked_at")
    heartbeat_due = not last or now - parse_published(last) >= HEARTBEAT
    written = bool(added) or enriched or heartbeat_due or not path.exists()
    if written:
        data["meta"]["last_checked_at"] = iso(now)
        data["meta"]["elapsed_ms"] = round((time.perf_counter() - started) * 1000)
        write_data(path, data)
    return {"added": added, "written": written, "data": data}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--added-out", type=Path, default=None)
    args = ap.parse_args(argv)
    try:
        result = run_sync(MultiRssFeedSource(), args.data)
    except Exception as exc:  # network/parse failure: leave data untouched
        print(f"sync failed: {exc!r}", file=sys.stderr)
        return 1
    if args.added_out is not None:
        added_ids = {h["video_id"] for h in result["added"]}
        enriched_added = [h for h in result["data"]["highlights"] if h["video_id"] in added_ids]
        args.added_out.parent.mkdir(parents=True, exist_ok=True)
        args.added_out.write_text(json.dumps(enriched_added, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"added={len(result['added'])} written={result['written']} total={len(result['data']['highlights'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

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
import urllib.parse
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
    fetch_video_duration,
    parse_published,
)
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
    temp_path = path.with_suffix(".tmp")
    temp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8")
    temp_path.replace(path)


_ROUND_RE = re.compile(r"(?:MD|Round\s*|J)(\d+)|(\d+)R", re.IGNORECASE)


def _round_num(title: str) -> Optional[str]:
    m = _ROUND_RE.search(title or "")
    return (m.group(1) or m.group(2)) if m else None


def fetch_score_from_web(title: str, competition: Optional[str] = None) -> Optional[str]:
    """Fetch match score via web search when title and donor videos have no score."""
    import httpx

    m = re.search(r'([A-Za-z가-힣0-9\.\s]+)\s+vs\.?\s+([A-Za-z가-힣0-9\.\s]+)', title, re.IGNORECASE)
    if not m:
        return None

    team1 = re.sub(r'\[.*?\]', '', m.group(1)).strip()
    team2 = re.sub(r'[\|｜].*', '', m.group(2)).replace('하이라이트', '').replace('SPOTV', '').strip()

    if not team1 or not team2:
        return None

    headers = {
        'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1',
        'Accept-Language': 'ko-KR,ko;q=0.9,en-US;q=0.8',
    }

    queries = [
        f'{team1} {team2} 경기 결과',
        f'{team1} {team2} 스코어',
    ]

    for q in queries:
        try:
            url = f'https://m.search.naver.com/search.naver?query={urllib.parse.quote(q)}'
            resp = httpx.get(url, headers=headers, follow_redirects=True, timeout=4.0)
            html = resp.text

            for score_match in re.finditer(r'(?<!\d)(\d{1,2})\s*[:\-대]\s*(\d{1,2})(?!\d)', html):
                s1, s2 = int(score_match.group(1)), int(score_match.group(2))
                if s1 <= 12 and s2 <= 12 and not (s1 in [0, 5, 8, 9, 10, 11, 12] and s2 in [0, 30, 45]):
                    return f'{s1}-{s2}'
        except Exception:
            continue

    return None


def enrich_missing_scores(highlights: list[dict], enable_web_search: bool = True) -> bool:
    """Fill missing score_badge from a matching-match highlight or web search fallback."""
    donors = [h for h in highlights if h.get("score_badge")]
    changed = False
    for h in highlights:
        if h.get("score_badge"):
            continue
        pub_h = parse_published(h["published_at"])
        round_h = _round_num(h.get("title", ""))
        best = None
        best_diff = timedelta(hours=36)
        for d in donors:
            if h.get("competition") and d.get("competition") and h["competition"] != d["competition"]:
                continue
            round_d = _round_num(d.get("title", ""))
            if round_h and round_d and round_h != round_d:
                continue
            diff = abs(pub_h - parse_published(d["published_at"]))
            if diff <= best_diff:
                best_diff = diff
                best = d
        if best:
            h["score_badge"] = best["score_badge"]
            changed = True
        elif enable_web_search:
            score = fetch_score_from_web(h.get("title", ""), h.get("competition"))
            if score:
                h["score_badge"] = score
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


def run_sync(
    fetcher: VideoFetcher,
    path: Path = DEFAULT_DATA,
    now: Optional[datetime] = None,
    resolve_duration: Optional[bool] = None,
) -> dict:
    """Run one sync pass. Returns {"added": [...], "written": bool, "data": dict}."""
    started = time.perf_counter()
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    data = load_data(path, now)
    initialized_at = parse_published(data["meta"]["initialized_at"])
    known = {h["video_id"] for h in data["highlights"]}
    use_net_duration = (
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

    durations = {}
    if candidates and use_net_duration:
        needs_dur = [v.video_id for v, c in candidates if not getattr(v, "duration", None)]
        if needs_dur:
            with ThreadPoolExecutor(max_workers=min(10, len(needs_dur))) as executor:
                future_to_id = {executor.submit(fetch_video_duration, vid): vid for vid in needs_dur}
                for future in as_completed(future_to_id):
                    vid = future_to_id[future]
                    try:
                        durations[vid] = future.result()
                    except Exception:
                        durations[vid] = None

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

    enriched_scores = enrich_missing_scores(data["highlights"], enable_web_search=use_net_duration)
    enriched_comps = enrich_missing_competitions(data["highlights"])
    enriched = enriched_scores or enriched_comps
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

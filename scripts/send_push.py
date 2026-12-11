"""Spoiler-free Web Push notification sender for Atletico Highlights (VAPID / pywebpush).

Usage:
    python3 scripts/send_push.py notify --env prod --added-file /tmp/added.json
    python3 scripts/send_push.py test --env dev

Environment variables:
    VAPID_PRIVATE_KEY      Required. Base64url P-256 private key.
    PUSH_DISPATCH_SECRET   Required. Shared secret for /api/push/* dispatch endpoints.
    PUSH_BASE_URL          Optional. Defaults to https://atletico-highlights.pages.dev
    VAPID_SUBJECT          Optional. Defaults to mailto:admin@atletico-highlights.pages.dev
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Iterable, Optional

import httpx

DEFAULT_BASE_URL = "https://atletico-highlights.pages.dev"
DEFAULT_VAPID_SUBJECT = "mailto:admin@atletico-highlights.pages.dev"

_BRACKET_PREFIX_RE = re.compile(r"^\s*\[[^\]]+\]\s*")
_ROUND_PREFIX_RE = re.compile(r"^\s*(?:Round\s*\d+|\d+R|MD\d+|J\d+)\s+", re.IGNORECASE)
_SCORE_BETWEEN_TEAMS_RE = re.compile(r"(?<!\d)(\d{1,2})\s*-\s*(\d{1,2})(?!\d)")
_PIPE_TAIL_RE = re.compile(r"\s*[\|｜].*$")
_TRAILING_NOISE_RE = re.compile(
    r"\s*(?:"
    r"\d+\s*(?:분|-?Minute)\s*(?:하이라이트|Highlights?)"
    r"|하이라이트|Highlights?|주요\s*장면|Resumen"
    r"|이강인|Lee\s+Kang-?in|Juli[aá]n\s+[AÁ]lvarez|Griezmann|Lamine\s+Yamal"
    r")\s*$",
    re.IGNORECASE,
)
_SPOILER_GUARD_RE = re.compile(r"(?<!\d)\d{1,2}\s*[-:]\s*\d{1,2}(?!\d)")


def extract_spoiler_free_matchup(title: str) -> str:
    """Extract a clean 'Team A vs Team B' label with zero score or goalscorer spoilers."""
    text = str(title or "").strip()
    if not text:
        return "아틀레티코 마드리드 경기"

    # Drop everything after | or ｜ (removes '⚽ Grimaldo | HIGHLIGHTS, 2026/27 UCL' & channel tags)
    text = _PIPE_TAIL_RE.sub("", text).strip()
    # Drop leading bracket tags like [26/27 UCL], [라리가], [La Liga]
    while True:
        cleaned = _BRACKET_PREFIX_RE.sub("", text).strip()
        if cleaned == text:
            break
        text = cleaned
    # Drop leading round indicators like 15R, Round 14
    text = _ROUND_PREFIX_RE.sub("", text).strip()
    # Strip soccer-ball scorer notes if any appeared before a pipe
    text = re.sub(r"⚽.*$", "", text).strip()
    # Replace match score between team names with 'vs' (e.g. 'PSV 1-1 Atlético de Madrid' -> 'PSV vs Atlético de Madrid')
    text = _SCORE_BETWEEN_TEAMS_RE.sub(" vs ", text)
    # Strip trailing highlight/player descriptors repeatedly
    for _ in range(4):
        cleaned = _TRAILING_NOISE_RE.sub("", text).strip(" -–—·:.,")
        if cleaned == text:
            break
        text = cleaned

    text = re.sub(r"\s+vs\.?\s+", " vs ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" -–—·:.,")
    # Final belt-and-suspenders spoiler strip
    text = _SPOILER_GUARD_RE.sub("", text).strip()
    text = re.sub(r"\s+", " ", text).strip()

    if len(text) < 3:
        return "아틀레티코 마드리드 경기"
    return text[:80]


def match_dedup_key(highlight: dict[str, Any]) -> str:
    """Return a stable per-match deduplication key so each match triggers at most 1 push."""
    mid = str(highlight.get("match_id") or "").strip()
    if mid:
        return mid
    kickoff_or_pub = str(highlight.get("kickoff_at") or highlight.get("published_at") or "")[:10]
    comp = re.sub(r"[^a-zA-Z0-9]+", "", str(highlight.get("competition") or "any")).lower() or "any"
    if kickoff_or_pub:
        return f"date:{kickoff_or_pub}:{comp}"
    return f"vid:{highlight.get('video_id', 'unknown')}"


from urllib.parse import urlsplit


def _site_url(base_url: str, env_name: str) -> str:
    parsed = urlsplit(base_url.strip())
    origin = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else DEFAULT_BASE_URL
    return f"{origin}/dev/" if env_name == "dev" else f"{origin}/"


def build_spoiler_free_payload(
    highlight: dict[str, Any],
    *,
    env_name: str = "prod",
    base_url: str = DEFAULT_BASE_URL,
) -> dict[str, Any]:
    """Build Web Push notification JSON strictly without score or goalscorer spoilers."""
    comp = str(highlight.get("competition") or "").strip()
    matchup = extract_spoiler_free_matchup(str(highlight.get("title") or ""))
    title = f"새 경기 하이라이트 등록 ({comp})" if comp else "새 경기 하이라이트 등록"
    body = f"{matchup} 하이라이트가 올라왔습니다. 지금 확인해 보세요!"

    # Absolute spoiler guard
    title = _SPOILER_GUARD_RE.sub("", title).replace("⚽", "").strip()
    body = _SPOILER_GUARD_RE.sub("", body).replace("⚽", "").strip()

    target_url = _site_url(base_url, env_name)
    mkey = match_dedup_key(highlight)
    return {
        "title": title,
        "body": body,
        "url": target_url,
        "tag": f"atleti-{env_name}-{mkey}",
        "matchKey": mkey,
    }


def deduplicate_highlights_by_match(highlights: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep at most one representative highlight per match (preserving order)."""
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for h in highlights:
        key = match_dedup_key(h)
        if key in seen:
            continue
        seen.add(key)
        unique.append(h)
    return unique


def _dispatch_client(base_url: str, secret: str, timeout: float = 15.0) -> httpx.Client:
    return httpx.Client(
        base_url=base_url.rstrip("/"),
        timeout=timeout,
        follow_redirects=True,
        headers={
            "Authorization": f"Bearer {secret}",
            "Accept": "application/json",
            "User-Agent": "AtletiPushDispatcher/1.0 (+https://atletico-highlights.pages.dev)",
        },
    )


def send_web_push_batch(
    subscriptions: list[dict[str, Any]],
    payload: dict[str, Any],
    *,
    vapid_private_key: str,
    vapid_subject: str = DEFAULT_VAPID_SUBJECT,
    webpush_fn=None,
) -> tuple[int, list[str]]:
    """Send payload to all subscriptions; return (sent_count, dead_endpoints_to_prune)."""
    if webpush_fn is None:
        from pywebpush import webpush as webpush_fn  # type: ignore

    data_json = json.dumps(payload, ensure_ascii=False)
    sent = 0
    dead_endpoints: list[str] = []

    for sub in subscriptions:
        endpoint = sub.get("endpoint")
        keys = sub.get("keys") or {}
        if not endpoint or not keys.get("p256dh") or not keys.get("auth"):
            continue
        try:
            webpush_fn(
                subscription_info={"endpoint": endpoint, "keys": keys},
                data=data_json,
                vapid_private_key=vapid_private_key,
                vapid_claims={"sub": vapid_subject},
                ttl=60 * 60 * 6,
            )
            sent += 1
        except Exception as exc:
            resp = getattr(exc, "response", None)
            status = getattr(resp, "status_code", None)
            if status in (404, 410):
                dead_endpoints.append(endpoint)
            else:
                print(f"Push send failed for sub {sub.get('id', '?')}: HTTP {status} {exc!r}", file=sys.stderr)
    return sent, dead_endpoints


def notify_new_highlights(
    added: list[dict[str, Any]],
    *,
    env_name: str,
    base_url: str,
    dispatch_secret: str,
    vapid_private_key: str,
    vapid_subject: str = DEFAULT_VAPID_SUBJECT,
) -> dict[str, int]:
    unique_matches = deduplicate_highlights_by_match(added)
    if not unique_matches:
        return {"matches_notified": 0, "messages_sent": 0, "pruned": 0}

    with _dispatch_client(base_url, dispatch_secret) as client:
        subs_resp = client.get("/api/push/subscriptions", params={"env": env_name})
        subs_resp.raise_for_status()
        subs = subs_resp.json().get("subscriptions") or []
        if not subs:
            print(f"No push subscribers for env={env_name}; skipping dispatch.")
            return {"matches_notified": 0, "messages_sent": 0, "pruned": 0}

        matches_notified = 0
        messages_sent = 0
        all_dead: list[str] = []

        for h in unique_matches:
            mkey = match_dedup_key(h)
            sent_check = client.get("/api/push/sent", params={"env": env_name, "key": mkey})
            sent_check.raise_for_status()
            if sent_check.json().get("alreadySent"):
                print(f"Skipping already-notified match {mkey} (env={env_name}).")
                continue

            payload = build_spoiler_free_payload(h, env_name=env_name, base_url=base_url)
            sent_cnt, dead = send_web_push_batch(
                subs,
                payload,
                vapid_private_key=vapid_private_key,
                vapid_subject=vapid_subject,
            )
            all_dead.extend(dead)
            messages_sent += sent_cnt
            matches_notified += 1

            client.post(
                "/api/push/sent",
                json={"env": env_name, "matchKey": mkey, "title": payload["body"]},
            ).raise_for_status()

        pruned = 0
        if all_dead:
            unique_dead = sorted(set(all_dead))
            prune_resp = client.post("/api/push/prune", json={"endpoints": unique_dead})
            if prune_resp.is_success:
                pruned = int(prune_resp.json().get("pruned", len(unique_dead)))

    return {
        "matches_notified": matches_notified,
        "messages_sent": messages_sent,
        "pruned": pruned,
    }


def _require_env(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        print(f"ERROR: {name} environment variable is not set.", file=sys.stderr)
        sys.exit(2)
    return val


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Atletico Highlights spoiler-free Web Push sender")
    parser.add_argument("--base-url", default=os.environ.get("PUSH_BASE_URL", DEFAULT_BASE_URL))
    sub = parser.add_subparsers(dest="command", required=True)

    p_notify = sub.add_parser("notify", help="Send per-match spoiler-free push for newly added highlights")
    p_notify.add_argument("--env", choices=("prod", "dev"), default="prod")
    p_notify.add_argument("--added-file", type=Path, required=True)

    p_test = sub.add_parser("test", help="Send a spoiler-free test push notification")
    p_test.add_argument("--env", choices=("prod", "dev"), default="dev")

    args = parser.parse_args(argv)
    vapid_private = _require_env("VAPID_PRIVATE_KEY")
    dispatch_secret = _require_env("PUSH_DISPATCH_SECRET")
    vapid_subject = os.environ.get("VAPID_SUBJECT", DEFAULT_VAPID_SUBJECT).strip() or DEFAULT_VAPID_SUBJECT

    if args.command == "notify":
        if not args.added_file.exists():
            print("No added highlights file; nothing to notify.")
            return 0
        added = json.loads(args.added_file.read_text(encoding="utf-8"))
        if not isinstance(added, list) or not added:
            print("Added highlights list is empty; nothing to notify.")
            return 0
        stats = notify_new_highlights(
            added,
            env_name=args.env,
            base_url=args.base_url,
            dispatch_secret=dispatch_secret,
            vapid_private_key=vapid_private,
            vapid_subject=vapid_subject,
        )
        print(
            f"Push dispatch complete: matches={stats['matches_notified']} "
            f"sent={stats['messages_sent']} pruned={stats['pruned']}"
        )
        return 0

    if args.command == "test":
        with _dispatch_client(args.base_url, dispatch_secret) as client:
            resp = client.get("/api/push/subscriptions", params={"env": args.env})
            resp.raise_for_status()
            subs = resp.json().get("subscriptions") or []
            if not subs:
                print(f"No subscribers registered for env={args.env}.")
                return 0
            target = _site_url(args.base_url, args.env)
            payload = {
                "title": f"새 경기 하이라이트 등록 테스트 ({'DEV' if args.env == 'dev' else 'UCL'})",
                "body": "PSV vs AT 마드리드 하이라이트가 올라왔습니다. 지금 확인해 보세요!",
                "url": target,
                "tag": f"atleti-{args.env}-test",
            }
            sent, dead = send_web_push_batch(
                subs,
                payload,
                vapid_private_key=vapid_private,
                vapid_subject=vapid_subject,
            )
            if dead:
                client.post("/api/push/prune", json={"endpoints": sorted(set(dead))})
            print(f"Test push sent={sent} subscribers={len(subs)} pruned={len(dead)}")
            return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())

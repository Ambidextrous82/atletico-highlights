"""Daily bug report triage CLI for Atletico Highlights (/admin API).

Usage:
    python3 scripts/triage_bug_reports.py fetch [--status open,reviewing] [--format markdown|json]
    python3 scripts/triage_bug_reports.py update <REPORT_ID> [--status open|reviewing|resolved] [--note "..."]
    python3 scripts/triage_bug_reports.py delete <REPORT_ID>

Environment variables:
    ADMIN_PASSWORD  Required. Admin login password (never passed on CLI or printed).
    ADMIN_BASE_URL  Optional. Defaults to https://atletico-highlights.pages.dev
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import html
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional

import httpx

DEFAULT_BASE_URL = "https://atletico-highlights.pages.dev"
KST = timezone(timedelta(hours=9))
VALID_STATUSES = ("open", "reviewing", "resolved")

_TEST_ONLY_RE = re.compile(
    r"^\s*(?:테스트(?:용|입니다|중)?|test(?:ing)?|asdf+|qwer+|ㅁㄴㅇㄹ+|1234+|hello|hi|확인용?)\s*[.!~?]*\s*$",
    re.IGNORECASE,
)


def to_kst_str(iso_ts: Optional[str]) -> str:
    """Convert an ISO-8601 UTC timestamp string into readable KST text."""
    if not iso_ts:
        return "-"
    try:
        raw = iso_ts.replace("Z", "+00:00")
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(KST).strftime("%Y-%m-%d %H:%M KST")
    except ValueError:
        return str(iso_ts)


def parse_utc(iso_ts: Optional[str]) -> Optional[datetime]:
    if not iso_ts:
        return None
    try:
        raw = iso_ts.replace("Z", "+00:00")
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def is_likely_test_report(report: dict[str, Any]) -> bool:
    """Heuristically tag trivial test submissions so real user bugs stand out."""
    msg = str(report.get("message") or "").strip()
    if not msg:
        return True
    return bool(_TEST_ONLY_RE.match(msg))


def filter_reports(
    reports: Iterable[dict[str, Any]],
    statuses: Optional[set[str]] = None,
    since_hours: Optional[float] = None,
    now: Optional[datetime] = None,
) -> list[dict[str, Any]]:
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    cutoff = now_utc - timedelta(hours=since_hours) if since_hours is not None else None
    out: list[dict[str, Any]] = []
    for r in reports:
        status = str(r.get("status") or "open")
        if statuses and status not in statuses:
            continue
        if cutoff is not None:
            created = parse_utc(r.get("createdAt"))
            if created is not None and created < cutoff:
                continue
        out.append(r)
    return out


def summarize_reports(
    payload: dict[str, Any],
    statuses: Optional[set[str]] = None,
    since_hours: Optional[float] = None,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    counts = payload.get("counts") or {}
    all_reports = payload.get("reports") or []
    filtered = filter_reports(all_reports, statuses=statuses, since_hours=since_hours, now=now_utc)

    actionable: list[dict[str, Any]] = []
    likely_tests: list[dict[str, Any]] = []
    for r in filtered:
        enriched = dict(r)
        enriched["createdAtKst"] = to_kst_str(r.get("createdAt"))
        enriched["updatedAtKst"] = to_kst_str(r.get("updatedAt"))
        enriched["likelyTest"] = is_likely_test_report(r)
        if enriched["likelyTest"]:
            likely_tests.append(enriched)
        else:
            actionable.append(enriched)

    return {
        "fetchedAtKst": now_utc.astimezone(KST).strftime("%Y-%m-%d %H:%M KST"),
        "counts": {
            "total": int(counts.get("total", len(all_reports))),
            "open": int(counts.get("open", 0)),
            "reviewing": int(counts.get("reviewing", 0)),
            "resolved": int(counts.get("resolved", 0)),
        },
        "actionable": actionable,
        "likelyTests": likely_tests,
    }


def _escape_cell(text: Any) -> str:
    return str(text or "").replace("|", "\\|").replace("\r\n", " ").replace("\n", " ").strip()


def format_markdown(summary: dict[str, Any], base_url: str = DEFAULT_BASE_URL) -> str:
    c = summary["counts"]
    lines = [
        f"## 🐞 버그 리포트 일일 브리핑 ({summary['fetchedAtKst']})",
        "",
        f"- 전체: **{c['total']}건** (미확인 `open` **{c['open']}건** / 검토중 `reviewing` **{c['reviewing']}건** / 해결됨 `resolved` **{c['resolved']}건**)",
        f"- 관리자 페이지: {base_url.rstrip('/')}/admin",
        "",
    ]

    actionable = summary["actionable"]
    likely_tests = summary["likelyTests"]

    if not actionable and not likely_tests:
        lines.append("현재 확인이 필요한 미해결 버그 리포트가 없습니다. 🎉")
        return "\n".join(lines)

    if actionable:
        lines.append(f"### 확인 필요 리포트 ({len(actionable)}건)")
        lines.append("")
        lines.append("| # | 상태 | 환경 | 접수 시각 (KST) | 내용 | 화면/URL | ID |")
        lines.append("|---|---|---|---|---|---|---|")
        for idx, r in enumerate(actionable, 1):
            env = _escape_cell(r.get("env") or "prod")
            status = _escape_cell(r.get("status") or "open")
            kst = _escape_cell(r.get("createdAtKst"))
            msg = _escape_cell(r.get("message"))
            screen = _escape_cell(r.get("screen") or "-")
            page = _escape_cell(r.get("pageUrl") or "-")
            rid = _escape_cell(r.get("id"))
            lines.append(f"| {idx} | `{status}` | `{env}` | {kst} | {msg} | {screen} / {page} | `{rid[:8]}` |")
            if r.get("adminNote"):
                lines.append(f"  - 기존 메모 (`{rid[:8]}`): {r['adminNote']}")
        lines.append("")
    else:
        lines.append("실사용자 버그 리포트는 0건입니다.")
        lines.append("")

    if likely_tests:
        lines.append(f"### 테스트용으로 추정되는 리포트 ({len(likely_tests)}건)")
        lines.append("")
        for r in likely_tests:
            lines.append(
                f"- `{str(r.get('id', ''))[:8]}` (`{r.get('status', 'open')}` / `{r.get('env', 'dev')}` / {r.get('createdAtKst')}): {_escape_cell(r.get('message'))}"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _status_badge_kr(status: str) -> str:
    return {"open": "🔴 미확인", "reviewing": "🟡 검토중", "resolved": "🟢 해결됨"}.get(status, status)


def format_telegram_html(
    summary: dict[str, Any],
    base_url: str = DEFAULT_BASE_URL,
    max_items: int = 12,
) -> str:
    """Format a mobile-friendly Telegram HTML briefing under the 4096-char limit."""
    c = summary["counts"]
    actionable = summary["actionable"]
    likely_tests = summary["likelyTests"]

    lines = [
        "🐞 <b>Atleti Highlights 버그 브리핑</b>",
        f"<i>{html.escape(str(summary['fetchedAtKst']))}</i>",
        "",
        f"📊 미확인 <b>{c['open']}건</b> · 검토중 <b>{c['reviewing']}건</b> · 해결됨 {c['resolved']}건",
        "",
    ]

    if not actionable:
        lines.append("현재 확인이 필요한 실사용자 버그 리포트가 없습니다. 🎉")
    else:
        shown = actionable[:max_items]
        for idx, r in enumerate(shown, 1):
            status = _status_badge_kr(str(r.get("status") or "open"))
            env = html.escape(str(r.get("env") or "prod"))
            kst = html.escape(str(r.get("createdAtKst") or "-").replace(" KST", ""))
            raw_msg = str(r.get("message") or "").strip().replace("\r\n", " ").replace("\n", " ")
            if len(raw_msg) > 140:
                raw_msg = raw_msg[:137] + "..."
            msg = html.escape(raw_msg)
            rid = html.escape(str(r.get("id") or "")[:8])
            screen = html.escape(str(r.get("screen") or "-"))
            lines.append(f"<b>{idx}.</b> {status} · <code>{env}</code> · {kst}")
            lines.append(f"   <b>{msg}</b>")
            lines.append(f"   └ 화면 <code>{screen}</code> · ID <code>{rid}</code>")
            note = str(r.get("adminNote") or "").strip()
            if note:
                short_note = note if len(note) <= 100 else note[:97] + "..."
                lines.append(f"   └ 메모: <i>{html.escape(short_note)}</i>")
            lines.append("")

        remaining = len(actionable) - len(shown)
        if remaining > 0:
            lines.append(f"… 외 <b>{remaining}건</b>은 /admin 페이지에서 확인해 주세요.")
            lines.append("")

    if likely_tests:
        lines.append(f"🧪 테스트용 추정 리포트 {len(likely_tests)}건 제외됨")
        lines.append("")

    lines.append('💡 수정이 필요하면 Antigravity에서 <code>"1번 dev에 픽스해줘"</code>라고 입력해 주세요.')
    text = "\n".join(lines).strip()
    if len(text) > 4000:
        text = text[:3960] + "\n… (이하 /admin 확인)"
    return text


def send_telegram_message(
    bot_token: str,
    chat_id: str,
    text_html: str,
    base_url: str = DEFAULT_BASE_URL,
    timeout: float = 15.0,
) -> dict[str, Any]:
    origin = base_url.rstrip("/")
    payload = {
        "chat_id": str(chat_id),
        "text": text_html,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
        "reply_markup": {
            "inline_keyboard": [
                [
                    {"text": "🛠 /admin 열기", "url": f"{origin}/admin"},
                    {"text": "🧪 개발계 열기", "url": f"{origin}/dev/"},
                ]
            ]
        },
    }
    resp = httpx.post(
        f"https://api.telegram.org/bot{bot_token}/sendMessage",
        json=payload,
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram API error: {data.get('description', 'unknown error')}")
    return data


@contextmanager
def _admin_client(base_url: str, password: str, timeout: float = 15.0):
    with httpx.Client(
        base_url=base_url.rstrip("/"),
        timeout=timeout,
        headers={
            "User-Agent": "AtletiHighlightsTriage/1.0 (+https://atletico-highlights.pages.dev)",
            "Accept": "application/json",
        },
        follow_redirects=True,
    ) as client:
        resp = client.post("/api/admin/login", json={"password": password})
        if resp.status_code != 200:
            raise RuntimeError(f"Admin login failed with HTTP {resp.status_code}")
        yield client


def fetch_reports_api(base_url: str, password: str, limit: int = 200) -> dict[str, Any]:
    with _admin_client(base_url, password) as client:
        resp = client.get("/api/admin/reports", params={"limit": str(limit)})
        resp.raise_for_status()
        return resp.json()


def update_report_api(
    base_url: str,
    password: str,
    report_id: str,
    *,
    status: Optional[str] = None,
    note: Optional[str] = None,
) -> dict[str, Any]:
    patch: dict[str, Any] = {}
    if status is not None:
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid status: {status}")
        patch["status"] = status
    if note is not None:
        patch["adminNote"] = note
    if not patch:
        raise ValueError("Provide at least --status or --note")

    with _admin_client(base_url, password) as client:
        resp = client.patch(f"/api/admin/reports/{report_id}", json=patch)
        resp.raise_for_status()
        return resp.json()


def delete_report_api(base_url: str, password: str, report_id: str) -> dict[str, Any]:
    with _admin_client(base_url, password) as client:
        resp = client.delete(f"/api/admin/reports/{report_id}")
        resp.raise_for_status()
        return resp.json()


def _require_env(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        print(f"ERROR: {name} environment variable is not set.", file=sys.stderr)
        sys.exit(2)
    return val


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Atletico Highlights admin bug report triage CLI")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("ADMIN_BASE_URL", DEFAULT_BASE_URL),
        help=f"Admin site origin (default: {DEFAULT_BASE_URL})",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_fetch = sub.add_parser("fetch", help="Fetch and summarize admin bug reports")
    p_fetch.add_argument(
        "--status",
        default="open,reviewing",
        help="Comma-separated statuses to include, or 'all' (default: open,reviewing)",
    )
    p_fetch.add_argument(
        "--since-hours",
        type=float,
        default=None,
        help="Only include reports created within the last N hours",
    )
    p_fetch.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown)",
    )
    p_fetch.add_argument("--limit", type=int, default=200)

    p_tg = sub.add_parser("notify-telegram", help="Send bug report briefing to Telegram Bot")
    p_tg.add_argument(
        "--status",
        default="open,reviewing",
        help="Comma-separated statuses to include (default: open,reviewing)",
    )
    p_tg.add_argument(
        "--since-hours",
        type=float,
        default=None,
        help="Only include reports created within the last N hours",
    )
    p_tg.add_argument(
        "--always",
        action="store_true",
        help="Send even when there are 0 actionable bug reports",
    )
    p_tg.add_argument(
        "--dry-run",
        action="store_true",
        help="Print formatted Telegram HTML instead of sending",
    )
    p_tg.add_argument("--limit", type=int, default=200)

    p_update = sub.add_parser("update", help="Update a bug report's status or admin note")
    p_update.add_argument("report_id", help="Full UUID of the bug report")
    p_update.add_argument("--status", choices=VALID_STATUSES, default=None)
    p_update.add_argument("--note", default=None)

    p_delete = sub.add_parser("delete", help="Delete a bug report (e.g. test entry)")
    p_delete.add_argument("report_id", help="Full UUID of the bug report")

    args = parser.parse_args(argv)
    password = _require_env("ADMIN_PASSWORD")

    if args.command == "fetch":
        raw_status = (args.status or "").strip().lower()
        statuses = None if raw_status in ("", "all") else {s.strip() for s in raw_status.split(",") if s.strip()}
        payload = fetch_reports_api(args.base_url, password, limit=args.limit)
        summary = summarize_reports(payload, statuses=statuses, since_hours=args.since_hours)
        if args.format == "json":
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            print(format_markdown(summary, base_url=args.base_url), end="")
        return 0

    if args.command == "notify-telegram":
        raw_status = (args.status or "").strip().lower()
        statuses = None if raw_status in ("", "all") else {s.strip() for s in raw_status.split(",") if s.strip()}
        payload = fetch_reports_api(args.base_url, password, limit=args.limit)
        summary = summarize_reports(payload, statuses=statuses, since_hours=args.since_hours)
        actionable_count = len(summary["actionable"])
        if actionable_count == 0 and not args.always:
            print("Skipped Telegram notification: 0 actionable bug reports.")
            return 0
        text_html = format_telegram_html(summary, base_url=args.base_url)
        if args.dry_run:
            print(text_html)
            return 0
        bot_token = _require_env("TELEGRAM_BOT_TOKEN")
        chat_id = _require_env("TELEGRAM_CHAT_ID")
        res = send_telegram_message(bot_token, chat_id, text_html, base_url=args.base_url)
        msg_id = (res.get("result") or {}).get("message_id")
        print(f"Sent Telegram briefing (actionable={actionable_count}, message_id={msg_id}).")
        return 0

    if args.command == "update":
        res = update_report_api(args.base_url, password, args.report_id, status=args.status, note=args.note)
        rep = res.get("report", {})
        print(
            f"Updated {rep.get('id', args.report_id)} -> status={rep.get('status')} note={rep.get('adminNote', '')!r}"
        )
        return 0

    if args.command == "delete":
        res = delete_report_api(args.base_url, password, args.report_id)
        print(f"Deleted {res.get('id', args.report_id)} (deleted={res.get('deleted')})")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())

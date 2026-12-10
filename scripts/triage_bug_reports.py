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


def _require_password() -> str:
    pw = os.environ.get("ADMIN_PASSWORD", "").strip()
    if not pw:
        print("ERROR: ADMIN_PASSWORD environment variable is not set.", file=sys.stderr)
        sys.exit(2)
    return pw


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

    p_update = sub.add_parser("update", help="Update a bug report's status or admin note")
    p_update.add_argument("report_id", help="Full UUID of the bug report")
    p_update.add_argument("--status", choices=VALID_STATUSES, default=None)
    p_update.add_argument("--note", default=None)

    p_delete = sub.add_parser("delete", help="Delete a bug report (e.g. test entry)")
    p_delete.add_argument("report_id", help="Full UUID of the bug report")

    args = parser.parse_args(argv)
    password = _require_password()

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

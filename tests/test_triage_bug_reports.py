import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from triage_bug_reports import (  # noqa: E402
    format_markdown,
    format_telegram_html,
    is_likely_test_report,
    summarize_reports,
    to_kst_str,
)


def test_to_kst_str_converts_utc():
    assert to_kst_str("2026-12-10T15:27:15.426Z") == "2026-12-11 00:27 KST"
    assert to_kst_str(None) == "-"


def test_is_likely_test_report_tags_trivial_tests_only():
    assert is_likely_test_report({"message": "테스트용"})
    assert is_likely_test_report({"message": "test"})
    assert is_likely_test_report({"message": "asdf"})
    assert not is_likely_test_report({"message": "일부 영상에서 라리가 배지가 안보임"})
    assert not is_likely_test_report({"message": "테스트 계정에서 로그인 버튼이 안눌림"})


def test_summarize_and_format_markdown():
    payload = {
        "counts": {"total": 3, "open": 2, "reviewing": 0, "resolved": 1},
        "reports": [
            {
                "id": "924a366e-d1a9-409d-b1c8-151507eb4706",
                "status": "open",
                "env": "prod",
                "createdAt": "2026-12-10T15:27:15.426Z",
                "message": "일부 영상에서 라리가 배지가 안보임",
                "screen": "360x697",
                "pageUrl": "https://atletico-highlights.pages.dev/",
                "adminNote": "",
            },
            {
                "id": "0aaa2df7-4084-47f6-9346-4cb780d5bb92",
                "status": "open",
                "env": "dev",
                "createdAt": "2026-12-10T07:31:10.062Z",
                "message": "테스트용",
                "screen": "360x697",
                "pageUrl": "https://dev.atletico-highlights.pages.dev/",
                "adminNote": "",
            },
            {
                "id": "ffffffff-0000-0000-0000-000000000001",
                "status": "resolved",
                "env": "prod",
                "createdAt": "2026-12-09T01:00:00Z",
                "message": "이미 해결된 이슈",
            },
        ],
    }

    now = datetime(2026, 12, 10, 23, 0, 0, tzinfo=timezone.utc)  # 2026-12-11 08:00 KST
    summary = summarize_reports(payload, statuses={"open", "reviewing"}, now=now)
    assert summary["fetchedAtKst"] == "2026-12-11 08:00 KST"
    assert len(summary["actionable"]) == 1
    assert len(summary["likelyTests"]) == 1
    assert summary["actionable"][0]["id"].startswith("924a366e")

    md = format_markdown(summary)
    assert "2026-12-11 08:00 KST" in md
    assert "일부 영상에서 라리가 배지가 안보임" in md
    assert "테스트용으로 추정되는 리포트 (1건)" in md
    assert "이미 해결된 이슈" not in md


def test_format_markdown_when_zero_open():
    payload = {"counts": {"total": 1, "open": 0, "reviewing": 0, "resolved": 1}, "reports": []}
    now = datetime(2026, 12, 10, 23, 0, 0, tzinfo=timezone.utc)
    summary = summarize_reports(payload, statuses={"open", "reviewing"}, now=now)
    md = format_markdown(summary)
    assert "미해결 버그 리포트가 없습니다" in md


def test_format_telegram_html_escapes_and_formats():
    payload = {
        "counts": {"total": 2, "open": 1, "reviewing": 0, "resolved": 0},
        "reports": [
            {
                "id": "924a366e-d1a9-409d-b1c8-151507eb4706",
                "status": "open",
                "env": "prod",
                "createdAt": "2026-12-10T15:27:15.426Z",
                "message": "카드 <script> & 라리가 배지 누락",
                "screen": "360x697",
                "adminNote": "",
            },
            {
                "id": "0aaa2df7-4084-47f6-9346-4cb780d5bb92",
                "status": "open",
                "env": "dev",
                "createdAt": "2026-12-10T07:31:10.062Z",
                "message": "테스트용",
            },
        ],
    }
    now = datetime(2026, 12, 10, 23, 0, 0, tzinfo=timezone.utc)
    summary = summarize_reports(payload, statuses={"open", "reviewing"}, now=now)
    tg = format_telegram_html(summary)
    assert "Atleti Highlights 버그 브리핑" in tg
    assert "&lt;script&gt; &amp; 라리가 배지 누락" in tg
    assert "테스트용 추정 리포트 1건 제외됨" in tg
    assert len(tg) < 4096


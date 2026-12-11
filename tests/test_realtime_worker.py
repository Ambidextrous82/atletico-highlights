import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from realtime_worker import compute_poll_decision, parse_branches  # noqa: E402


def test_compute_poll_decision_fast_during_post_match_golden_window():
    kickoff = datetime(2026, 12, 13, 13, 0, tzinfo=timezone.utc)
    # 2h 15m after kickoff -> right when match finishes & highlights drop
    now = kickoff + timedelta(hours=2, minutes=15)
    d = compute_poll_decision(now, [kickoff], fast_sec=120, followup_sec=300, idle_sec=900)
    assert d.mode == "fast"
    assert d.interval_sec == 120


def test_compute_poll_decision_followup_for_late_official_uploads():
    kickoff = datetime(2026, 12, 13, 13, 0, tzinfo=timezone.utc)
    # 20h after kickoff -> catches 24h-delayed official club YouTube highlights
    now = kickoff + timedelta(hours=20)
    d = compute_poll_decision(now, [kickoff], fast_sec=120, followup_sec=300, idle_sec=900)
    assert d.mode == "followup"
    assert d.interval_sec == 300


def test_compute_poll_decision_idle_between_matchdays():
    kickoff = datetime(2026, 12, 13, 13, 0, tzinfo=timezone.utc)
    now = kickoff - timedelta(hours=40)
    d = compute_poll_decision(now, [kickoff], fast_sec=120, followup_sec=300, idle_sec=900)
    assert d.mode == "idle"
    assert d.interval_sec == 900


def test_compute_poll_decision_pre_kickoff_warmup():
    kickoff = datetime(2026, 12, 13, 13, 0, tzinfo=timezone.utc)
    now = kickoff - timedelta(minutes=20)
    d = compute_poll_decision(now, [kickoff], fast_sec=120, followup_sec=300, idle_sec=900)
    assert d.mode == "followup"
    assert d.interval_sec == 300


def test_compute_poll_decision_handles_empty_kickoffs():
    now = datetime(2026, 12, 11, 15, 0, tzinfo=timezone.utc)
    d = compute_poll_decision(now, [], fast_sec=120, followup_sec=300, idle_sec=900)
    assert d.mode == "idle"
    assert d.interval_sec == 900


def test_parse_branches():
    assert parse_branches("main, dev") == ["main", "dev"]
    assert parse_branches("") == ["main", "dev"]
    assert parse_branches("main") == ["main"]

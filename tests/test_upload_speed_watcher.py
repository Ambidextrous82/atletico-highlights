"""Unit tests for scripts/upload_speed_watcher.py."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import upload_speed_watcher as watcher  # noqa: E402


def _payload(videos: list[dict], last_checked_at: str = "2026-12-13T15:00:00Z") -> dict:
    return {
        "meta": {"last_checked_at": last_checked_at},
        "highlights": videos,
    }


def test_format_duration():
    assert watcher.format_duration(45) == "45초"
    assert watcher.format_duration(125) == "2분 5초"
    assert watcher.format_duration(3723) == "1시간 2분 3초"


def test_poll_once_baseline_then_dev_then_prod_comparison(tmp_path: Path):
    base_video = {
        "video_id": "OLD001",
        "title": "기존 영상",
        "channel_label": "SPOTV",
        "published_at": "2026-12-10T20:00:00Z",
    }
    new_video = {
        "video_id": "NEW001",
        "title": "[라리가] 발렌시아 vs AT 마드리드 하이라이트",
        "channel_label": "쿠팡플레이",
        "published_at": "2026-12-13T15:00:00Z",
    }

    live_data = {
        watcher.DEFAULT_TARGETS[0].data_url: _payload([base_video], "2026-12-13T14:55:00Z"),
        watcher.DEFAULT_TARGETS[1].data_url: _payload([base_video], "2026-12-13T14:55:00Z"),
    }
    sent_reports: list[tuple[Path | None, str]] = []

    def fake_capture(_url: str, out_path: Path) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        return out_path

    def fake_notify(_tok: str, _cid: str, photo: Path | None, caption: str) -> dict:
        sent_reports.append((photo, caption))
        return {"ok": True}

    state: dict = {"envs": {}, "detections": {}}

    # Cycle 1: initialize baseline -> zero notifications
    t0 = datetime(2026, 12, 13, 14, 58, 0, tzinfo=timezone.utc)
    events = watcher.poll_once(
        watcher.DEFAULT_TARGETS,
        state,
        screenshot_dir=tmp_path / "shots",
        bot_token="tok",
        chat_id="123",
        fetch_fn=lambda u: live_data[u],
        capture_fn=fake_capture,
        notify_fn=fake_notify,
        now_fn=lambda: t0,
    )
    assert events == []
    assert sent_reports == []
    assert state["envs"]["dev"]["seen_ids"] == ["OLD001"]
    assert state["envs"]["prod"]["seen_ids"] == ["OLD001"]

    # Cycle 2: DEV publishes NEW001 at 15:01:30Z (+1m 30s after YouTube)
    live_data[watcher.DEFAULT_TARGETS[0].data_url] = _payload(
        [new_video, base_video], "2026-12-13T15:01:12Z"
    )
    t_dev = datetime(2026, 12, 13, 15, 1, 30, tzinfo=timezone.utc)
    events = watcher.poll_once(
        watcher.DEFAULT_TARGETS,
        state,
        screenshot_dir=tmp_path / "shots",
        bot_token="tok",
        chat_id="123",
        fetch_fn=lambda u: live_data[u],
        capture_fn=fake_capture,
        notify_fn=fake_notify,
        now_fn=lambda: t_dev,
    )
    assert len(events) == 1
    assert events[0]["env"] == "dev"
    assert events[0]["sent"] is True
    assert len(sent_reports) == 1
    dev_photo, dev_caption = sent_reports[0]
    assert dev_photo is not None and dev_photo.exists()
    assert "개발계 (DEV)" in dev_caption
    assert "1분 30초" in dev_caption
    assert "속도 비교" not in dev_caption

    # Cycle 3: PROD publishes NEW001 47m 15s later (15:48:45Z)
    live_data[watcher.DEFAULT_TARGETS[1].data_url] = _payload(
        [new_video, base_video], "2026-12-13T15:48:20Z"
    )
    t_prod = datetime(2026, 12, 13, 15, 48, 45, tzinfo=timezone.utc)
    events = watcher.poll_once(
        watcher.DEFAULT_TARGETS,
        state,
        screenshot_dir=tmp_path / "shots",
        bot_token="tok",
        chat_id="123",
        fetch_fn=lambda u: live_data[u],
        capture_fn=fake_capture,
        notify_fn=fake_notify,
        now_fn=lambda: t_prod,
    )
    assert len(events) == 1
    assert events[0]["env"] == "prod"
    assert len(sent_reports) == 2
    prod_photo, prod_caption = sent_reports[1]
    assert prod_photo is not None and prod_photo.exists()
    assert "운영계 (PROD)" in prod_caption
    assert "48분 45초" in prod_caption
    assert "개발계 vs 운영계 속도 비교" in prod_caption
    assert "개발계(OCI)가 <b>47분 15초</b> 더 빠름!" in prod_caption

    # Cycle 4: no duplicate notifications on subsequent polls
    events = watcher.poll_once(
        watcher.DEFAULT_TARGETS,
        state,
        screenshot_dir=tmp_path / "shots",
        bot_token="tok",
        chat_id="123",
        fetch_fn=lambda u: live_data[u],
        capture_fn=fake_capture,
        notify_fn=fake_notify,
        now_fn=lambda: t_prod,
    )
    assert events == []
    assert len(sent_reports) == 2


def test_poll_once_falls_back_to_text_when_screenshot_fails(tmp_path: Path):
    base_video = {"video_id": "OLD001", "title": "기존", "published_at": "2026-12-10T20:00:00Z"}
    new_video = {"video_id": "NEW002", "title": "신규", "published_at": "2026-12-13T16:00:00Z"}

    state = {
        "envs": {
            "dev": {"seen_ids": ["OLD001"]},
            "prod": {"seen_ids": ["OLD001"]},
        },
        "detections": {},
    }
    live_data = {
        watcher.DEFAULT_TARGETS[0].data_url: _payload([new_video, base_video]),
        watcher.DEFAULT_TARGETS[1].data_url: _payload([base_video]),
    }
    captured: list[tuple[Path | None, str]] = []

    def failing_capture(_url: str, _out: Path) -> Path:
        raise RuntimeError("browser crashed")

    events = watcher.poll_once(
        watcher.DEFAULT_TARGETS,
        state,
        screenshot_dir=tmp_path / "shots",
        bot_token="tok",
        chat_id="123",
        fetch_fn=lambda u: live_data[u],
        capture_fn=failing_capture,
        notify_fn=lambda _t, _c, p, cap: captured.append((p, cap)) or {"ok": True},
        now_fn=lambda: datetime(2026, 12, 13, 16, 2, 0, tzinfo=timezone.utc),
    )
    assert len(events) == 1
    assert captured[0][0] is None
    assert "2분 0초" in captured[0][1]


def test_poll_once_one_shot_stops_after_first_comparison(tmp_path: Path):
    base = {"video_id": "OLD001", "title": "기존", "published_at": "2026-12-10T20:00:00Z"}
    v1 = {"video_id": "NEW101", "title": "첫 신규 영상", "published_at": "2026-12-13T15:00:00Z"}
    v2 = {"video_id": "NEW202", "title": "다음 경기 영상", "published_at": "2026-12-16T22:00:00Z"}

    state = {
        "envs": {
            "dev": {"seen_ids": ["OLD001"]},
            "prod": {"seen_ids": ["OLD001"]},
        },
        "detections": {},
    }
    sent: list[str] = []

    def fake_capture(_url: str, out_path: Path) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        return out_path

    # Step 1: DEV sees v1 -> not completed yet
    live = {
        watcher.DEFAULT_TARGETS[0].data_url: _payload([v1, base]),
        watcher.DEFAULT_TARGETS[1].data_url: _payload([base]),
    }
    watcher.poll_once(
        watcher.DEFAULT_TARGETS,
        state,
        screenshot_dir=tmp_path / "shots",
        bot_token="tok",
        chat_id="123",
        fetch_fn=lambda u: live[u],
        capture_fn=fake_capture,
        notify_fn=lambda _t, _c, _p, cap: sent.append(cap) or {"ok": True},
        now_fn=lambda: datetime(2026, 12, 13, 15, 1, 0, tzinfo=timezone.utc),
        one_shot=True,
    )
    assert not state.get("completed")
    assert len(sent) == 1

    # Step 2: PROD sees v1 -> comparison complete, auto-stop notice appended
    live[watcher.DEFAULT_TARGETS[1].data_url] = _payload([v1, base])
    watcher.poll_once(
        watcher.DEFAULT_TARGETS,
        state,
        screenshot_dir=tmp_path / "shots",
        bot_token="tok",
        chat_id="123",
        fetch_fn=lambda u: live[u],
        capture_fn=fake_capture,
        notify_fn=lambda _t, _c, _p, cap: sent.append(cap) or {"ok": True},
        now_fn=lambda: datetime(2026, 12, 13, 15, 45, 0, tzinfo=timezone.utc),
        one_shot=True,
    )
    assert state.get("completed") is True
    assert len(sent) == 2
    assert "자동 감시를 종료합니다" in sent[1]

    # Step 3: Next match v2 appears -> completely ignored because completed=True
    live[watcher.DEFAULT_TARGETS[0].data_url] = _payload([v2, v1, base])
    live[watcher.DEFAULT_TARGETS[1].data_url] = _payload([v2, v1, base])
    events = watcher.poll_once(
        watcher.DEFAULT_TARGETS,
        state,
        screenshot_dir=tmp_path / "shots",
        bot_token="tok",
        chat_id="123",
        fetch_fn=lambda u: live[u],
        capture_fn=fake_capture,
        notify_fn=lambda _t, _c, _p, cap: sent.append(cap) or {"ok": True},
        now_fn=lambda: datetime(2026, 12, 16, 22, 2, 0, tzinfo=timezone.utc),
        one_shot=True,
    )
    assert events == []
    assert len(sent) == 2


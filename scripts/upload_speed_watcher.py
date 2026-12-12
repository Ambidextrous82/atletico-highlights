#!/usr/bin/env python3
"""24/7 upload speed watcher for Production (main) vs Development (dev).

Polls the live Cloudflare Pages `highlights.json` endpoints for both `dev`
(synced by the OCI realtime worker) and `prod` (synced by GitHub Actions).
Whenever a new highlight `video_id` appears live on either environment:

1. Records the exact detection timestamp (UTC / KST) and lag vs YouTube `published_at`.
2. Captures a real mobile-viewport PNG screenshot of the live web app using
   headless Chromium (Playwright) with Service Workers blocked so fresh data renders.
3. Sends the screenshot + formatted timestamp/latency report (and side-by-side
   DEV vs PROD speed comparison once both environments have published the video)
   directly to Telegram via `sendPhoto`.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import signal
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import httpx

KST = timezone(timedelta(hours=9))
DEFAULT_POLL_INTERVAL_SEC = 20
TELEGRAM_CAPTION_LIMIT = 1024


@dataclass(frozen=True)
class EnvTarget:
    key: str          # "dev" or "prod"
    label: str        # Korean display label
    badge: str        # Emoji badge
    engine: str       # Sync engine description
    page_url: str     # Live web app URL
    data_url: str     # Live highlights.json URL


DEFAULT_TARGETS: tuple[EnvTarget, ...] = (
    EnvTarget(
        key="dev",
        label="개발계 (DEV)",
        badge="🟢",
        engine="OCI 워커",
        page_url="https://atletico-highlights.pages.dev/dev/",
        data_url="https://atletico-highlights.pages.dev/dev/data/highlights.json",
    ),
    EnvTarget(
        key="prod",
        label="운영계 (PROD)",
        badge="🔴",
        engine="GitHub Actions",
        page_url="https://atletico-highlights.pages.dev/",
        data_url="https://atletico-highlights.pages.dev/data/highlights.json",
    ),
)

_STOP = False


def _handle_signal(signum: int, _frame: Any) -> None:
    global _STOP
    _STOP = True
    _log(f"Received signal {signum}; exiting after current cycle.")


def _log(msg: str) -> None:
    now_kst = datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S KST")
    print(f"[{now_kst}] {msg}", flush=True)


def parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_kst(dt: datetime | None) -> str:
    if dt is None:
        return "알 수 없음"
    return dt.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S KST")


def format_kst_time(dt: datetime | None) -> str:
    if dt is None:
        return "-"
    return dt.astimezone(KST).strftime("%H:%M:%S KST")


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "계산 불가"
    total = int(round(abs(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    sign = "-" if seconds < 0 else ""
    if hours > 0:
        return f"{sign}{hours}시간 {minutes}분 {secs}초"
    if minutes > 0:
        return f"{sign}{minutes}분 {secs}초"
    return f"{sign}{secs}초"


def load_state(state_path: Path) -> dict[str, Any]:
    if not state_path.exists():
        return {"envs": {}, "detections": {}}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"envs": {}, "detections": {}}
        data.setdefault("envs", {})
        data.setdefault("detections", {})
        return data
    except Exception:
        return {"envs": {}, "detections": {}}


def save_state(state_path: Path, state: dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(state_path)


def fetch_highlights_json(data_url: str, *, timeout: float = 15.0) -> dict[str, Any]:
    bust = int(time.time() * 1000)
    sep = "&" if "?" in data_url else "?"
    url = f"{data_url}{sep}_={bust}"
    headers = {
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "Accept": "application/json",
    }
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.get(url, headers=headers)
        resp.raise_for_status()
        payload = resp.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("highlights"), list):
        raise ValueError(f"Unexpected payload from {data_url}")
    return payload


def extract_video_map(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for item in payload.get("highlights", []):
        if not isinstance(item, dict):
            continue
        vid = str(item.get("video_id") or item.get("id") or "").strip()
        if vid:
            result[vid] = item
    return result


def channel_display(item: dict[str, Any]) -> str:
    label = (item.get("channel_label") or item.get("channel_name") or item.get("channel") or "").strip()
    if label:
        return label
    source = str(item.get("source") or "").lower()
    if "spotv" in source:
        return "SPOTV"
    if "coupang" in source:
        return "쿠팡플레이"
    if "official" in source or "atleti" in source:
        return "공식 채널"
    return "YouTube"


def build_report_caption(
    target: EnvTarget,
    new_items: list[dict[str, Any]],
    detected_at: datetime,
    detections: dict[str, Any],
    *,
    last_checked_at: str | None = None,
) -> str:
    """Build a Telegram HTML caption with timestamps, YouTube lag, and DEV vs PROD comparison."""
    lines: list[str] = [
        f"{target.badge} <b>[{html.escape(target.label)}] 신규 영상 라이브 반영</b>",
        f"⚙️ 동기화: {html.escape(target.engine)} · 신규 <b>{len(new_items)}건</b>",
        f"🌐 라이브 감지 시각: <b>{format_kst(detected_at)}</b>",
    ]
    if last_checked_at:
        lc_dt = parse_iso_utc(last_checked_at)
        if lc_dt:
            lines.append(f"🕒 앱 Last Update: {format_kst_time(lc_dt)}")

    lines.append("")
    comparison_lines: list[str] = []

    for idx, item in enumerate(new_items[:4], start=1):
        vid = str(item.get("video_id") or item.get("id") or "")
        title = str(item.get("title") or "(제목 없음)").strip()
        if len(title) > 58:
            title = title[:55].rstrip() + "..."
        ch = channel_display(item)
        pub_dt = parse_iso_utc(item.get("published_at"))
        lag_sec = (detected_at - pub_dt).total_seconds() if pub_dt else None

        prefix = f"{idx}. " if len(new_items) > 1 else "🎬 "
        lines.append(f"{prefix}<b>{html.escape(title)}</b> ({html.escape(ch)})")
        lines.append(
            f"   • 유튜브 게시: {format_kst(pub_dt)}"
        )
        if lag_sec is not None:
            lines.append(f"   • 유튜브 대비 지연: <b>{format_duration(lag_sec)}</b>")

        rec = detections.get(vid, {})
        dev_info = rec.get("dev")
        prod_info = rec.get("prod")
        if dev_info and prod_info:
            dev_dt = parse_iso_utc(dev_info.get("detected_at"))
            prod_dt = parse_iso_utc(prod_info.get("detected_at"))
            if dev_dt and prod_dt:
                delta_sec = (prod_dt - dev_dt).total_seconds()
                dev_lag = (dev_dt - pub_dt).total_seconds() if pub_dt else None
                prod_lag = (prod_dt - pub_dt).total_seconds() if pub_dt else None
                if delta_sec > 1:
                    verdict = f"🏆 개발계(OCI)가 <b>{format_duration(delta_sec)}</b> 더 빠름!"
                elif delta_sec < -1:
                    verdict = f"🏆 운영계(GH Actions)가 <b>{format_duration(-delta_sec)}</b> 더 빠름!"
                else:
                    verdict = "🤝 개발계 · 운영계 거의 동시 반영"
                short_title = title[:30].rstrip() + ("..." if len(title) > 30 else "")
                comparison_lines.append(
                    f"• {html.escape(short_title)}\n"
                    f"  🟢 개발계: {format_kst_time(dev_dt)}"
                    + (f" (+{format_duration(dev_lag)})" if dev_lag is not None else "")
                    + f"\n  🔴 운영계: {format_kst_time(prod_dt)}"
                    + (f" (+{format_duration(prod_lag)})" if prod_lag is not None else "")
                    + f"\n  {verdict}"
                )

    if len(new_items) > 4:
        lines.append(f"… 외 {len(new_items) - 4}건")

    if comparison_lines:
        lines.append("")
        lines.append("📊 <b>개발계 vs 운영계 속도 비교</b>")
        lines.extend(comparison_lines[:2])

    caption = "\n".join(lines).strip()
    if len(caption) > TELEGRAM_CAPTION_LIMIT:
        caption = caption[: TELEGRAM_CAPTION_LIMIT - 20].rstrip() + "\n…(생략)"
    return caption


def capture_live_screenshot(
    page_url: str,
    out_path: Path,
    *,
    width: int = 390,
    height: int = 844,
    timeout_ms: int = 25000,
) -> Path:
    """Capture a mobile-viewport screenshot of the live web app via Playwright Chromium."""
    from playwright.sync_api import sync_playwright

    out_path.parent.mkdir(parents=True, exist_ok=True)
    bust = int(time.time() * 1000)
    sep = "&" if "?" in page_url else "?"
    url = f"{page_url}{sep}_snap={bust}"

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
        )
        try:
            context = browser.new_context(
                viewport={"width": width, "height": height},
                device_scale_factor=2,
                locale="ko-KR",
                timezone_id="Asia/Seoul",
                service_workers="block",
            )
            page = context.new_page()
            page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            try:
                page.wait_for_selector("#feed .card, #feed .match-section", timeout=10000)
            except Exception:
                pass
            # Wait for visible thumbnail images to finish loading
            try:
                page.evaluate(
                    """async () => {
                        const imgs = Array.from(document.querySelectorAll('#feed img')).slice(0, 6);
                        await Promise.all(imgs.map(img => {
                            if (img.complete && img.naturalWidth > 0) return Promise.resolve();
                            return new Promise(res => {
                                img.addEventListener('load', res, { once: true });
                                img.addEventListener('error', res, { once: true });
                                setTimeout(res, 5000);
                            });
                        }));
                        if (document.fonts && document.fonts.ready) {
                            await Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 3000))]);
                        }
                    }"""
                )
            except Exception:
                pass
            page.wait_for_timeout(400)
            page.screenshot(path=str(out_path), full_page=False)
            context.close()
        finally:
            browser.close()
    return out_path


def send_telegram_photo(
    bot_token: str,
    chat_id: str,
    photo_path: Path | None,
    caption: str,
    *,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Send screenshot + HTML caption via Telegram Bot API (falls back to text if no photo)."""
    base = f"https://api.telegram.org/bot{bot_token}"
    with httpx.Client(timeout=timeout) as client:
        if photo_path and photo_path.exists():
            with photo_path.open("rb") as fh:
                resp = client.post(
                    f"{base}/sendPhoto",
                    data={
                        "chat_id": chat_id,
                        "caption": caption,
                        "parse_mode": "HTML",
                    },
                    files={"photo": (photo_path.name, fh, "image/png")},
                )
        else:
            resp = client.post(
                f"{base}/sendMessage",
                data={
                    "chat_id": chat_id,
                    "text": caption,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": "true",
                },
            )
        resp.raise_for_status()
        return resp.json()


def has_completed_comparison(state: dict[str, Any]) -> bool:
    """Return True once at least one newly detected video has been seen on both DEV and PROD."""
    detections = state.get("detections")
    if not isinstance(detections, dict):
        return False
    return any(
        isinstance(rec, dict) and bool(rec.get("dev")) and bool(rec.get("prod"))
        for rec in detections.values()
    )


def poll_once(
    targets: tuple[EnvTarget, ...],
    state: dict[str, Any],
    *,
    screenshot_dir: Path,
    bot_token: str = "",
    chat_id: str = "",
    fetch_fn: Callable[[str], dict[str, Any]] = fetch_highlights_json,
    capture_fn: Callable[[str, Path], Path] = capture_live_screenshot,
    notify_fn: Callable[[str, str, Path | None, str], dict[str, Any]] = send_telegram_photo,
    now_fn: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    dry_run: bool = False,
    one_shot: bool = False,
) -> list[dict[str, Any]]:
    """Run one poll cycle across all target environments and report any newly live videos."""
    if one_shot and state.get("completed"):
        return []

    events: list[dict[str, Any]] = []
    envs_state = state.setdefault("envs", {})
    detections = state.setdefault("detections", {})

    for target in targets:
        try:
            payload = fetch_fn(target.data_url)
        except Exception as exc:
            _log(f"WARN fetch failed for {target.key}: {exc!r}")
            continue

        video_map = extract_video_map(payload)
        if not video_map:
            _log(f"WARN empty highlights list for {target.key}; skipping baseline update")
            continue

        meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
        last_checked_at = meta.get("last_checked_at")

        env_rec = envs_state.get(target.key)
        if not env_rec or not env_rec.get("seen_ids"):
            envs_state[target.key] = {
                "seen_ids": sorted(video_map.keys()),
                "last_checked_at": last_checked_at,
                "baseline_at": now_fn().strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            _log(f"Initialized baseline for {target.key}: {len(video_map)} videos")
            continue

        seen = set(env_rec["seen_ids"])
        new_ids = [vid for vid in video_map if vid not in seen]
        env_rec["last_checked_at"] = last_checked_at

        if not new_ids:
            continue

        detected_at = now_fn()
        detected_iso = detected_at.strftime("%Y-%m-%dT%H:%M:%SZ")
        new_items = [video_map[vid] for vid in new_ids]
        # Sort newest published first
        new_items.sort(key=lambda x: str(x.get("published_at") or ""), reverse=True)

        ts_slug = detected_at.astimezone(KST).strftime("%Y%m%d_%H%M%S")
        first_vid = str(new_items[0].get("video_id") or new_items[0].get("id") or "video")
        shot_path = screenshot_dir / f"{ts_slug}_{target.key}_{first_vid}.png"

        saved_shot: Path | None = None
        try:
            saved_shot = capture_fn(target.page_url, shot_path)
            _log(f"Captured screenshot for {target.key}: {saved_shot}")
        except Exception as exc:
            _log(f"ERROR screenshot capture failed for {target.key}: {exc!r}")

        for item in new_items:
            vid = str(item.get("video_id") or item.get("id") or "")
            rec = detections.setdefault(
                vid,
                {
                    "title": item.get("title"),
                    "channel": channel_display(item),
                    "published_at": item.get("published_at"),
                },
            )
            rec[target.key] = {
                "detected_at": detected_iso,
                "last_checked_at": last_checked_at,
                "screenshot": str(saved_shot) if saved_shot else None,
            }

        completed_now = one_shot and has_completed_comparison(state)
        caption = build_report_caption(
            target,
            new_items,
            detected_at,
            detections,
            last_checked_at=last_checked_at,
        )
        if completed_now:
            footer = "\n\n✅ 1회 속도 비교 보고 완료 — 자동 감시를 종료합니다."
            if len(caption) + len(footer) <= TELEGRAM_CAPTION_LIMIT:
                caption = caption + footer
            state["completed"] = True
            state["completed_at"] = detected_iso

        # Update seen_ids so we never duplicate alerts even if Telegram fails once
        env_rec["seen_ids"] = sorted(seen.union(video_map.keys()))

        sent = False
        if not dry_run and bot_token and chat_id:
            try:
                notify_fn(bot_token, chat_id, saved_shot, caption)
                sent = True
                _log(f"Reported {len(new_items)} new video(s) on {target.key} via Telegram")
            except Exception as exc:
                _log(f"ERROR Telegram notify failed for {target.key}: {exc!r}")
        else:
            _log(f"[dry-run/no-telegram] {target.key} detected {len(new_items)} new video(s)")

        events.append(
            {
                "env": target.key,
                "video_ids": new_ids,
                "detected_at": detected_iso,
                "screenshot": str(saved_shot) if saved_shot else None,
                "caption": caption,
                "sent": sent,
            }
        )

        if completed_now:
            _log("One-shot DEV vs PROD comparison completed; marking watcher finished.")
            break

    return events


def run_test_snapshot(
    targets: tuple[EnvTarget, ...],
    *,
    screenshot_dir: Path,
    bot_token: str = "",
    chat_id: str = "",
    send_telegram: bool = False,
) -> list[dict[str, Any]]:
    """Capture current live screenshots of dev & prod to verify rendering and Telegram reporting."""
    results: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    ts_slug = now.astimezone(KST).strftime("%Y%m%d_%H%M%S")

    for target in targets:
        payload = fetch_highlights_json(target.data_url)
        meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
        highlights = payload.get("highlights", [])
        latest = highlights[0] if highlights else {}
        shot_path = screenshot_dir / f"test_{ts_slug}_{target.key}.png"
        capture_live_screenshot(target.page_url, shot_path)

        lc_dt = parse_iso_utc(meta.get("last_checked_at"))
        latest_title = str(latest.get("title") or "-")[:52]
        caption = (
            f"{target.badge} <b>[감시 테스트 · {html.escape(target.label)}]</b>\n"
            f"⚙️ 동기화: {html.escape(target.engine)}\n"
            f"📸 촬영 시각: <b>{format_kst(now)}</b>\n"
            f"🕒 앱 Last Update: {format_kst(lc_dt)}\n"
            f"🎬 최신 영상 ({len(highlights)}건 중 1위): {html.escape(latest_title)}\n\n"
            f"✅ 신규 영상이 라이브 반영되는 즉시 이 형식으로 스크린샷과 시각 비교를 자동 보고합니다."
        )
        sent = False
        if send_telegram and bot_token and chat_id:
            send_telegram_photo(bot_token, chat_id, shot_path, caption)
            sent = True
        results.append(
            {
                "env": target.key,
                "screenshot": str(shot_path),
                "sent": sent,
                "last_checked_at": meta.get("last_checked_at"),
                "count": len(highlights),
            }
        )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Watch DEV & PROD highlights and report screenshots/timestamps.")
    parser.add_argument("--once", action="store_true", help="Run a single poll cycle and exit.")
    parser.add_argument("--dry-run", action="store_true", help="Do not send Telegram notifications.")
    parser.add_argument("--test-snapshot", action="store_true", help="Capture live dev & prod snapshots now.")
    parser.add_argument("--send-telegram", action="store_true", help="Send test snapshots to Telegram.")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--one-shot",
        dest="one_shot",
        action="store_true",
        default=None,
        help="Stop automatically after completing one DEV vs PROD comparison (default).",
    )
    mode_group.add_argument(
        "--continuous",
        dest="one_shot",
        action="store_false",
        help="Keep watching every match continuously.",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=int(os.environ.get("WATCHER_POLL_INTERVAL_SEC", DEFAULT_POLL_INTERVAL_SEC)),
        help="Polling interval in seconds (default: 20).",
    )
    parser.add_argument(
        "--state-file",
        default=os.environ.get("WATCHER_STATE_FILE", "/tmp/atleti_speed_watcher_state.json"),
        help="Path to persistent JSON state file.",
    )
    parser.add_argument(
        "--screenshot-dir",
        default=os.environ.get("WATCHER_SCREENSHOT_DIR", "/tmp/atleti_speed_screenshots"),
        help="Directory to save captured PNG screenshots.",
    )
    parser.add_argument(
        "--heartbeat-file",
        default=os.environ.get("WATCHER_HEARTBEAT_FILE", "/tmp/speed_watcher_heartbeat"),
        help="Path to watcher heartbeat JSON.",
    )
    args = parser.parse_args(argv)

    env_one_shot = os.environ.get("WATCHER_ONE_SHOT", "1").strip().lower() not in ("0", "false", "no")
    one_shot = env_one_shot if args.one_shot is None else bool(args.one_shot)

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    state_path = Path(args.state_file)
    screenshot_dir = Path(args.screenshot_dir)
    heartbeat_path = Path(args.heartbeat_file)

    if args.test_snapshot:
        res = run_test_snapshot(
            DEFAULT_TARGETS,
            screenshot_dir=screenshot_dir,
            bot_token=bot_token,
            chat_id=chat_id,
            send_telegram=args.send_telegram,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    initial_state = load_state(state_path)
    if one_shot and initial_state.get("completed"):
        _log("One-shot comparison already completed earlier; exiting cleanly.")
        return 0

    _log(
        f"Starting upload speed watcher (interval={args.interval}s, one_shot={one_shot}, "
        f"state={state_path}, screenshots={screenshot_dir}, telegram={'on' if (bot_token and chat_id) else 'off'})"
    )

    while not _STOP:
        state = load_state(state_path)
        events = poll_once(
            DEFAULT_TARGETS,
            state,
            screenshot_dir=screenshot_dir,
            bot_token=bot_token,
            chat_id=chat_id,
            dry_run=args.dry_run,
            one_shot=one_shot,
        )
        save_state(state_path, state)
        try:
            heartbeat_path.write_text(
                json.dumps(
                    {
                        "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "intervalSec": args.interval,
                        "oneShot": one_shot,
                        "completed": bool(state.get("completed")),
                        "devCount": len(state.get("envs", {}).get("dev", {}).get("seen_ids", [])),
                        "prodCount": len(state.get("envs", {}).get("prod", {}).get("seen_ids", [])),
                        "trackedDetections": len(state.get("detections", {})),
                        "lastEvents": len(events),
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except Exception:
            pass

        if args.once or _STOP or (one_shot and state.get("completed")):
            break

        for _ in range(max(1, args.interval)):
            if _STOP:
                break
            time.sleep(1)

    _log("Upload speed watcher stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

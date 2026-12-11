"""Adaptive real-time highlight sync worker for OCI VM (Docker / ARM64 & x86_64).

Polls YouTube RSS + ESPN official match data + YouTube Data API v3 on an
adaptive schedule:
  * Fast mode (default 120s): kickoff + 1.5h .. kickoff + 8h (post-match golden window)
  * Follow-up mode (default 300s): kickoff + 8h .. kickoff + 30h (catches late official uploads)
  * Idle mode (default 900s): non-match days

When new highlights or metadata updates appear, commits & pushes to configured
branches (default: main, dev) using safe GIT_ASKPASS authentication (never
embedding tokens in git URLs or logs), and immediately dispatches spoiler-free
per-match Web Push notifications for main.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Optional

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fetcher import MultiRssFeedSource, parse_published  # noqa: E402
from matches import ESPN_SCHEDULE_URL, MatchRecord, fetch_espn_matches  # noqa: E402
from send_push import notify_new_highlights  # noqa: E402
from sync import run_sync  # noqa: E402

KST = timezone(timedelta(hours=9))
ESPN_FIXTURES_URL = f"{ESPN_SCHEDULE_URL}?fixture=true"
DEFAULT_REPO_URL = "https://github.com/Ambidextrous82/atletico-highlights.git"
DEFAULT_HEARTBEAT_PATH = Path("/tmp/worker_heartbeat")


@dataclass(frozen=True)
class PollDecision:
    mode: str  # "fast" | "followup" | "idle"
    interval_sec: int
    reason: str


def load_cached_kickoffs(data_path: Path) -> list[datetime]:
    """Read upcoming and recent match kickoffs cached inside docs/data/highlights.json."""
    if not data_path.exists():
        return []
    try:
        data = json.loads(data_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    raw_dates: list[str] = []
    meta = data.get("meta") or {}
    for ts in meta.get("upcoming_kickoffs") or []:
        if isinstance(ts, str):
            raw_dates.append(ts)
    for h in data.get("highlights") or []:
        ko = h.get("kickoff_at")
        if isinstance(ko, str):
            raw_dates.append(ko)
    out: list[datetime] = []
    for raw in raw_dates:
        try:
            out.append(parse_published(raw))
        except Exception:
            continue
    return sorted(set(out))


def fetch_fixture_kickoffs(
    *,
    completed_matches: Optional[Iterable[MatchRecord]] = None,
    cached_data_path: Optional[Path] = None,
    timeout: float = 8.0,
) -> list[datetime]:
    """Return kickoff datetimes (UTC) from live ESPN fixtures plus local highlights.json cache."""
    kickoffs: list[datetime] = []
    if cached_data_path is not None:
        kickoffs.extend(load_cached_kickoffs(cached_data_path))
    if completed_matches is not None:
        kickoffs.extend(m.kickoff_at for m in completed_matches)
    else:
        kickoffs.extend(m.kickoff_at for m in fetch_espn_matches(timeout=timeout))

    try:
        resp = httpx.get(
            ESPN_FIXTURES_URL,
            timeout=timeout,
            follow_redirects=True,
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        for ev in resp.json().get("events") or []:
            raw = ev.get("date")
            if raw:
                try:
                    kickoffs.append(parse_published(raw))
                except Exception:
                    continue
    except Exception:
        pass

    return sorted(set(kickoffs))


def compute_poll_decision(
    now: datetime,
    kickoffs: Iterable[datetime],
    *,
    fast_sec: int = 120,
    followup_sec: int = 300,
    idle_sec: int = 900,
) -> PollDecision:
    """Choose polling cadence based on Atletico's match schedule relative to ``now``."""
    now_utc = now.astimezone(timezone.utc)
    fast_start = timedelta(hours=1, minutes=30)
    fast_end = timedelta(hours=8)
    followup_end = timedelta(hours=30)

    in_followup: Optional[timedelta] = None
    next_kickoff: Optional[timedelta] = None

    for ko in kickoffs:
        ko_utc = ko.astimezone(timezone.utc)
        delta = now_utc - ko_utc
        if fast_start <= delta <= fast_end:
            mins = int(delta.total_seconds() // 60)
            return PollDecision(
                mode="fast",
                interval_sec=fast_sec,
                reason=f"post-match golden window (+{mins}m after kickoff)",
            )
        if fast_end < delta <= followup_end:
            if in_followup is None or delta < in_followup:
                in_followup = delta
        if delta < timedelta(0):
            until = -delta
            if next_kickoff is None or until < next_kickoff:
                next_kickoff = until

    if in_followup is not None:
        hrs = in_followup.total_seconds() / 3600.0
        return PollDecision(
            mode="followup",
            interval_sec=followup_sec,
            reason=f"post-match follow-up window (+{hrs:.1f}h after kickoff)",
        )

    if next_kickoff is not None and next_kickoff <= timedelta(minutes=30):
        return PollDecision(
            mode="followup",
            interval_sec=min(followup_sec, idle_sec),
            reason=f"kickoff approaching in {int(next_kickoff.total_seconds() // 60)}m",
        )

    if next_kickoff is not None:
        hrs = next_kickoff.total_seconds() / 3600.0
        return PollDecision(
            mode="idle",
            interval_sec=idle_sec,
            reason=f"idle (next kickoff in {hrs:.1f}h)",
        )

    return PollDecision(mode="idle", interval_sec=idle_sec, reason="idle (no nearby fixtures)")


def parse_branches(raw: str) -> list[str]:
    branches = [b.strip() for b in (raw or "").split(",") if b.strip()]
    return branches or ["main", "dev"]


def _log(msg: str) -> None:
    ts = datetime.now(timezone.utc).astimezone(KST).strftime("%Y-%m-%d %H:%M:%S KST")
    print(f"[{ts}] {msg}", flush=True)


def _write_heartbeat(path: Path, info: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(info, ensure_ascii=False) + "\n", encoding="utf-8")
    except Exception:
        pass


def _create_askpass_script() -> Path:
    fd, raw_path = tempfile.mkstemp(prefix="git-askpass-", suffix=".sh")
    p = Path(raw_path)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(
            "#!/bin/sh\n"
            "case \"$1\" in\n"
            "  *Username*|*username*) echo \"x-access-token\" ;;\n"
            "  *) printf '%s' \"$GITHUB_TOKEN\" ;;\n"
            "esac\n"
        )
    os.chmod(p, stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
    return p


def _git(repo_dir: Path, args: list[str], *, env: dict[str, str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo_dir),
        env=env,
        text=True,
        capture_output=True,
        check=check,
    )


def ensure_repo_ready(repo_dir: Path, repo_url: str, env: dict[str, str]) -> None:
    if not (repo_dir / ".git").exists():
        repo_dir.parent.mkdir(parents=True, exist_ok=True)
        _log(f"Cloning {repo_url} into {repo_dir}")
        subprocess.run(["git", "clone", repo_url, str(repo_dir)], env=env, check=True)
    _git(repo_dir, ["config", "user.name", os.environ.get("GIT_AUTHOR_NAME", "atleti-realtime-worker")], env=env)
    _git(
        repo_dir,
        ["config", "user.email", os.environ.get("GIT_AUTHOR_EMAIL", "worker@atletico-highlights.pages.dev")],
        env=env,
    )
    _git(repo_dir, ["config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*"], env=env)


def sync_branch_once(
    repo_dir: Path,
    branch: str,
    *,
    env: dict[str, str],
    official_matches: list[MatchRecord],
    dry_run: bool = False,
) -> tuple[bool, list[dict]]:
    """Sync one branch in ``repo_dir``. Returns (pushed, enriched_added_items)."""
    _git(repo_dir, ["fetch", "origin", branch], env=env)
    _git(repo_dir, ["checkout", "-B", branch, f"origin/{branch}"], env=env)

    data_path = repo_dir / "docs" / "data" / "highlights.json"
    result = run_sync(MultiRssFeedSource(), data_path, official_matches=official_matches)
    added_ids = {h["video_id"] for h in result["added"]}
    enriched_added = [h for h in result["data"]["highlights"] if h["video_id"] in added_ids]

    status = _git(repo_dir, ["status", "--porcelain", "docs/data/highlights.json"], env=env).stdout.strip()
    if not status:
        return False, enriched_added

    if dry_run:
        _log(f"[dry-run] branch={branch} would commit & push (added={len(enriched_added)})")
        _git(repo_dir, ["checkout", "--", "docs/data/highlights.json"], env=env)
        return False, enriched_added

    _git(repo_dir, ["add", "docs/data/highlights.json"], env=env)
    _git(repo_dir, ["commit", "-m", "chore: update highlights (realtime worker)"], env=env)
    _git(repo_dir, ["pull", "--rebase", "--autostash", "origin", branch], env=env)
    _git(repo_dir, ["push", "origin", f"HEAD:{branch}"], env=env)
    _log(f"Pushed branch={branch} (added={len(enriched_added)}, total={len(result['data']['highlights'])})")
    return True, enriched_added


def run_cycle(
    repo_dir: Path,
    repo_url: str,
    branches: list[str],
    *,
    env: dict[str, str],
    dry_run: bool = False,
    fast_sec: int = 120,
    followup_sec: int = 300,
    idle_sec: int = 900,
    heartbeat_path: Path = DEFAULT_HEARTBEAT_PATH,
) -> PollDecision:
    ensure_repo_ready(repo_dir, repo_url, env)
    official_matches = fetch_espn_matches()

    main_added: list[dict] = []
    main_pushed = False
    for branch in branches:
        try:
            pushed, added = sync_branch_once(
                repo_dir,
                branch,
                env=env,
                official_matches=official_matches,
                dry_run=dry_run,
            )
            if branch == "main":
                main_pushed = pushed
                main_added = added
        except Exception as exc:
            _log(f"ERROR syncing branch={branch}: {exc!r}")

    kickoffs = fetch_fixture_kickoffs(
        completed_matches=official_matches,
        cached_data_path=repo_dir / "docs" / "data" / "highlights.json",
    )

    if main_pushed and main_added and not dry_run:
        vapid_private = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
        dispatch_secret = os.environ.get("PUSH_DISPATCH_SECRET", "").strip()
        base_url = os.environ.get("PUSH_BASE_URL", "https://atletico-highlights.pages.dev").strip()
        if vapid_private and dispatch_secret:
            try:
                stats = notify_new_highlights(
                    main_added,
                    env_name="prod",
                    base_url=base_url,
                    dispatch_secret=dispatch_secret,
                    vapid_private_key=vapid_private,
                )
                _log(
                    f"Web Push dispatched: matches={stats['matches_notified']} "
                    f"sent={stats['messages_sent']} pruned={stats['pruned']}"
                )
            except Exception as exc:
                _log(f"ERROR dispatching Web Push: {exc!r}")
        else:
            _log("Web Push skipped: VAPID_PRIVATE_KEY or PUSH_DISPATCH_SECRET not set.")

    now = datetime.now(timezone.utc)
    decision = compute_poll_decision(
        now,
        kickoffs,
        fast_sec=fast_sec,
        followup_sec=followup_sec,
        idle_sec=idle_sec,
    )
    _write_heartbeat(
        heartbeat_path,
        {
            "updatedAt": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "mode": decision.mode,
            "intervalSec": decision.interval_sec,
            "reason": decision.reason,
            "matchesFetched": len(official_matches),
        },
    )
    _log(f"Cycle complete -> next poll in {decision.interval_sec}s ({decision.mode}: {decision.reason})")
    return decision


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Atleti Highlights OCI real-time sync worker")
    parser.add_argument("--repo-dir", type=Path, default=Path(os.environ.get("WORKER_REPO_DIR", "/data/repo")))
    parser.add_argument("--repo-url", default=os.environ.get("REPO_URL", DEFAULT_REPO_URL))
    parser.add_argument("--branches", default=os.environ.get("SYNC_BRANCHES", "main,dev"))
    parser.add_argument("--fast-interval", type=int, default=int(os.environ.get("FAST_INTERVAL_SEC", "120")))
    parser.add_argument("--followup-interval", type=int, default=int(os.environ.get("FOLLOWUP_INTERVAL_SEC", "300")))
    parser.add_argument("--idle-interval", type=int, default=int(os.environ.get("IDLE_INTERVAL_SEC", "900")))
    parser.add_argument("--once", action="store_true", help="Run a single sync cycle and exit")
    parser.add_argument("--dry-run", action="store_true", help="Fetch and check without committing/pushing")
    args = parser.parse_args(argv)

    uses_ssh = args.repo_url.startswith(("git@", "ssh://")) or bool(os.environ.get("GIT_SSH_COMMAND", "").strip())
    if not args.dry_run and not uses_ssh and not os.environ.get("GITHUB_TOKEN", "").strip():
        _log("ERROR: GITHUB_TOKEN (or SSH deploy key via GIT_SSH_COMMAND / git@ URL) is required when not using --dry-run.")
        return 2

    branches = parse_branches(args.branches)
    askpass = None if uses_ssh else _create_askpass_script()
    git_env = dict(os.environ)
    if askpass is not None:
        git_env["GIT_ASKPASS"] = str(askpass)
    git_env["GIT_TERMINAL_PROMPT"] = "0"

    stopping = False

    def _handle_signal(signum, _frame):
        nonlocal stopping
        _log(f"Received signal {signum}; shutting down cleanly...")
        stopping = True

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    try:
        _log(
            f"Worker starting (branches={branches}, fast={args.fast_interval}s, "
            f"followup={args.followup_interval}s, idle={args.idle_interval}s, dry_run={args.dry_run})"
        )
        while not stopping:
            try:
                decision = run_cycle(
                    args.repo_dir,
                    args.repo_url,
                    branches,
                    env=git_env,
                    dry_run=args.dry_run,
                    fast_sec=args.fast_interval,
                    followup_sec=args.followup_interval,
                    idle_sec=args.idle_interval,
                )
                sleep_sec = decision.interval_sec
            except Exception as exc:
                _log(f"Cycle failed unexpectedly: {exc!r}; retrying in 60s")
                sleep_sec = 60

            if args.once or stopping:
                break
            for _ in range(sleep_sec):
                if stopping:
                    break
                time.sleep(1)
    finally:
        if askpass is not None:
            try:
                askpass.unlink(missing_ok=True)
            except Exception:
                pass

    _log("Worker stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

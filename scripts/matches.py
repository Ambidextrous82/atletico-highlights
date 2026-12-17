"""Authoritative Atletico de Madrid match data & highlight enrichment (ESPN Soccer API).

Fetches completed Atletico de Madrid fixtures across all competitions (LaLiga,
UCL, Europa League, Copa del Rey, Supercopa, Club World Cup, Friendly) from
ESPN's public Opta-backed JSON schedule endpoint (no API key required) and links
highlight videos to their official full-time score and competition badge.

Penalty shootout scores are intentionally excluded; only regular/extra-time
home-away scores (e.g. ``1-1``) are stored in ``score_badge``.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional

import httpx

from fetcher import parse_published
from filter import extract_competition

ATLETI_ESPN_TEAM_ID = "1068"
ESPN_SCHEDULE_URL = (
    f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/{ATLETI_ESPN_TEAM_ID}/schedule"
)

# Minimum/maximum upload delay after kickoff for a highlight video to belong to a match.
MIN_AFTER_KICKOFF = timedelta(hours=1)
MAX_AFTER_KICKOFF = timedelta(hours=72)

_LEAGUE_SLUG_MAP = {
    "esp.1": "LaLiga",
    "uefa.champions": "UCL",
    "uefa.europa": "Europa League",
    "esp.copa_del_rey": "Copa del Rey",
    "esp.super_cup": "Supercopa",
    "fifa.cwc": "Club World Cup",
    "club.friendly": "Friendly",
}

# Common Korean/English opponent aliases for tie-breaking when two matches fall within 72h.
_OPPONENT_ALIASES: dict[str, tuple[str, ...]] = {
    "real madrid": ("real madrid", "레알 마드리드", "레알마드리드"),
    "barcelona": ("barcelona", "barca", "바르셀로나", "바르샤"),
    "real betis": ("betis", "베티스", "레알 베티스"),
    "sevilla": ("sevilla", "세비야"),
    "valencia": ("valencia", "발렌시아"),
    "villarreal": ("villarreal", "비야레알"),
    "athletic club": ("athletic", "bilbao", "아틀레틱", "빌바오"),
    "real sociedad": ("sociedad", "소시에다드"),
    "getafe": ("getafe", "헤타페"),
    "elche": ("elche", "엘체"),
    "girona": ("girona", "지로나"),
    "celta vigo": ("celta", "셀타", "셀타 비고"),
    "espanyol": ("espanyol", "에스파뇰"),
    "mallorca": ("mallorca", "마요르카"),
    "osasuna": ("osasuna", "오사수나"),
    "rayo vallecano": ("rayo", "vallecano", "라요", "바예카노"),
    "alaves": ("alaves", "알라베스"),
    "las palmas": ("las palmas", "라스팔마스", "라스 팔마스"),
    "leganes": ("leganes", "레가네스"),
    "valladolid": ("valladolid", "바야돌리드"),
    "levante": ("levante", "레반테"),
    "deportivo": ("deportivo", "데포르티보"),
    "malaga": ("malaga", "말라가"),
    "arosa": ("arosa", "아로사"),
    "psv eindhoven": ("psv", "eindhoven", "아인트호벤", "에인트호번"),
    "bayern munich": ("bayern", "바이에른", "뮌헨"),
    "viking fk": ("viking", "바이킹"),
    "vfb stuttgart": ("stuttgart", "슈투트가르트"),
    "manchester united": ("manchester united", "man utd", "맨유", "맨체스터 유나이티드"),
    "manchester city": ("manchester city", "man city", "맨시티", "맨체스터 시티"),
    "liverpool": ("liverpool", "리버풀"),
    "arsenal": ("arsenal", "아스널", "아스날"),
    "chelsea": ("chelsea", "첼시"),
    "inter milan": ("inter", "인테르", "인터 밀란"),
    "ac milan": ("milan", "밀란"),
    "juventus": ("juventus", "유벤투스"),
    "napoli": ("napoli", "나폴리"),
    "paris saint-germain": ("psg", "paris", "파리", "생제르맹"),
    "borussia dortmund": ("dortmund", "도르트문트"),
    "bayer leverkusen": ("leverkusen", "레버쿠젠"),
    "rb leipzig": ("leipzig", "라이프치히"),
    "benfica": ("benfica", "벤피카"),
    "porto": ("porto", "포르투"),
    "sporting cp": ("sporting", "스포르팅"),
    "feyenoord": ("feyenoord", "페예노르트"),
    "ajax": ("ajax", "아약스"),
    "celtic": ("celtic", "셀틱"),
    "lille": ("lille", "릴"),
    "sparta prague": ("sparta", "prague", "프라하"),
    "slovan bratislava": ("slovan", "bratislava", "브라티슬라바"),
    "salzburg": ("salzburg", "잘츠부르크"),
}

_TEAM_KO_NAMES: dict[str, str] = {
    "atletico madrid": "아틀레티코 마드리드",
    "atletico de madrid": "아틀레티코 마드리드",
    "real madrid": "레알 마드리드",
    "barcelona": "바르셀로나",
    "fc barcelona": "바르셀로나",
    "real betis": "레알 베티스",
    "sevilla": "세비야",
    "valencia": "발렌시아",
    "villarreal": "비야레알",
    "athletic club": "아틀레틱 빌바오",
    "athletic bilbao": "아틀레틱 빌바오",
    "real sociedad": "레알 소시에다드",
    "getafe": "헤타페",
    "elche": "엘체",
    "girona": "지로나",
    "celta vigo": "셀타 비고",
    "espanyol": "에스파뇰",
    "mallorca": "마요르카",
    "osasuna": "오사수나",
    "rayo vallecano": "라요 바예카노",
    "alaves": "알라베스",
    "deportivo alaves": "알라베스",
    "las palmas": "라스 팔마스",
    "leganes": "레가네스",
    "valladolid": "레알 바야돌리드",
    "real valladolid": "레알 바야돌리드",
    "levante": "레반테",
    "deportivo": "데포르티보",
    "deportivo la coruna": "데포르티보",
    "malaga": "말라가",
    "real oviedo": "레알 오비에도",
    "oviedo": "오비에도",
    "almeria": "알메리아",
    "granada": "그라나다",
    "cadiz": "카디스",
    "eibar": "에이바르",
    "real zaragoza": "사라고사",
    "sporting gijon": "스포르팅 히혼",
    "tenerife": "테네리페",
    "racing santander": "라싱 산탄데르",
    "huesca": "우에스카",
    "mirandes": "미란데스",
    "burgos": "부르고스",
    "cordoba": "코르도바",
    "albacete": "알바세테",
    "castellon": "카스테욘",
    "arosa": "아로사",
    "arosa sc": "아로사",
    "psv eindhoven": "PSV 에인트호번",
    "bayern munich": "바이에른 뮌헨",
    "fc bayern munich": "바이에른 뮌헨",
    "viking fk": "바이킹",
    "viking": "바이킹",
    "vfb stuttgart": "슈투트가르트",
    "borussia dortmund": "도르트문트",
    "bayer leverkusen": "레버쿠젠",
    "rb leipzig": "라이프치히",
    "eintracht frankfurt": "프랑크푸르트",
    "manchester united": "맨체스터 유나이티드",
    "manchester city": "맨체스터 시티",
    "liverpool": "리버풀",
    "arsenal": "아스널",
    "chelsea": "첼시",
    "tottenham hotspur": "토트넘",
    "aston villa": "아스톤 빌라",
    "newcastle united": "뉴캐슬",
    "paris saint-germain": "파리 생제르맹",
    "marseille": "마르세유",
    "olympique marseille": "마르세유",
    "as monaco": "모나코",
    "lille": "릴",
    "lyon": "리옹",
    "inter milan": "인테르",
    "internazionale": "인테르",
    "ac milan": "AC 밀란",
    "juventus": "유벤투스",
    "napoli": "나폴리",
    "atalanta": "아탈란타",
    "as roma": "AS 로마",
    "lazio": "라치오",
    "benfica": "벤피카",
    "fc porto": "포르투",
    "porto": "포르투",
    "sporting cp": "스포르팅",
    "ajax": "아약스",
    "feyenoord": "페예노르트",
    "celtic": "셀틱",
    "rangers": "레인저스",
    "club brugge": "클뤼프 브뤼허",
    "sparta prague": "스파르타 프라하",
    "slovan bratislava": "슬로반 브라티슬라바",
    "fc salzburg": "잘츠부르크",
    "red bull salzburg": "잘츠부르크",
    "shakhtar donetsk": "샤흐타르 도네츠크",
    "dinamo zagreb": "디나모 자그레브",
    "galatasaray": "갈라타사라이",
    "fenerbahce": "페네르바체",
    "olympiacos": "올림피아코스",
}

_STOP_TOKENS = {
    "fc",
    "cf",
    "cd",
    "ud",
    "rcd",
    "rc",
    "ca",
    "sc",
    "ac",
    "as",
    "fk",
    "sv",
    "rb",
    "vfb",
    "real",
    "club",
    "deportivo",
    "de",
    "la",
    "el",
    "the",
    "atletico",
    "madrid",
}


@dataclass(frozen=True)
class MatchRecord:
    match_id: str
    kickoff_at: datetime
    competition: Optional[str]
    home_team: str
    away_team: str
    home_short: str
    away_short: str
    home_abbr: str
    away_abbr: str
    score_badge: str  # Regular/extra-time home-away score only (no penalty shootout)
    home_team_id: str = ""
    away_team_id: str = ""


def _strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", _strip_accents(text).lower()).strip()


def _is_atleti(name: str, team_id: str = "") -> bool:
    tid = str(team_id or "").strip()
    if tid:
        return tid == ATLETI_ESPN_TEAM_ID
    n = _norm(name)
    return (
        "atletico madrid" in n
        or "atletico de madrid" in n
        or n in ("atletico", "atm")
    )


def map_espn_competition(slug: str, name: str = "") -> Optional[str]:
    s = (slug or "").strip().lower()
    if s in _LEAGUE_SLUG_MAP:
        return _LEAGUE_SLUG_MAP[s]
    return extract_competition(name) or (name.strip() or None)


def _parse_int_score(raw: Any) -> Optional[int]:
    if isinstance(raw, dict):
        val = raw.get("displayValue") if raw.get("displayValue") is not None else raw.get("value")
    else:
        val = raw
    if val is None or val == "":
        return None
    try:
        n = int(float(str(val).strip()))
        return n if 0 <= n <= 30 else None
    except (ValueError, TypeError):
        return None


def parse_espn_schedule(payload: dict[str, Any]) -> list[MatchRecord]:
    """Parse completed Atletico matches from ESPN schedule JSON."""
    records: list[MatchRecord] = []
    for event in payload.get("events") or []:
        comps = event.get("competitions") or []
        if not comps:
            continue
        comp = comps[0]
        status_type = (comp.get("status") or {}).get("type") or {}
        if not status_type.get("completed"):
            continue

        competitors = comp.get("competitors") or []
        home = next((c for c in competitors if c.get("homeAway") == "home"), None)
        away = next((c for c in competitors if c.get("homeAway") == "away"), None)
        if not home or not away:
            continue

        home_score = _parse_int_score(home.get("score"))
        away_score = _parse_int_score(away.get("score"))
        if home_score is None or away_score is None:
            continue

        raw_date = event.get("date") or comp.get("date")
        if not raw_date:
            continue
        try:
            kickoff_at = parse_published(raw_date)
        except Exception:
            continue

        league = event.get("league") or payload.get("league") or {}
        competition = map_espn_competition(
            str(league.get("slug") or ""),
            str(league.get("name") or ""),
        )
        home_t = home.get("team") or {}
        away_t = away.get("team") or {}
        event_id = str(event.get("id") or comp.get("id") or "").strip()

        records.append(
            MatchRecord(
                match_id=f"espn:{event_id}" if event_id else f"espn:{kickoff_at.strftime('%Y%m%d%H%M')}",
                kickoff_at=kickoff_at,
                competition=competition,
                home_team=str(home_t.get("displayName") or ""),
                away_team=str(away_t.get("displayName") or ""),
                home_short=str(home_t.get("shortDisplayName") or ""),
                away_short=str(away_t.get("shortDisplayName") or ""),
                home_abbr=str(home_t.get("abbreviation") or ""),
                away_abbr=str(away_t.get("abbreviation") or ""),
                score_badge=f"{home_score}-{away_score}",
                home_team_id=str(home_t.get("id") or home.get("id") or ""),
                away_team_id=str(away_t.get("id") or away.get("id") or ""),
            )
        )

    records.sort(key=lambda r: r.kickoff_at, reverse=True)
    return records


def fetch_espn_matches(
    url: str = ESPN_SCHEDULE_URL,
    timeout: float = 8.0,
) -> list[MatchRecord]:
    """Fetch completed official matches from ESPN. Returns [] on network/API failure."""
    try:
        resp = httpx.get(
            url,
            timeout=timeout,
            follow_redirects=True,
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        return parse_espn_schedule(resp.json())
    except Exception:
        return []


def fetch_espn_upcoming_kickoffs(
    url: str = f"{ESPN_SCHEDULE_URL}?fixture=true",
    timeout: float = 8.0,
    limit: int = 10,
) -> list[str]:
    """Fetch upcoming Atletico kickoff ISO-8601 UTC timestamps from ESPN."""
    try:
        resp = httpx.get(
            url,
            timeout=timeout,
            follow_redirects=True,
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        kickoffs: list[datetime] = []
        for ev in resp.json().get("events") or []:
            raw = ev.get("date")
            if not raw:
                continue
            try:
                kickoffs.append(parse_published(raw))
            except Exception:
                continue
        kickoffs.sort()
        return [dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") for dt in kickoffs[:limit]]
    except Exception:
        return []


def _opponent_tokens(match: MatchRecord) -> set[str]:
    if match.home_team_id == ATLETI_ESPN_TEAM_ID:
        names = (match.away_team, match.away_short, match.away_abbr)
    elif match.away_team_id == ATLETI_ESPN_TEAM_ID:
        names = (match.home_team, match.home_short, match.home_abbr)
    elif _is_atleti(match.home_team, match.home_team_id):
        names = (match.away_team, match.away_short, match.away_abbr)
    else:
        names = (match.home_team, match.home_short, match.home_abbr)

    tokens: set[str] = set()
    joined_norm = " ".join(_norm(n) for n in names if n)
    for canonical, aliases in _OPPONENT_ALIASES.items():
        if canonical in joined_norm or any(a in joined_norm for a in aliases if a.isascii()):
            for a in aliases:
                tokens.add(_norm(a))

    for n in names:
        nn = _norm(n)
        if not nn:
            continue
        if len(nn) >= 3:
            tokens.add(nn)
        for part in re.findall(r"[a-z0-9가-힣]+", nn):
            if len(part) >= 3 and part not in _STOP_TOKENS:
                tokens.add(part)
    return tokens


def _title_matches_opponent(title: str, match: MatchRecord) -> bool:
    norm_title = _norm(title)
    if not norm_title:
        return False
    for tok in _opponent_tokens(match):
        if tok.isascii() and len(tok) <= 4:
            if re.search(rf"\b{re.escape(tok)}\b", norm_title):
                return True
        elif tok in norm_title:
            return True
    return False


MAX_OPPONENT_AFTER_KICKOFF = timedelta(days=5)
FALLBACK_TIME_ONLY_WINDOW = timedelta(hours=36)


def match_highlight_to_official(
    highlight: dict[str, Any],
    matches: Iterable[MatchRecord],
) -> Optional[MatchRecord]:
    """Find the single official completed match corresponding to a highlight video."""
    pub_raw = highlight.get("published_at")
    if not pub_raw:
        return None
    try:
        published_at = parse_published(pub_raw)
    except Exception:
        return None

    title = str(highlight.get("title") or "")
    title_comp = extract_competition(title)

    opp_candidates: list[tuple[timedelta, MatchRecord]] = []
    time_candidates: list[tuple[timedelta, MatchRecord]] = []
    for m in matches:
        delta = published_at - m.kickoff_at
        if delta < MIN_AFTER_KICKOFF or delta > MAX_OPPONENT_AFTER_KICKOFF:
            continue
        if title_comp and m.competition and title_comp != m.competition:
            continue
        if _title_matches_opponent(title, m):
            opp_candidates.append((delta, m))
        elif delta <= FALLBACK_TIME_ONLY_WINDOW:
            time_candidates.append((delta, m))

    if opp_candidates:
        opp_candidates.sort(key=lambda c: c[0])
        return opp_candidates[0][1]

    # Fallback when opponent name is not recognized (e.g. obscure Korean transliteration):
    # safe only if there is an unambiguous single match within 36h.
    if len(time_candidates) == 1:
        return time_candidates[0][1]
    return None


def localize_team_ko(name: str) -> str:
    """Map an ESPN English club name to its standardized Korean display name."""
    raw = str(name or "").strip()
    if not raw:
        return ""
    normed = _norm(raw)
    if normed in _TEAM_KO_NAMES:
        return _TEAM_KO_NAMES[normed]
    for key, ko in _TEAM_KO_NAMES.items():
        if key in normed:
            return ko
    return raw


def enrich_from_official_matches(
    highlights: list[dict[str, Any]],
    matches: Iterable[MatchRecord],
) -> bool:
    """Enrich or correct highlight score_badge and competition from official matches.

    Official ESPN match records act as the Single Source of Truth: if a video
    previously received a wrong or missing score/competition, it is updated to
    match the official record so all channels covering the same match stay 100%
    consistent.
    """
    match_list = list(matches)
    if not match_list:
        return False

    changed = False
    for h in highlights:
        m = match_highlight_to_official(h, match_list)
        if not m:
            continue

        kickoff_iso = m.kickoff_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        updates: dict[str, Any] = {
            "score_badge": m.score_badge,
            "match_id": m.match_id,
            "kickoff_at": kickoff_iso,
            "score_source": "espn",
        }
        if m.home_team and m.away_team:
            updates["match_label"] = f"{localize_team_ko(m.home_team)} vs {localize_team_ko(m.away_team)}"
        if m.competition:
            updates["competition"] = m.competition

        for k, v in updates.items():
            if h.get(k) != v:
                h[k] = v
                changed = True

    return changed

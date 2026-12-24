"""Highlight classification (PRD F-03).

Stage 1 (exclude, applied first): shorts, training, press, interviews, live,
previews. Stage 2 (include, any match): ``vs``/``vs.``, a score, ``HIGHLIGHTS``
or ``RESUMEN``. All matching is case-insensitive.

Exclusion keywords are matched on word boundaries so that e.g. ``EXPRESS`` or
``ALIVE`` do not trigger ``PRESS`` / ``LIVE``. The score pattern is limited to
1-2 digit numbers not glued to other digits, so season strings like
``2025-26`` are not mistaken for a score.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

EXCLUDE_TITLE_RE = re.compile(
    r"(?:#shorts|\bshorts\b|쇼츠|숏폼"
    r"|\b(?:training|entrenamiento|press|interview|entrevista|directo|live"
    r"|preview|previa|vlog|femenino|madrileño|legends|juvenil|youth(?:\s*league)?"
    r"|ad|ads|advert|advertising|anuncio|commercial|promo|promoci[oó]n"
    r"|spot|christmas|navidad|campaign|campa[ñn]a|trailer|tr[aá]iler|teaser)\b"
    r"|유스\s*리그"
    r"|\brueda\s+de\s+prensa\b"
    r"|\bliga\s*f\b"
    r"|\b(?:1ª|primera)\s*rfef\b)",
    re.IGNORECASE,
)
EXCLUDE_URL_RE = re.compile(r"/shorts/", re.IGNORECASE)

VS_RE = re.compile(r"\bvs\.?(?=\W|$)", re.IGNORECASE)
SEASON_RE = re.compile(r"\b\d{2,4}[-/]\d{2,4}\b")
SCORE_RE = re.compile(r"(?<!\d)([0-9]|1[0-2])\s*-\s*([0-9]|1[0-2])(?!\d)")
KEYWORD_RE = re.compile(r"\b(?:highlights|resumen)\b", re.IGNORECASE)

# (regex, display label) - first match wins, so order matters.
COMPETITIONS = [
    (re.compile(r"(?:\b(?:ucl|champions\s+league)\b|챔피언스\s*리그|챔스)", re.IGNORECASE), "UCL"),
    (re.compile(r"(?:\b(?:uel|europa\s+league)\b|유로파\s*리그)", re.IGNORECASE), "Europa League"),
    (re.compile(r"(?:\bcopa\s+del\s+rey\b|코파\s*델\s*레이)", re.IGNORECASE), "Copa del Rey"),
    (re.compile(r"(?:\bsupercopa\b|수페르코파)", re.IGNORECASE), "Supercopa"),
    (re.compile(r"(?:\bla\s?liga\b|\bjornada\s*\d+\b|라리가)", re.IGNORECASE), "LaLiga"),
    (re.compile(r"\b(?:club\s+world\s+cup|mundial\s+de\s+clubes)\b", re.IGNORECASE), "Club World Cup"),
    (re.compile(r"\b(?:friendly|amistoso)\b", re.IGNORECASE), "Friendly"),
]

# Coupang Play official match highlights/player scenes always start with a bracketed
# competition tag (e.g. "[라리가] ...", "[La Liga] ..."), whereas vertical/short-form
# promo clips use pipe/bar separators without a leading bracketed competition prefix.
COUPANG_OFFICIAL_PREFIX_RE = re.compile(r"^\s*\[[^\]]+\]")
COUPANG_EXCLUDE_RE = re.compile(
    r"(?:#shorts|\bshorts\b|쇼츠|숏폼|예고|노리는|프리뷰|인터뷰|직캠"
    r"|다시\s*보시죠|명경기"
    r"|\s+[|｜l]\s*쿠팡플레이|쿠팡플레이\s*[|｜l]\s+"
    r"|라민\s*야말|Lamine\s+Yamal|레반도프스키|Lewandowski"
    r"|비니시우스|Vin[ií]cius|음바페|Mbapp[eé]|벨링엄|Bellingham|하피냐|Raphinha)",
    re.IGNORECASE,
)
COUPANG_ATLETI_RE = re.compile(r"(?:아틀레티코|AT\.?\s*마드리드|AT\.?\s*Madrid|Atl[eé]tico)", re.IGNORECASE)
COUPANG_KANGIN_RE = re.compile(r"(?:이강인|Lee\s+Kang-?in)", re.IGNORECASE)
COUPANG_HL_RE = re.compile(r"(?:\bhighlights?\b|하이라이트)", re.IGNORECASE)
COUPANG_SCENE_RE = re.compile(r"주요\s*장면", re.IGNORECASE)


@dataclass(frozen=True)
class Classification:
    is_highlight: bool
    competition: Optional[str] = None
    score_badge: Optional[str] = None


def extract_score(title: str) -> Optional[str]:
    cleaned = SEASON_RE.sub("", title or "")
    m = SCORE_RE.search(cleaned)
    return f"{m.group(1)}-{m.group(2)}" if m else None


def extract_competition(title: str) -> Optional[str]:
    for rx, label in COMPETITIONS:
        if rx.search(title or ""):
            return label
    return None


def is_highlight(title: str, url: str = "", source: str = "atletico") -> bool:
    title = title or ""
    if EXCLUDE_URL_RE.search(url or "") or EXCLUDE_TITLE_RE.search(title):
        return False
    if source in ("coupang", "spotv"):
        if COUPANG_EXCLUDE_RE.search(title):
            return False
        if source == "coupang" and not COUPANG_OFFICIAL_PREFIX_RE.search(title):
            return False
        if COUPANG_KANGIN_RE.search(title) and COUPANG_ATLETI_RE.search(title) and (COUPANG_HL_RE.search(title) or COUPANG_SCENE_RE.search(title)):
            return True
        if COUPANG_ATLETI_RE.search(title) and COUPANG_HL_RE.search(title):
            return True
        return False
    return bool(VS_RE.search(title) or extract_score(title) is not None or KEYWORD_RE.search(title))


def classify(title: str, url: str = "", source: str = "atletico") -> Classification:
    if not is_highlight(title, url, source=source):
        return Classification(False)
    return Classification(True, extract_competition(title), extract_score(title))

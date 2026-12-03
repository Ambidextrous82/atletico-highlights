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
    r"(?:#shorts"
    r"|\b(?:training|entrenamiento|press|interview|entrevista|directo|live"
    r"|preview|previa|vlog|femenino|madrileño|legends|juvenil)\b"
    r"|\brueda\s+de\s+prensa\b"
    r"|\bliga\s*f\b"
    r"|\b(?:1ª|primera)\s*rfef\b)",
    re.IGNORECASE,
)
EXCLUDE_URL_RE = re.compile(r"/shorts/", re.IGNORECASE)

VS_RE = re.compile(r"\bvs\.?(?=\W|$)", re.IGNORECASE)
SCORE_RE = re.compile(r"(?<!\d)(\d{1,2})\s*-\s*(\d{1,2})(?!\d)")
KEYWORD_RE = re.compile(r"\b(?:highlights|resumen)\b", re.IGNORECASE)

# (regex, display label) - first match wins, so order matters.
COMPETITIONS = [
    (re.compile(r"\b(?:ucl|champions\s+league)\b", re.IGNORECASE), "UCL"),
    (re.compile(r"\b(?:uel|europa\s+league)\b", re.IGNORECASE), "Europa League"),
    (re.compile(r"\bcopa\s+del\s+rey\b", re.IGNORECASE), "Copa del Rey"),
    (re.compile(r"\bsupercopa\b", re.IGNORECASE), "Supercopa"),
    (re.compile(r"\bla\s?liga\b", re.IGNORECASE), "LaLiga"),
    (re.compile(r"\b(?:club\s+world\s+cup|mundial\s+de\s+clubes)\b", re.IGNORECASE), "Club World Cup"),
    (re.compile(r"\b(?:friendly|amistoso)\b", re.IGNORECASE), "Friendly"),
]


@dataclass(frozen=True)
class Classification:
    is_highlight: bool
    competition: Optional[str] = None
    score_badge: Optional[str] = None


def extract_score(title: str) -> Optional[str]:
    m = SCORE_RE.search(title or "")
    return f"{m.group(1)}-{m.group(2)}" if m else None


def extract_competition(title: str) -> Optional[str]:
    for rx, label in COMPETITIONS:
        if rx.search(title or ""):
            return label
    return None


def is_highlight(title: str, url: str = "") -> bool:
    title = title or ""
    if EXCLUDE_URL_RE.search(url or "") or EXCLUDE_TITLE_RE.search(title):
        return False
    return bool(VS_RE.search(title) or SCORE_RE.search(title) or KEYWORD_RE.search(title))


def classify(title: str, url: str = "") -> Classification:
    if not is_highlight(title, url):
        return Classification(False)
    return Classification(True, extract_competition(title), extract_score(title))

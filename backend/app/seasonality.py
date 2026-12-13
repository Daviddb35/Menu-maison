from __future__ import annotations

import re
import unicodedata
from datetime import date

from .models import DishOut

BIMESTER_SHORT: dict[int, str] = {
    1: "Jan–Fév",
    2: "Mar–Avr",
    3: "Mai–Juin",
    4: "Juil–Août",
    5: "Sep–Oct",
    6: "Nov–Déc",
}

_BIMESTER_START_SHORT: dict[int, str] = {
    1: "Jan",
    2: "Mar",
    3: "Mai",
    4: "Juil",
    5: "Sep",
    6: "Nov",
}

_BIMESTER_END_SHORT: dict[int, str] = {
    1: "Fév",
    2: "Avr",
    3: "Juin",
    4: "Août",
    5: "Oct",
    6: "Déc",
}

VEGGIE_BIMESTERS: list[tuple[str, frozenset[int]]] = [
    ("chou de bruxelles", frozenset({5, 6, 1, 2})),
    ("choux de bruxelles", frozenset({5, 6, 1, 2})),
    ("chou-fleur", frozenset({5, 6, 1, 2})),
    ("chou fleur", frozenset({5, 6, 1, 2})),
    ("chou rouge", frozenset({5, 6, 1, 2})),
    ("chou vert", frozenset({5, 6, 1, 2})),
    ("chou blanc", frozenset({5, 6, 1, 2})),
    ("patate douce", frozenset({5, 6, 1})),
    ("patates douces", frozenset({5, 6, 1})),
    ("haricot vert", frozenset({3, 4, 5})),
    ("haricots verts", frozenset({3, 4, 5})),
    ("petit pois", frozenset({2, 3})),
    ("petits pois", frozenset({2, 3})),
    ("butternut", frozenset({5, 6, 1})),
    ("potimarron", frozenset({5, 6, 1})),
    ("potiron", frozenset({5, 6, 1})),
    ("courge", frozenset({5, 6, 1})),
    ("poireau", frozenset({5, 6, 1, 2})),
    ("poireaux", frozenset({5, 6, 1, 2})),
    ("endive", frozenset({6, 1, 2})),
    ("endives", frozenset({6, 1, 2})),
    ("chataigne", frozenset({5, 6})),
    ("chataignes", frozenset({5, 6})),
    ("marron", frozenset({5, 6})),
    ("marrons", frozenset({5, 6})),
    ("navet", frozenset({5, 6, 1, 2})),
    ("panais", frozenset({5, 6, 1, 2})),
    ("topinambour", frozenset({5, 6, 1, 2})),
    ("celeri", frozenset({5, 6, 1, 2})),
    ("rutabaga", frozenset({5, 6, 1, 2})),
    ("salsifis", frozenset({5, 6, 1, 2})),
    ("mache", frozenset({6, 1, 2})),
    ("asperge", frozenset({2, 3})),
    ("asperges", frozenset({2, 3})),
    ("radis", frozenset({2, 3, 4})),
    ("feve", frozenset({2, 3})),
    ("feves", frozenset({2, 3})),
    ("artichaut", frozenset({3, 4, 5})),
    ("artichauts", frozenset({3, 4, 5})),
    ("courgette", frozenset({3, 4, 5})),
    ("courgettes", frozenset({3, 4, 5})),
    ("aubergine", frozenset({3, 4, 5})),
    ("aubergines", frozenset({3, 4, 5})),
    ("poivron", frozenset({3, 4, 5})),
    ("poivrons", frozenset({3, 4, 5})),
    ("ratatouille", frozenset({3, 4, 5})),
    ("concombre", frozenset({3, 4, 5})),
    ("concombres", frozenset({3, 4, 5})),
    ("blette", frozenset({3, 4, 5})),
    ("blettes", frozenset({3, 4, 5})),
    ("fenouil", frozenset({3, 4, 5, 6})),
    ("mais", frozenset({4, 5})),
    ("brocoli", frozenset({3, 4, 5, 6})),
    ("brocolis", frozenset({3, 4, 5, 6})),
    ("epinard", frozenset({2, 3, 5, 6})),
    ("epinards", frozenset({2, 3, 5, 6})),
    ("chou", frozenset({5, 6, 1, 2})),
    ("choux", frozenset({5, 6, 1, 2})),
]

TOMATO_SAUCE_KEYWORDS: tuple[str, ...] = (
    "bolognaise",
    "sauce tomate",
    "pesto rosso",
    "rougail",
    "lasagne",
    "pizza",
    "chili",
    "coulis",
    "kefta",
    "bolognese",
    "concentre",
)

GENERIC_VEGGIES: set[str] = {
    "",
    "aucun",
    "legumes varies",
    "legumes",
    "salade verte",
    "salade",
    "crudites",
}


def bimester_for_date(d: date) -> int:
    """Return bimester index (1..6) for the given date."""
    return (d.month - 1) // 2 + 1


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", stripped).strip()


_COMPILED_VEGGIE_PATTERNS: list[tuple[re.Pattern[str], frozenset[int]]] = [
    (re.compile(rf"\b{re.escape(kw)}s?\b"), bimesters)
    for kw, bimesters in VEGGIE_BIMESTERS
]
_TOMATO_PATTERN = re.compile(r"\btomates?\b")


def format_bimesters_label(bimesters: frozenset[int]) -> str:
    """Format a set of bimesters (1..6) into compact French month ranges."""
    if not bimesters:
        return ""
    if len(bimesters) == 6:
        return "Toute l'année"

    # Build contiguous circular runs on 1..6
    runs: list[list[int]] = []
    for b in range(1, 7):
        if b in bimesters:
            if runs and runs[-1][-1] == b - 1:
                runs[-1].append(b)
            else:
                runs.append([b])

    # Merge wrap-around across Dec (6) -> Jan (1)
    if len(runs) > 1 and runs[0][0] == 1 and runs[-1][-1] == 6:
        merged = runs[-1] + runs[0]
        runs = [merged] + runs[1:-1]

    parts: list[str] = []
    for run in runs:
        start_b = run[0]
        end_b = run[-1]
        parts.append(f"{_BIMESTER_START_SHORT[start_b]}–{_BIMESTER_END_SHORT[end_b]}")
    return ", ".join(parts)


def _match_veggie_bimesters(text_norm: str, dish_name_norm: str) -> frozenset[int] | None:
    if not text_norm:
        return None
    for pattern, bimesters in _COMPILED_VEGGIE_PATTERNS:
        if pattern.search(text_norm):
            return bimesters
    if _TOMATO_PATTERN.search(text_norm):
        if not any(sk in dish_name_norm for sk in TOMATO_SAUCE_KEYWORDS):
            return frozenset({3, 4, 5})
    return None


def dish_seasonality_status(
    dish: DishOut, target_date: date
) -> tuple[bool, bool, str | None]:
    """
    Evaluate seasonality for a dish on target_date using 2-month periods (bimesters).
    Returns (in_season, is_specific, period_label).
    """
    mv_norm = _normalize(dish.main_veggie or "")
    name_norm = _normalize(dish.name or "")

    allowed_bimesters = _match_veggie_bimesters(mv_norm, name_norm)
    if allowed_bimesters is None and mv_norm in GENERIC_VEGGIES:
        allowed_bimesters = _match_veggie_bimesters(name_norm, name_norm)

    if allowed_bimesters is not None:
        b = bimester_for_date(target_date)
        return (
            b in allowed_bimesters,
            True,
            format_bimesters_label(allowed_bimesters),
        )

    if dish.season == "toute_saison":
        return (True, False, None)
    if dish.season == "automne_hiver":
        return (target_date.month in (10, 11, 12, 1, 2, 3), True, "Oct–Mar")
    if dish.season == "printemps_ete":
        return (target_date.month in (4, 5, 6, 7, 8, 9), True, "Avr–Sep")
    return (True, False, None)

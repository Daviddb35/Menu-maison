from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from ..database import fetch_all_dishes, get_connection, load_settings
from ..mealie import (
    MealieError,
    extract_shopping_items_from_mealie_recipe,
    get_recipe as get_mealie_recipe,
    is_mealie_configured,
    merge_mealie_and_fallback_shopping,
)
from ..models import (
    DishOut,
    DishSuggestion,
    ExportDay,
    ExportMealEntry,
    GenerateRequest,
    HistoryResponse,
    HistoryWeek,
    MealSlotOut,
    MealSlotUpdate,
    MealType,
    PlanExportResponse,
    PlanResponse,
    RerollSlotRequest,
    ResetWeekRequest,
    SavePlanRequest,
    SettingsModel,
    SwapSlotsRequest,
    WeekSummary,
)
from ..seasonality import dish_seasonality_status
from ..shopping import build_shopping_list
from ..solver import (
    compute_diversity_summary,
    generate_menu_plan,
    score_dish_candidates_for_slot,
)

router = APIRouter(prefix="/api/plans", tags=["plans"])


def _parse_date(d_str: str) -> date:
    try:
        return date.fromisoformat(d_str)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail=f"Format de date invalide (attendu AAAA-MM-JJ) : {d_str}"
        ) from exc


def _default_mode_for_slot(
    settings: SettingsModel, d: date, meal_type: MealType
) -> str:
    day_cfg = settings.default_template.get(str(d.weekday()))
    if not day_cfg:
        return "auto" if meal_type == "soir" else "vide"
    return day_cfg.midi if meal_type == "midi" else day_cfg.soir


def _fetch_slots_in_range(
    conn: sqlite3.Connection,
    start_date_str: str,
    weeks: int,
    settings: SettingsModel,
    dishes_by_id: dict[int, DishOut],
) -> list[MealSlotOut]:
    start_d = _parse_date(start_date_str)
    end_d = start_d + timedelta(days=weeks * 7 - 1)
    # Fetch 7 days prior so cross-week "Restes de..." links resolve cleanly
    prev_window_str = (start_d - timedelta(days=7)).isoformat()

    rows = conn.execute(
        """
        SELECT * FROM meal_slots
        WHERE date >= ? AND date <= ?
        """,
        (prev_window_str, end_d.isoformat()),
    ).fetchall()

    db_map: dict[tuple[str, str], sqlite3.Row] = {
        (r["date"], r["meal_type"]): r for r in rows
    }

    slots: list[MealSlotOut] = []
    # Build slots for every day in range
    for offset in range(weeks * 7):
        cur_d = start_d + timedelta(days=offset)
        cur_str = cur_d.isoformat()
        for meal_type in ("midi", "soir"):
            row = db_map.get((cur_str, meal_type))
            if row is not None:
                dish_id = row["dish_id"]
                slots.append(
                    MealSlotOut(
                        date=cur_str,
                        meal_type=meal_type,  # type: ignore[arg-type]
                        mode=row["mode"],
                        dish_id=dish_id,
                        dish=dishes_by_id.get(dish_id) if dish_id else None,
                        custom_label=row["custom_label"],
                        locked=bool(row["locked"]),
                        is_default=False,
                        restes_from_date=row["restes_from_date"],
                        restes_from_meal_type=row["restes_from_meal_type"],
                    )
                )
            else:
                def_mode = _default_mode_for_slot(settings, cur_d, meal_type)  # type: ignore[arg-type]
                slots.append(
                    MealSlotOut(
                        date=cur_str,
                        meal_type=meal_type,  # type: ignore[arg-type]
                        mode=def_mode,  # type: ignore[arg-type]
                        dish_id=None,
                        dish=None,
                        custom_label=None,
                        locked=False,
                        is_default=True,
                    )
                )

    # Resolve 'restes' dynamically from explicit source or (date - 1 day, 'soir')
    slot_lookup = {(s.date, s.meal_type): s for s in slots}
    for s in slots:
        if s.mode == "restes":
            if s.restes_from_date and s.restes_from_meal_type:
                src_d_str = s.restes_from_date
                src_meal: MealType = s.restes_from_meal_type
            else:
                src_d_str = (date.fromisoformat(s.date) - timedelta(days=1)).isoformat()
                src_meal = "soir"

            src_slot = slot_lookup.get((src_d_str, src_meal))
            inherited_id: int | None = None
            inherited_label: str | None = None
            if src_slot is not None:
                inherited_id = src_slot.dish_id
                inherited_label = src_slot.custom_label
                src_slot.has_leftover_dependents = True
            elif (src_d_str, src_meal) in db_map:
                db_src = db_map[(src_d_str, src_meal)]
                inherited_id = db_src["dish_id"]
                inherited_label = db_src["custom_label"]

            s.inherited_from_date = src_d_str
            s.inherited_from_meal_type = src_meal
            if inherited_id and inherited_id in dishes_by_id:
                s.dish_id = inherited_id
                s.dish = dishes_by_id[inherited_id]
                s.custom_label = None
            elif inherited_label:
                s.dish_id = None
                s.dish = None
                s.custom_label = inherited_label
            else:
                s.dish_id = None
                s.dish = None
                s.custom_label = None

    return slots


def _build_plan_response(
    conn: sqlite3.Connection,
    start_date_str: str,
    weeks: int,
) -> PlanResponse:
    settings = load_settings(conn)
    all_dishes = fetch_all_dishes(conn, include_inactive=True, reference_date=start_date_str)
    dishes_by_id = {d.id: d for d in all_dishes}

    slots = _fetch_slots_in_range(conn, start_date_str, weeks, settings, dishes_by_id)
    start_d = _parse_date(start_date_str)

    week_mondays = [
        (start_d + timedelta(days=w * 7)).isoformat() for w in range(weeks)
    ]
    placeholders = ",".join("?" for _ in week_mondays)
    saved_rows = conn.execute(
        f"SELECT start_date, saved_at FROM saved_weeks WHERE start_date IN ({placeholders})",
        week_mondays,
    ).fetchall()
    saved_map = {r["start_date"]: r["saved_at"] for r in saved_rows}

    weekly_summaries: list[WeekSummary] = []
    for w in range(weeks):
        w_start = start_d + timedelta(days=w * 7)
        w_end = w_start + timedelta(days=6)
        w_start_str = w_start.isoformat()
        w_slots = [
            s for s in slots if w_start_str <= s.date <= w_end.isoformat()
        ]
        weekly_summaries.append(
            WeekSummary(
                week_index=w,
                start_date=w_start_str,
                end_date=w_end.isoformat(),
                summary=compute_diversity_summary(w_slots, dishes_by_id, settings.rules),
                is_saved=w_start_str in saved_map,
                saved_at=saved_map.get(w_start_str),
            )
        )

    global_summary = compute_diversity_summary(slots, dishes_by_id, settings.rules)
    return PlanResponse(
        start_date=start_date_str,
        weeks=weeks,
        slots=slots,
        weekly_summaries=weekly_summaries,
        global_summary=global_summary,
    )


def _upsert_slot(
    conn: sqlite3.Connection,
    slot_date: str,
    meal_type: str,
    mode: str,
    dish_id: int | None,
    custom_label: str | None,
    locked: bool,
    restes_from_date: str | None = None,
    restes_from_meal_type: str | None = None,
) -> None:
    if mode != "restes":
        restes_from_date = None
        restes_from_meal_type = None
    conn.execute(
        """
        INSERT INTO meal_slots (
            date, meal_type, mode, dish_id, custom_label, locked,
            restes_from_date, restes_from_meal_type, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(date, meal_type) DO UPDATE SET
            mode = excluded.mode,
            dish_id = excluded.dish_id,
            custom_label = excluded.custom_label,
            locked = excluded.locked,
            restes_from_date = excluded.restes_from_date,
            restes_from_meal_type = excluded.restes_from_meal_type,
            updated_at = CURRENT_TIMESTAMP
        """,
        (
            slot_date,
            meal_type,
            mode,
            dish_id,
            custom_label,
            1 if locked else 0,
            restes_from_date,
            restes_from_meal_type,
        ),
    )


def _sync_dependent_restes(
    conn: sqlite3.Connection,
    src_date_str: str,
    src_meal_type: str,
    settings: SettingsModel,
) -> None:
    src_row = conn.execute(
        "SELECT dish_id, custom_label FROM meal_slots WHERE date = ? AND meal_type = ?",
        (src_date_str, src_meal_type),
    ).fetchone()
    new_dish_id = src_row["dish_id"] if src_row else None
    new_custom_label = src_row["custom_label"] if src_row else None

    # 1) Update any DB slot explicitly pointing to this source
    conn.execute(
        """
        UPDATE meal_slots
        SET dish_id = ?, custom_label = ?, updated_at = CURRENT_TIMESTAMP
        WHERE mode = 'restes' AND restes_from_date = ? AND restes_from_meal_type = ?
        """,
        (new_dish_id, new_custom_label, src_date_str, src_meal_type),
    )

    # 2) If source is 'soir', also sync default next-day midi 'restes'
    if src_meal_type == "soir":
        next_d = date.fromisoformat(src_date_str) + timedelta(days=1)
        next_str = next_d.isoformat()
        next_row = conn.execute(
            "SELECT mode, restes_from_date FROM meal_slots WHERE date = ? AND meal_type = 'midi'",
            (next_str,),
        ).fetchone()

        if (
            next_row is not None
            and next_row["mode"] == "restes"
            and next_row["restes_from_date"] is None
        ):
            conn.execute(
                "UPDATE meal_slots SET dish_id = ?, custom_label = ?, updated_at = CURRENT_TIMESTAMP WHERE date = ? AND meal_type = 'midi'",
                (new_dish_id, new_custom_label, next_str),
            )
        elif next_row is None and _default_mode_for_slot(settings, next_d, "midi") == "restes":
            _upsert_slot(
                conn, next_str, "midi", "restes", new_dish_id, new_custom_label, False
            )


@router.get("", response_model=PlanResponse)
def get_plan(
    start_date: Optional[str] = Query(default=None),
    weeks: int = Query(default=1, ge=1, le=4),
) -> PlanResponse:
    if not start_date:
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        start_date = monday.isoformat()
    else:
        _parse_date(start_date)

    with get_connection() as conn:
        return _build_plan_response(conn, start_date, weeks)


@router.post("/generate", response_model=PlanResponse)
def generate_plan(payload: GenerateRequest) -> PlanResponse:
    start_d = _parse_date(payload.start_date)
    end_d = start_d + timedelta(days=payload.weeks * 7 - 1)

    with get_connection() as conn:
        settings = load_settings(conn)

        # Apply any slot overrides sent directly by the UI before generating
        if payload.slots_override:
            for ov in payload.slots_override:
                _parse_date(ov.date)
                clean_dish_id = ov.dish_id if ov.mode in ("auto", "manuel") else None
                clean_label = ov.custom_label if ov.mode == "manuel" else None
                _upsert_slot(
                    conn,
                    ov.date,
                    ov.meal_type,
                    ov.mode,
                    clean_dish_id,
                    clean_label,
                    ov.locked,
                )

        all_dishes = fetch_all_dishes(
            conn, include_inactive=True, reference_date=payload.start_date
        )
        dishes_by_id = {d.id: d for d in all_dishes}
        active_dishes = [d for d in all_dishes if d.active]

        slots = _fetch_slots_in_range(
            conn, payload.start_date, payload.weeks, settings, dishes_by_id
        )

        # Last cooked map strictly outside [start_date, end_date]
        hist_rows = conn.execute(
            """
            SELECT dish_id, MAX(date) AS last_date
            FROM meal_slots
            WHERE dish_id IS NOT NULL AND mode != 'restes'
              AND (date < ? OR date > ?)
            GROUP BY dish_id
            """,
            (payload.start_date, end_d.isoformat()),
        ).fetchall()
        last_cooked_map: dict[int, date] = {
            int(r["dish_id"]): date.fromisoformat(r["last_date"]) for r in hist_rows
        }

        # Previous evening dish right before start_date to avoid Sunday->Monday repeat
        prev_day_str = (start_d - timedelta(days=1)).isoformat()
        prev_soir_row = conn.execute(
            """
            SELECT dish_id FROM meal_slots
            WHERE date = ? AND meal_type = 'soir' AND dish_id IS NOT NULL
            """,
            (prev_day_str,),
        ).fetchone()
        previous_slot_dish = (
            dishes_by_id.get(int(prev_soir_row["dish_id"]))
            if prev_soir_row and prev_soir_row["dish_id"]
            else None
        )

        try:
            assignments = generate_menu_plan(
                slots=slots,
                dishes=active_dishes,
                rules=settings.rules,
                last_cooked_map=last_cooked_map,
                previous_slot_dish=previous_slot_dish,
                seed=payload.seed,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        # Persist all slots for the generated period
        for s in slots:
            assigned_id = assignments.get((s.date, s.meal_type), s.dish_id)
            if s.mode == "vide":
                assigned_id = None
            _upsert_slot(
                conn,
                s.date,
                s.meal_type,
                s.mode,
                assigned_id,
                s.custom_label if s.mode in ("manuel", "restes") else None,
                s.locked,
                s.restes_from_date,
                s.restes_from_meal_type,
            )

        # Also sync the Monday after end_date if it's in restes mode
        _sync_dependent_restes(conn, end_d.isoformat(), "soir", settings)

        return _build_plan_response(conn, payload.start_date, payload.weeks)


@router.put("/slot", response_model=MealSlotOut)
def update_slot(payload: MealSlotUpdate) -> MealSlotOut:
    d = _parse_date(payload.date)
    with get_connection() as conn:
        settings = load_settings(conn)
        existing = conn.execute(
            "SELECT * FROM meal_slots WHERE date = ? AND meal_type = ?",
            (payload.date, payload.meal_type),
        ).fetchone()

        locked = (
            payload.locked
            if payload.locked is not None
            else (bool(existing["locked"]) if existing else False)
        )

        dish_id = payload.dish_id
        custom_label = payload.custom_label
        restes_from_date = payload.restes_from_date
        restes_from_meal_type = payload.restes_from_meal_type

        if payload.mode == "vide":
            dish_id = None
            custom_label = None
            locked = False
            restes_from_date = None
            restes_from_meal_type = None
        elif payload.mode == "restes":
            if restes_from_date and restes_from_meal_type:
                _parse_date(restes_from_date)
                src_d_str = restes_from_date
                src_meal: MealType = restes_from_meal_type
            else:
                restes_from_date = None
                restes_from_meal_type = None
                src_d_str = (d - timedelta(days=1)).isoformat()
                src_meal = "soir"
            src_row = conn.execute(
                "SELECT dish_id, custom_label FROM meal_slots WHERE date = ? AND meal_type = ?",
                (src_d_str, src_meal),
            ).fetchone()
            dish_id = int(src_row["dish_id"]) if src_row and src_row["dish_id"] else None
            custom_label = src_row["custom_label"] if src_row and not dish_id else None
        elif payload.mode == "manuel":
            restes_from_date = None
            restes_from_meal_type = None
            if dish_id is not None:
                custom_label = None
        elif payload.mode == "auto":
            custom_label = None
            restes_from_date = None
            restes_from_meal_type = None

        if dish_id is not None:
            dish_exists = conn.execute(
                "SELECT id FROM dishes WHERE id = ?", (dish_id,)
            ).fetchone()
            if not dish_exists:
                raise HTTPException(status_code=404, detail="Plat introuvable.")

        _upsert_slot(
            conn,
            payload.date,
            payload.meal_type,
            payload.mode,
            dish_id,
            custom_label,
            locked,
            restes_from_date,
            restes_from_meal_type,
        )

        _sync_dependent_restes(conn, payload.date, payload.meal_type, settings)

        all_dishes = fetch_all_dishes(conn, include_inactive=True)
        dishes_by_id = {item.id: item for item in all_dishes}
        return MealSlotOut(
            date=payload.date,
            meal_type=payload.meal_type,
            mode=payload.mode,
            dish_id=dish_id,
            dish=dishes_by_id.get(dish_id) if dish_id else None,
            custom_label=custom_label,
            locked=locked,
            is_default=False,
            restes_from_date=restes_from_date,
            restes_from_meal_type=restes_from_meal_type,
            inherited_from_date=(
                restes_from_date
                or ((d - timedelta(days=1)).isoformat() if payload.mode == "restes" else None)
            ),
            inherited_from_meal_type=(
                restes_from_meal_type
                or ("soir" if payload.mode == "restes" else None)
            ),
        )


@router.post("/reroll-slot", response_model=PlanResponse)
def reroll_slot(payload: RerollSlotRequest) -> PlanResponse:
    target_d = _parse_date(payload.date)
    start_date = payload.start_date
    if not start_date:
        start_date = (target_d - timedelta(days=target_d.weekday())).isoformat()
    else:
        _parse_date(start_date)

    with get_connection() as conn:
        settings = load_settings(conn)
        all_dishes = fetch_all_dishes(conn, include_inactive=True, reference_date=payload.date)
        dishes_by_id = {d.id: d for d in all_dishes}
        slots = _fetch_slots_in_range(
            conn, start_date, payload.weeks, settings, dishes_by_id
        )

        current_slot = next(
            (s for s in slots if s.date == payload.date and s.meal_type == payload.meal_type),
            None,
        )
        current_dish_id = current_slot.dish_id if current_slot else None

        end_d = date.fromisoformat(start_date) + timedelta(days=payload.weeks * 7 - 1)
        hist_rows = conn.execute(
            """
            SELECT dish_id, MAX(date) AS last_date
            FROM meal_slots
            WHERE dish_id IS NOT NULL AND mode != 'restes'
              AND (date < ? OR date > ?)
            GROUP BY dish_id
            """,
            (start_date, end_d.isoformat()),
        ).fetchall()
        last_cooked_map = {
            int(r["dish_id"]): date.fromisoformat(r["last_date"]) for r in hist_rows
        }

        ranked = score_dish_candidates_for_slot(
            target_date=payload.date,
            target_meal_type=payload.meal_type,
            week_slots=slots,
            dishes=all_dishes,
            rules=settings.rules,
            last_cooked_map=last_cooked_map,
        )
        if not ranked:
            raise HTTPException(status_code=400, detail="Aucun plat actif disponible.")

        excluded = set(payload.exclude_dish_ids)
        if current_dish_id is not None:
            excluded.add(current_dish_id)

        candidates = [s for s in ranked if s.dish.id not in excluded]
        if not candidates and current_dish_id is not None:
            candidates = [s for s in ranked if s.dish.id != current_dish_id]
        if not candidates:
            candidates = ranked

        if settings.rules.seasonality_mode == "strict":
            in_season_candidates = [
                s for s in candidates if dish_seasonality_status(s.dish, target_d)[0]
            ]
            if in_season_candidates:
                candidates = in_season_candidates

        top_pool = candidates[: min(6, len(candidates))]
        chosen = random.choice(top_pool).dish

        _upsert_slot(
            conn,
            payload.date,
            payload.meal_type,
            "auto",
            chosen.id,
            None,
            False,
            None,
            None,
        )
        _sync_dependent_restes(conn, payload.date, payload.meal_type, settings)
        return _build_plan_response(conn, start_date, payload.weeks)


@router.post("/swap")
def swap_slots(payload: SwapSlotsRequest) -> dict:
    d_a = _parse_date(payload.date_a)
    d_b = _parse_date(payload.date_b)
    if payload.date_a == payload.date_b and payload.meal_type_a == payload.meal_type_b:
        return {"swapped": False}

    with get_connection() as conn:
        settings = load_settings(conn)

        def read_effective(
            d_obj: date, d_str: str, meal_type: MealType
        ) -> tuple[str, int | None, str | None, bool, str | None, str | None]:
            row = conn.execute(
                "SELECT mode, dish_id, custom_label, locked, restes_from_date, restes_from_meal_type FROM meal_slots WHERE date = ? AND meal_type = ?",
                (d_str, meal_type),
            ).fetchone()
            if row is not None:
                return (
                    row["mode"],
                    row["dish_id"],
                    row["custom_label"],
                    bool(row["locked"]),
                    row["restes_from_date"],
                    row["restes_from_meal_type"],
                )
            return _default_mode_for_slot(settings, d_obj, meal_type), None, None, False, None, None

        a_state = read_effective(d_a, payload.date_a, payload.meal_type_a)
        b_state = read_effective(d_b, payload.date_b, payload.meal_type_b)

        _upsert_slot(conn, payload.date_a, payload.meal_type_a, *b_state)
        _upsert_slot(conn, payload.date_b, payload.meal_type_b, *a_state)

        _sync_dependent_restes(conn, payload.date_a, payload.meal_type_a, settings)
        _sync_dependent_restes(conn, payload.date_b, payload.meal_type_b, settings)

    return {"swapped": True}


@router.post("/save", response_model=PlanResponse)
def save_plan(payload: SavePlanRequest) -> PlanResponse:
    start_d = _parse_date(payload.start_date)
    with get_connection() as conn:
        for w in range(payload.weeks):
            w_start = start_d + timedelta(days=w * 7)
            w_end = w_start + timedelta(days=6)
            w_start_str = w_start.isoformat()
            w_end_str = w_end.isoformat()
            has_planned = conn.execute(
                """
                SELECT 1 FROM meal_slots
                WHERE date >= ? AND date <= ?
                  AND (dish_id IS NOT NULL OR (custom_label IS NOT NULL AND TRIM(custom_label) != ''))
                LIMIT 1
                """,
                (w_start_str, w_end_str),
            ).fetchone()
            if has_planned:
                conn.execute(
                    """
                    INSERT INTO saved_weeks (start_date, saved_at)
                    VALUES (?, CURRENT_TIMESTAMP)
                    ON CONFLICT(start_date) DO UPDATE SET saved_at = CURRENT_TIMESTAMP
                    """,
                    (w_start_str,),
                )
        return _build_plan_response(conn, payload.start_date, payload.weeks)


@router.post("/reset-week", response_model=PlanResponse)
def reset_week(payload: ResetWeekRequest) -> PlanResponse:
    start_d = _parse_date(payload.start_date)
    end_d = start_d + timedelta(days=payload.weeks * 7 - 1)
    with get_connection() as conn:
        if payload.include_locked:
            conn.execute(
                """
                DELETE FROM meal_slots
                WHERE date >= ? AND date <= ?
                """,
                (payload.start_date, end_d.isoformat()),
            )
            conn.execute(
                """
                DELETE FROM saved_weeks
                WHERE start_date >= ? AND start_date <= ?
                """,
                (payload.start_date, end_d.isoformat()),
            )
        else:
            conn.execute(
                """
                DELETE FROM meal_slots
                WHERE date >= ? AND date <= ? AND locked = 0
                """,
                (payload.start_date, end_d.isoformat()),
            )
        return _build_plan_response(conn, payload.start_date, payload.weeks)


@router.get("/suggestions", response_model=list[DishSuggestion])
def get_slot_suggestions(
    date_str: str = Query(..., alias="date"),
    meal_type: MealType = Query(...),
    start_date: Optional[str] = Query(default=None),
    weeks: int = Query(default=1, ge=1, le=4),
) -> list[DishSuggestion]:
    target_d = _parse_date(date_str)
    if not start_date:
        start_date = (target_d - timedelta(days=target_d.weekday())).isoformat()
    else:
        _parse_date(start_date)

    with get_connection() as conn:
        settings = load_settings(conn)
        all_dishes = fetch_all_dishes(conn, include_inactive=True, reference_date=date_str)
        dishes_by_id = {d.id: d for d in all_dishes}
        slots = _fetch_slots_in_range(conn, start_date, weeks, settings, dishes_by_id)

        end_d = date.fromisoformat(start_date) + timedelta(days=weeks * 7 - 1)
        hist_rows = conn.execute(
            """
            SELECT dish_id, MAX(date) AS last_date
            FROM meal_slots
            WHERE dish_id IS NOT NULL AND mode != 'restes'
              AND (date < ? OR date > ?)
            GROUP BY dish_id
            """,
            (start_date, end_d.isoformat()),
        ).fetchall()
        last_cooked_map = {
            int(r["dish_id"]): date.fromisoformat(r["last_date"]) for r in hist_rows
        }

        return score_dish_candidates_for_slot(
            target_date=date_str,
            target_meal_type=meal_type,
            week_slots=slots,
            dishes=all_dishes,
            rules=settings.rules,
            last_cooked_map=last_cooked_map,
        )


@router.get("/export", response_model=PlanExportResponse)
def export_plan(
    start_date: str = Query(...),
    weeks: int = Query(default=1, ge=1, le=4),
    portions: Optional[int] = Query(default=None, ge=1, le=20),
) -> PlanExportResponse:
    parsed_start = _parse_date(start_date)
    mon_d = parsed_start - timedelta(days=parsed_start.weekday())
    mon_str = mon_d.isoformat()
    end_d = mon_d + timedelta(days=weeks * 7 - 1)
    end_str = end_d.isoformat()

    with get_connection() as conn:
        settings = load_settings(conn)
        all_dishes = fetch_all_dishes(
            conn, include_inactive=True, reference_date=mon_str
        )
        dishes_by_id = {d.id: d for d in all_dishes}
        slots = _fetch_slots_in_range(conn, mon_str, weeks, settings, dishes_by_id)

        week_mondays = [
            (mon_d + timedelta(days=w * 7)).isoformat() for w in range(weeks)
        ]
        placeholders = ",".join("?" for _ in week_mondays)
        saved_rows = conn.execute(
            f"SELECT start_date FROM saved_weeks WHERE start_date IN ({placeholders})",
            week_mondays,
        ).fetchall()
        saved_set = {r["start_date"] for r in saved_rows}

        active_mondays = []
        for w in range(weeks):
            wm = (mon_d + timedelta(days=w * 7)).isoformat()
            we = (mon_d + timedelta(days=w * 7 + 6)).isoformat()
            if any(
                wm <= s.date <= we and (s.dish_id is not None or bool(s.custom_label))
                for s in slots
            ):
                active_mondays.append(wm)
        is_saved = bool(active_mondays) and all(m in saved_set for m in active_mondays)

        base_portions = (
            portions
            if portions is not None
            else max(1, settings.household.adults + settings.household.children)
        )

        # Count leftover meals pointing to each cooked slot in [mon_str, end_str]
        leftover_counts: dict[tuple[str, str], int] = {}
        for s in slots:
            if s.mode == "restes" and s.inherited_from_date and s.inherited_from_meal_type:
                if mon_str <= s.inherited_from_date <= end_str:
                    src_k = (s.inherited_from_date, s.inherited_from_meal_type)
                    leftover_counts[src_k] = leftover_counts.get(src_k, 0) + 1

        # Also check leftover slots right after end_str (e.g. next Monday midi)
        after_rows = conn.execute(
            """
            SELECT date, meal_type, restes_from_date, restes_from_meal_type
            FROM meal_slots
            WHERE date > ? AND mode = 'restes'
              AND restes_from_date >= ? AND restes_from_date <= ?
            """,
            (end_str, mon_str, end_str),
        ).fetchall()
        for r in after_rows:
            if r["restes_from_date"] and r["restes_from_meal_type"]:
                src_k = (r["restes_from_date"], r["restes_from_meal_type"])
                leftover_counts[src_k] = leftover_counts.get(src_k, 0) + 1

        next_day = end_d + timedelta(days=1)
        next_day_str = next_day.isoformat()
        next_midi_row = conn.execute(
            "SELECT mode, restes_from_date FROM meal_slots WHERE date = ? AND meal_type = 'midi'",
            (next_day_str,),
        ).fetchone()
        if next_midi_row is not None:
            if next_midi_row["mode"] == "restes" and next_midi_row["restes_from_date"] is None:
                src_k = (end_str, "soir")
                leftover_counts[src_k] = leftover_counts.get(src_k, 0) + 1
        elif _default_mode_for_slot(settings, next_day, "midi") == "restes":
            src_k = (end_str, "soir")
            leftover_counts[src_k] = leftover_counts.get(src_k, 0) + 1

        slot_map = {(s.date, s.meal_type): s for s in slots}
        days: list[ExportDay] = []
        cooked_for_shopping: list[tuple[DishOut, int, int]] = []
        custom_notes: list[str] = []
        total_cooked = 0
        total_leftovers = 0

        for offset in range(weeks * 7):
            d_str = (mon_d + timedelta(days=offset)).isoformat()
            entries: dict[str, ExportMealEntry] = {}
            for mt in ("midi", "soir"):
                s = slot_map[(d_str, mt)]
                if s.mode == "restes":
                    title = (
                        s.dish.name
                        if s.dish
                        else (s.custom_label or "Restes")
                    )
                    if s.dish or s.custom_label:
                        total_leftovers += 1
                    entries[mt] = ExportMealEntry(
                        date=d_str,
                        meal_type=mt,  # type: ignore[arg-type]
                        mode=s.mode,
                        title=title,
                        is_leftover=True,
                        leftover_source_date=s.inherited_from_date,
                        leftover_source_meal_type=s.inherited_from_meal_type,
                        cook_multiplier=0,
                        portions=0,
                        protein_type=s.dish.protein_type if s.dish else None,
                        main_veggie=s.dish.main_veggie if s.dish else None,
                        custom_label=s.custom_label,
                    )
                elif s.dish is not None:
                    mult = 1 + leftover_counts.get((d_str, mt), 0)
                    slot_portions = base_portions * mult
                    total_cooked += 1
                    cooked_for_shopping.append((s.dish, slot_portions, mult))
                    entries[mt] = ExportMealEntry(
                        date=d_str,
                        meal_type=mt,  # type: ignore[arg-type]
                        mode=s.mode,
                        title=s.dish.name,
                        is_leftover=False,
                        cook_multiplier=mult,
                        portions=slot_portions,
                        protein_type=s.dish.protein_type,
                        main_veggie=s.dish.main_veggie,
                    )
                elif s.custom_label:
                    mult = 1 + leftover_counts.get((d_str, mt), 0)
                    slot_portions = base_portions * mult
                    total_cooked += 1
                    note_txt = (
                        f"{s.custom_label} (×{mult} restes)"
                        if mult > 1
                        else s.custom_label
                    )
                    if note_txt not in custom_notes:
                        custom_notes.append(note_txt)
                    entries[mt] = ExportMealEntry(
                        date=d_str,
                        meal_type=mt,  # type: ignore[arg-type]
                        mode=s.mode,
                        title=s.custom_label,
                        is_leftover=False,
                        cook_multiplier=mult,
                        portions=slot_portions,
                        custom_label=s.custom_label,
                    )
                else:
                    entries[mt] = ExportMealEntry(
                        date=d_str,
                        meal_type=mt,  # type: ignore[arg-type]
                        mode=s.mode,
                        title="Non planifié",
                        is_leftover=False,
                        cook_multiplier=0,
                        portions=0,
                    )
            days.append(ExportDay(date=d_str, midi=entries["midi"], soir=entries["soir"]))

        mealie_linked_count = sum(
            1 for d_item, _, _ in cooked_for_shopping if d_item.mealie_recipe_id
        )
        mealie_ingredients_used = 0
        mealie_fallback_notice: Optional[str] = None
        mealie_raw_items: list[dict] = []
        fallback_dishes: list[tuple[DishOut, int, int]] = []

        if (
            mealie_linked_count > 0
            and is_mealie_configured(settings.mealie)
            and settings.mealie.use_mealie_shopping
        ):
            recipe_cache: dict[str, dict] = {}
            mealie_error_seen = False
            for d_item, slot_portions, mult in cooked_for_shopping:
                if d_item.mealie_slug and not mealie_error_seen:
                    try:
                        if d_item.mealie_slug not in recipe_cache:
                            recipe_cache[d_item.mealie_slug] = get_mealie_recipe(
                                settings.mealie, d_item.mealie_slug
                            )
                        extracted = extract_shopping_items_from_mealie_recipe(
                            recipe_cache[d_item.mealie_slug],
                            d_item.name,
                            slot_portions,
                            mult,
                        )
                        if extracted:
                            mealie_raw_items.extend(extracted)
                            mealie_ingredients_used += 1
                            continue
                    except MealieError:
                        mealie_error_seen = True
                fallback_dishes.append((d_item, slot_portions, mult))

            if mealie_error_seen:
                mealie_fallback_notice = (
                    "Mealie est temporairement indisponible : "
                    "liste générée avec l'estimation locale de Menu Maison."
                )
        else:
            fallback_dishes = cooked_for_shopping

        fallback_categories = build_shopping_list(fallback_dishes)
        shopping_categories = merge_mealie_and_fallback_shopping(
            mealie_raw_items, fallback_categories
        )

        return PlanExportResponse(
            start_date=mon_str,
            end_date=end_str,
            weeks=weeks,
            is_saved=is_saved,
            adults=settings.household.adults,
            children=settings.household.children,
            base_portions=base_portions,
            total_cooked_meals=total_cooked,
            total_leftover_meals=total_leftovers,
            days=days,
            shopping_categories=shopping_categories,
            custom_notes=custom_notes,
            mealie_linked_count=mealie_linked_count,
            mealie_ingredients_used=mealie_ingredients_used,
            mealie_fallback_notice=mealie_fallback_notice,
        )


@router.get("/history", response_model=HistoryResponse)
def get_history(limit_weeks: int = Query(default=12, ge=1, le=52)) -> HistoryResponse:
    with get_connection() as conn:
        settings = load_settings(conn)
        all_dishes = fetch_all_dishes(conn, include_inactive=True)
        dishes_by_id = {d.id: d for d in all_dishes}

        saved_rows = conn.execute(
            """
            SELECT start_date, saved_at FROM saved_weeks
            ORDER BY start_date DESC
            LIMIT ?
            """,
            (limit_weeks,),
        ).fetchall()

        history_weeks: list[HistoryWeek] = []
        for sr in saved_rows:
            mon_str = sr["start_date"]
            mon = date.fromisoformat(mon_str)
            sun_str = (mon + timedelta(days=6)).isoformat()
            slots = _fetch_slots_in_range(conn, mon_str, 1, settings, dishes_by_id)
            planned_only = [
                s for s in slots if s.dish_id is not None or s.custom_label
            ]
            summary = compute_diversity_summary(slots, dishes_by_id, settings.rules)
            history_weeks.append(
                HistoryWeek(
                    start_date=mon_str,
                    end_date=sun_str,
                    saved_at=sr["saved_at"],
                    slots=planned_only,
                    summary=summary,
                )
            )

        active_dishes = [d for d in all_dishes if d.active]
        most_cooked = sorted(
            [d for d in active_dishes if d.times_cooked > 0],
            key=lambda d: (-d.times_cooked, d.name.lower()),
        )[:8]
        not_cooked_recently = sorted(
            active_dishes,
            key=lambda d: (
                0 if d.last_cooked_date is None else 1,
                d.last_cooked_date or "",
                d.name.lower(),
            ),
        )[:10]

        return HistoryResponse(
            weeks=history_weeks,
            most_cooked=most_cooked,
            not_cooked_recently=not_cooked_recently,
        )


@router.delete("/history/{start_date}")
def delete_history_week(
    start_date: str, clear_slots: bool = Query(default=True)
) -> dict:
    d = _parse_date(start_date)
    mon = d - timedelta(days=d.weekday())
    mon_str = mon.isoformat()
    sun_str = (mon + timedelta(days=6)).isoformat()
    with get_connection() as conn:
        conn.execute("DELETE FROM saved_weeks WHERE start_date = ?", (mon_str,))
        if clear_slots:
            conn.execute(
                "DELETE FROM meal_slots WHERE date >= ? AND date <= ?",
                (mon_str, sun_str),
            )
    return {"deleted": True, "start_date": mon_str}

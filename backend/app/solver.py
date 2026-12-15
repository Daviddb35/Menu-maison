from __future__ import annotations

import math
import random
from datetime import date, timedelta
from typing import Iterable

from ortools.sat.python import cp_model

from .models import (
    DiversitySummary,
    DishOut,
    DishSuggestion,
    MealSlotOut,
    RulesSettings,
    VALID_PROTEINS,
)
from .seasonality import dish_seasonality_status


def season_for_date(d: date) -> str:
    if d.month in (10, 11, 12, 1, 2, 3):
        return "automne_hiver"
    return "printemps_ete"


def effective_cooldown(dish: DishOut, base_cooldown: int) -> int:
    if base_cooldown <= 0:
        return 0
    if dish.frequency == "favori":
        return max(3, int(round(base_cooldown * 0.75)))
    if dish.frequency == "occasionnel":
        return int(round(base_cooldown * 1.6))
    return base_cooldown


def _cooldown_score_for_slot(
    dish: DishOut,
    slot_date: date,
    last_cooked_map: dict[int, date],
    base_cooldown: int,
) -> int:
    last_d = last_cooked_map.get(dish.id)
    if last_d is None:
        return 30  # Never cooked -> small freshness bonus
    days_ago = abs((slot_date - last_d).days)
    eff_cd = effective_cooldown(dish, base_cooldown)
    if eff_cd > 0 and days_ago < eff_cd:
        ratio = 1.0 - (days_ago / eff_cd)
        return -int(round(400 * ratio))
    if days_ago >= 21:
        return 30
    return 0


def _slot_key(d_str: str, meal_type: str) -> tuple[str, str]:
    return (d_str, meal_type)


def _restes_source_key(slot: MealSlotOut) -> tuple[str, str]:
    if slot.restes_from_date and slot.restes_from_meal_type:
        return (slot.restes_from_date, slot.restes_from_meal_type)
    prev_day = (date.fromisoformat(slot.date) - timedelta(days=1)).isoformat()
    return (prev_day, "soir")


def _allowed_proteins_set(rules: RulesSettings) -> set[str]:
    allowed = {p for p in rules.allowed_proteins if p in VALID_PROTEINS}
    return allowed if allowed else set(VALID_PROTEINS)


def _chronological_sort_key(slot: MealSlotOut) -> tuple[str, int]:
    return (slot.date, 0 if slot.meal_type == "midi" else 1)


def _solve_single_pass(
    ordered_slots: list[MealSlotOut],
    valid_dishes: list[DishOut],
    rules: RulesSettings,
    last_cooked_map: dict[int, date],
    previous_slot_dish: DishOut | None,
    seed: int | None,
    time_limit_seconds: float = 1.8,
) -> tuple[dict[tuple[str, str], int | None], bool]:
    dishes_by_id = {d.id: d for d in valid_dishes}
    slot_by_key = {_slot_key(s.date, s.meal_type): s for s in ordered_slots}

    auto_slots: list[MealSlotOut] = []
    fixed_slots: dict[tuple[str, str], DishOut] = {}

    for s in ordered_slots:
        k = _slot_key(s.date, s.meal_type)
        if s.mode == "auto" and not s.locked:
            auto_slots.append(s)
        elif s.mode in ("auto", "manuel") and s.dish_id and s.dish_id in dishes_by_id:
            fixed_slots[k] = dishes_by_id[s.dish_id]

    restes_source_keys: set[tuple[str, str]] = set()
    for s in ordered_slots:
        if s.mode == "restes":
            restes_source_keys.add(_restes_source_key(s))

    result: dict[tuple[str, str], int | None] = {}
    for s in ordered_slots:
        k = _slot_key(s.date, s.meal_type)
        if s.mode in ("auto", "manuel"):
            result[k] = s.dish_id
        else:
            result[k] = None

    if auto_slots:
        model = cp_model.CpModel()
        num_s = len(auto_slots)
        num_d = len(valid_dishes)

        auto_index_by_key = {
            _slot_key(s.date, s.meal_type): idx for idx, s in enumerate(auto_slots)
        }

        x = {
            (s_idx, d_idx): model.NewBoolVar(f"x_{s_idx}_{d_idx}")
            for s_idx in range(num_s)
            for d_idx in range(num_d)
        }

        # Hard constraint 1: Exactly one dish per unlocked auto slot
        for s_idx in range(num_s):
            model.AddExactlyOne(x[s_idx, d_idx] for d_idx in range(num_d))

        # Hard constraint 2: No duplicates across period (or bounded repeats if catalog small)
        fixed_counts: dict[int, int] = {}
        for d in fixed_slots.values():
            fixed_counts[d.id] = fixed_counts.get(d.id, 0) + 1

        total_needed = num_s + len(fixed_slots)
        max_repeats = 1 if num_d >= total_needed else math.ceil(total_needed / num_d)

        for d_idx, dish in enumerate(valid_dishes):
            already_fixed = fixed_counts.get(dish.id, 0)
            allowed_in_auto = max(0, max_repeats - already_fixed)
            if already_fixed + num_s > max_repeats:
                model.Add(
                    sum(x[s_idx, d_idx] for s_idx in range(num_s)) <= allowed_in_auto
                )

        obj_terms: list = []
        rng = random.Random(seed)
        unary_scores: list[list[int]] = [[0] * num_d for _ in range(num_s)]

        in_season_matrix: list[list[bool]] = [[True] * num_d for _ in range(num_s)]
        specific_season_matrix: list[list[bool]] = [[False] * num_d for _ in range(num_s)]
        season_mode = rules.seasonality_mode

        for s_idx, slot in enumerate(auto_slots):
            s_date = date.fromisoformat(slot.date)
            for d_idx, dish in enumerate(valid_dishes):
                in_season, is_specific, _ = dish_seasonality_status(dish, s_date)
                in_season_matrix[s_idx][d_idx] = in_season
                specific_season_matrix[s_idx][d_idx] = is_specific

        enforce_strict = False
        if season_mode == "strict":
            each_slot_has_in_season = all(
                any(in_season_matrix[s_idx][d_idx] for d_idx in range(num_d))
                for s_idx in range(num_s)
            )
            in_season_dish_indices = {
                d_idx
                for s_idx in range(num_s)
                for d_idx in range(num_d)
                if in_season_matrix[s_idx][d_idx]
            }
            total_in_season_capacity = sum(
                max(0, max_repeats - fixed_counts.get(valid_dishes[d_idx].id, 0))
                for d_idx in in_season_dish_indices
            )
            enforce_strict = each_slot_has_in_season and (
                total_in_season_capacity >= num_s
            )

        if enforce_strict:
            for s_idx in range(num_s):
                for d_idx in range(num_d):
                    if not in_season_matrix[s_idx][d_idx]:
                        model.Add(x[s_idx, d_idx] == 0)

        # Per-(slot, dish) unary scores
        for s_idx, slot in enumerate(auto_slots):
            s_date = date.fromisoformat(slot.date)
            is_weekday = s_date.weekday() < 5
            needs_leftovers = _slot_key(slot.date, slot.meal_type) in restes_source_keys

            for d_idx, dish in enumerate(valid_dishes):
                score = 0
                score += _cooldown_score_for_slot(
                    dish, s_date, last_cooked_map, rules.cooldown_days
                )
                score += 35 * dish.veggie_level
                if rules.prefer_quick_weekdays:
                    if is_weekday and slot.meal_type == "soir":
                        score += 90 if dish.is_quick else -90
                    elif not is_weekday and not dish.is_quick:
                        score += 25
                if needs_leftovers:
                    score += 220 if dish.leftover_friendly else -160

                in_season = in_season_matrix[s_idx][d_idx]
                is_specific = specific_season_matrix[s_idx][d_idx]
                if season_mode == "souple":
                    if in_season:
                        score += 65 if is_specific else 35
                    else:
                        score -= 140
                elif season_mode == "strict":
                    if enforce_strict:
                        if is_specific:
                            score += 50
                    else:
                        if in_season:
                            score += 65 if is_specific else 35
                        else:
                            score -= 400

                if dish.kid_friendly:
                    score += 20
                score += rng.randint(0, 45)

                unary_scores[s_idx][d_idx] = score
                if score != 0:
                    obj_terms.append(score * x[s_idx, d_idx])

        # Greedy feasible hint so CP-SAT immediately starts with a valid solution
        hint_counts = dict(fixed_counts)
        for s_idx in range(num_s):
            best_d_idx = None
            best_val = None
            for d_idx, dish in enumerate(valid_dishes):
                if enforce_strict and not in_season_matrix[s_idx][d_idx]:
                    continue
                if hint_counts.get(dish.id, 0) < max_repeats:
                    val = unary_scores[s_idx][d_idx]
                    if best_val is None or val > best_val:
                        best_val = val
                        best_d_idx = d_idx
            if best_d_idx is not None:
                hint_counts[valid_dishes[best_d_idx].id] = (
                    hint_counts.get(valid_dishes[best_d_idx].id, 0) + 1
                )
                model.AddHint(x[s_idx, best_d_idx], 1)

        planned_keys = [
            _slot_key(s.date, s.meal_type)
            for s in ordered_slots
            if s.mode in ("auto", "manuel")
            and (
                _slot_key(s.date, s.meal_type) in auto_index_by_key
                or _slot_key(s.date, s.meal_type) in fixed_slots
            )
        ]

        def dish_matches_attr(dish: DishOut, attr: str, value: object) -> bool:
            return getattr(dish, attr) == value

        attr_var_cache: dict[tuple[int, str, object], object] = {}

        def slot_has_attr_expr(slot_k: tuple[str, str], attr: str, value: object):
            if slot_k in auto_index_by_key:
                s_idx = auto_index_by_key[slot_k]
                cache_k = (s_idx, attr, value)
                if cache_k not in attr_var_cache:
                    matching = [
                        x[s_idx, d_idx]
                        for d_idx, dish in enumerate(valid_dishes)
                        if dish_matches_attr(dish, attr, value)
                    ]
                    if not matching:
                        attr_var_cache[cache_k] = 0
                    elif len(matching) == 1:
                        attr_var_cache[cache_k] = matching[0]
                    else:
                        v = model.NewBoolVar(f"ind_{s_idx}_{attr}_{len(attr_var_cache)}")
                        model.Add(v == sum(matching))
                        attr_var_cache[cache_k] = v
                return attr_var_cache[cache_k]
            if slot_k in fixed_slots:
                return 1 if dish_matches_attr(fixed_slots[slot_k], attr, value) else 0
            return 0

        allowed = _allowed_proteins_set(rules)
        proteins_all = [p for p in VALID_PROTEINS if p in allowed]

        # Penalty between previous week's last dish and first planned slot
        if previous_slot_dish is not None and planned_keys:
            first_k = planned_keys[0]
            if first_k in auto_index_by_key:
                s_idx = auto_index_by_key[first_k]
                for d_idx, dish in enumerate(valid_dishes):
                    pen = 0
                    if (
                        len(proteins_all) > 1
                        and dish.protein_type == previous_slot_dish.protein_type
                    ):
                        pen -= 180
                    if (
                        dish.starch_type != "aucun"
                        and dish.starch_type == previous_slot_dish.starch_type
                    ):
                        pen -= 140
                    if (
                        dish.main_veggie != "aucun"
                        and dish.main_veggie == previous_slot_dish.main_veggie
                    ):
                        pen -= 130
                    if (
                        rules.balance_richness
                        and dish.richness == "gourmand"
                        and previous_slot_dish.richness == "gourmand"
                    ):
                        pen -= 140
                    if pen != 0:
                        obj_terms.append(pen * x[s_idx, d_idx])

        starches_all = sorted(
            {d.starch_type for d in valid_dishes if d.starch_type != "aucun"}
        )
        veg_freq: dict[str, int] = {}
        for d in valid_dishes:
            if d.main_veggie != "aucun":
                veg_freq[d.main_veggie] = veg_freq.get(d.main_veggie, 0) + 1
        veggies_all = sorted(
            veg
            for veg, cnt in veg_freq.items()
            if max_repeats > 1 or cnt >= 2
        )

        for i in range(len(planned_keys) - 1):
            k1 = planned_keys[i]
            k2 = planned_keys[i + 1]
            if k1 in fixed_slots and k2 in fixed_slots:
                continue
            same_day = k1[0] == k2[0]

            prot_penalty = 220 if same_day else 180
            if len(proteins_all) > 1:
                for prot in proteins_all:
                    e1 = slot_has_attr_expr(k1, "protein_type", prot)
                    e2 = slot_has_attr_expr(k2, "protein_type", prot)
                    if isinstance(e1, int) and e1 == 0:
                        continue
                    if isinstance(e2, int) and e2 == 0:
                        continue
                    both = model.NewBoolVar(f"adj_prot_{i}_{prot}")
                    model.Add(e1 + e2 - 1 <= both)
                    obj_terms.append(-prot_penalty * both)

            for st in starches_all:
                e1 = slot_has_attr_expr(k1, "starch_type", st)
                e2 = slot_has_attr_expr(k2, "starch_type", st)
                if isinstance(e1, int) and e1 == 0:
                    continue
                if isinstance(e2, int) and e2 == 0:
                    continue
                both = model.NewBoolVar(f"adj_st_{i}_{st}")
                model.Add(e1 + e2 - 1 <= both)
                obj_terms.append(-140 * both)

            for veg_idx, veg in enumerate(veggies_all):
                e1 = slot_has_attr_expr(k1, "main_veggie", veg)
                e2 = slot_has_attr_expr(k2, "main_veggie", veg)
                if isinstance(e1, int) and e1 == 0:
                    continue
                if isinstance(e2, int) and e2 == 0:
                    continue
                both = model.NewBoolVar(f"adj_veg_{i}_{veg_idx}")
                model.Add(e1 + e2 - 1 <= both)
                obj_terms.append(-130 * both)

            if rules.balance_richness:
                e1 = slot_has_attr_expr(k1, "richness", "gourmand")
                e2 = slot_has_attr_expr(k2, "richness", "gourmand")
                if not (isinstance(e1, int) and e1 == 0) and not (
                    isinstance(e2, int) and e2 == 0
                ):
                    both = model.NewBoolVar(f"adj_rich_{i}")
                    model.Add(e1 + e2 - 1 <= both)
                    obj_terms.append(-140 * both)

        # Weekly balance rules (group slots into 7-day blocks from first date)
        if ordered_slots:
            start_d = date.fromisoformat(ordered_slots[0].date)
            end_d = date.fromisoformat(ordered_slots[-1].date)
            total_days = (end_d - start_d).days + 1
            num_weeks = max(1, math.ceil(total_days / 7))

            has_vege_dishes = any(d.protein_type == "oeufs_vege" for d in valid_dishes)

            for w in range(num_weeks):
                w_start = start_d + timedelta(days=w * 7)
                w_end = w_start + timedelta(days=6)
                w_keys = [
                    k
                    for k in planned_keys
                    if w_start.isoformat() <= k[0] <= w_end.isoformat()
                ]
                if not w_keys:
                    continue

                if "viande_rouge" in allowed:
                    red_expr = sum(
                        slot_has_attr_expr(k, "protein_type", "viande_rouge")
                        for k in w_keys
                    )
                    excess_red = model.NewIntVar(0, len(w_keys), f"ex_red_{w}")
                    model.Add(excess_red >= red_expr - rules.max_red_meat_per_week)
                    obj_terms.append(-220 * excess_red)

                if "porc" in allowed:
                    pork_expr = sum(
                        slot_has_attr_expr(k, "protein_type", "porc") for k in w_keys
                    )
                    excess_pork = model.NewIntVar(0, len(w_keys), f"ex_pork_{w}")
                    model.Add(excess_pork >= pork_expr - rules.max_pork_per_week)
                    obj_terms.append(-150 * excess_pork)

                if "oeufs_vege" in allowed and has_vege_dishes and rules.min_vege_per_week > 0:
                    target_vege = min(rules.min_vege_per_week, len(w_keys))
                    vege_expr = sum(
                        slot_has_attr_expr(k, "protein_type", "oeufs_vege")
                        for k in w_keys
                    )
                    deficit_vege = model.NewIntVar(0, target_vege, f"def_vege_{w}")
                    model.Add(deficit_vege >= target_vege - vege_expr)
                    obj_terms.append(-160 * deficit_vege)

                low_veg_expr = sum(
                    slot_has_attr_expr(k, "veggie_level", 1) for k in w_keys
                )
                excess_low_veg = model.NewIntVar(0, len(w_keys), f"ex_lowveg_{w}")
                model.Add(excess_low_veg >= low_veg_expr - 1)
                obj_terms.append(-120 * excess_low_veg)

                if rules.balance_richness:
                    gourmand_expr = sum(
                        slot_has_attr_expr(k, "richness", "gourmand") for k in w_keys
                    )
                    cap_gourmand = max(1, len(w_keys) // 3)
                    excess_gourmand = model.NewIntVar(0, len(w_keys), f"ex_gourm_{w}")
                    model.Add(excess_gourmand >= gourmand_expr - cap_gourmand)
                    obj_terms.append(-120 * excess_gourmand)

                for prot in proteins_all:
                    if not any(d.protein_type == prot for d in valid_dishes):
                        continue
                    prot_sum = sum(
                        slot_has_attr_expr(k, "protein_type", prot) for k in w_keys
                    )
                    present = model.NewBoolVar(f"w_{w}_has_{prot}")
                    model.Add(prot_sum >= present)
                    obj_terms.append(60 * present)

        maison_count = sum(1 for d in valid_dishes if d.source == "maison")
        idee_count = sum(1 for d in valid_dishes if d.source == "idee")
        if maison_count >= 5 and idee_count >= 1 and len(planned_keys) > 0:
            max_idee = math.ceil(len(planned_keys) * (rules.idea_ratio_percent / 100.0))
            idee_expr = sum(
                slot_has_attr_expr(k, "source", "idee") for k in planned_keys
            )
            excess_idee = model.NewIntVar(0, len(planned_keys), "ex_idee")
            model.Add(excess_idee >= idee_expr - max_idee)
            obj_terms.append(-90 * excess_idee)

        model.Maximize(sum(obj_terms))

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = time_limit_seconds
        solver.parameters.relative_gap_limit = 0.02
        solver.parameters.num_search_workers = 4
        status = solver.Solve(model)

        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return result, False

        for s_idx, slot in enumerate(auto_slots):
            k = _slot_key(slot.date, slot.meal_type)
            for d_idx, dish in enumerate(valid_dishes):
                if solver.Value(x[s_idx, d_idx]) == 1:
                    result[k] = dish.id
                    break

    for s in ordered_slots:
        if s.mode == "restes":
            src_k = _restes_source_key(s)
            k = _slot_key(s.date, s.meal_type)
            if src_k in result:
                result[k] = result[src_k]
            else:
                src_slot = slot_by_key.get(src_k)
                result[k] = src_slot.dish_id if src_slot else None

    return result, True


def generate_menu_plan(
    slots: list[MealSlotOut],
    dishes: list[DishOut],
    rules: RulesSettings,
    last_cooked_map: dict[int, date] | None = None,
    previous_slot_dish: DishOut | None = None,
    seed: int | None = None,
) -> dict[tuple[str, str], int | None]:
    """
    Solve the meal plan for the given slots using Google OR-Tools CP-SAT.
    Returns a mapping (date, meal_type) -> assigned dish_id (or None).
    """
    last_cooked_map = dict(last_cooked_map or {})
    allowed = _allowed_proteins_set(rules)
    valid_dishes = [
        d for d in dishes if d.active and d.protein_type in allowed
    ]
    if not valid_dishes:
        raise ValueError(
            "Aucun plat actif ne correspond aux protéines autorisées dans vos réglages."
        )

    ordered_slots = sorted(slots, key=_chronological_sort_key)
    dishes_by_id = {d.id: d for d in valid_dishes}
    slot_by_key = {_slot_key(s.date, s.meal_type): s for s in ordered_slots}

    result, solved_ok = _solve_single_pass(
        ordered_slots=ordered_slots,
        valid_dishes=valid_dishes,
        rules=rules,
        last_cooked_map=last_cooked_map,
        previous_slot_dish=previous_slot_dish,
        seed=seed,
        time_limit_seconds=1.8,
    )

    if not solved_ok and ordered_slots:
        start_d = date.fromisoformat(ordered_slots[0].date)
        end_d = date.fromisoformat(ordered_slots[-1].date)
        total_days = (end_d - start_d).days + 1
        if total_days > 7:
            num_weeks = math.ceil(total_days / 7)
            result = {}
            used_dish_ids: set[int] = {
                s.dish_id
                for s in ordered_slots
                if (s.locked or s.mode == "manuel") and s.dish_id in dishes_by_id
            }
            chunk_last_cooked = dict(last_cooked_map)
            chunk_prev_dish = previous_slot_dish

            for w in range(num_weeks):
                w_start = start_d + timedelta(days=w * 7)
                w_end = w_start + timedelta(days=6)
                w_slots = [
                    s
                    for s in ordered_slots
                    if w_start.isoformat() <= s.date <= w_end.isoformat()
                ]
                if not w_slots:
                    continue

                needed_w = sum(
                    1
                    for s in w_slots
                    if s.mode == "auto" and not s.locked
                )
                remaining_dishes = [
                    d for d in valid_dishes if d.id not in used_dish_ids
                ]
                chunk_dishes = (
                    remaining_dishes if len(remaining_dishes) >= needed_w else valid_dishes
                )
                chunk_seed = (seed + w) if seed is not None else None
                chunk_res, chunk_ok = _solve_single_pass(
                    ordered_slots=w_slots,
                    valid_dishes=chunk_dishes,
                    rules=rules,
                    last_cooked_map=chunk_last_cooked,
                    previous_slot_dish=chunk_prev_dish,
                    seed=chunk_seed,
                    time_limit_seconds=1.5,
                )
                if not chunk_ok:
                    raise RuntimeError(
                        "Impossible de générer un menu avec ces contraintes."
                    )
                result.update(chunk_res)

                for s in w_slots:
                    if s.mode in ("auto", "manuel"):
                        did = result.get(_slot_key(s.date, s.meal_type))
                        if did and did in dishes_by_id:
                            used_dish_ids.add(did)
                            chunk_last_cooked[did] = date.fromisoformat(s.date)
                            chunk_prev_dish = dishes_by_id[did]

            # Resolve all restes across the full period after all chunks
            for s in ordered_slots:
                if s.mode == "restes":
                    src_k = _restes_source_key(s)
                    k = _slot_key(s.date, s.meal_type)
                    if src_k in result:
                        result[k] = result[src_k]
                    else:
                        src_slot = slot_by_key.get(src_k)
                        result[k] = src_slot.dish_id if src_slot else None
            solved_ok = True

    if not solved_ok:
        raise RuntimeError(
            "Impossible de générer un menu avec ces contraintes."
        )

    return result


def score_dish_candidates_for_slot(
    target_date: str,
    target_meal_type: str,
    week_slots: list[MealSlotOut],
    dishes: list[DishOut],
    rules: RulesSettings,
    last_cooked_map: dict[int, date] | None = None,
) -> list[DishSuggestion]:
    """Rank active dishes for replacing a single slot, with French reasons."""
    last_cooked_map = last_cooked_map or {}
    t_date = date.fromisoformat(target_date)
    is_weekday = t_date.weekday() < 5

    allowed = _allowed_proteins_set(rules)
    dishes_by_id = {d.id: d for d in dishes if d.active and d.protein_type in allowed}

    ordered = sorted(week_slots, key=_chronological_sort_key)
    planned_non_restes = [
        s for s in ordered if s.mode in ("auto", "manuel") and s.dish_id is not None
    ]

    # Find immediate neighbors around target slot
    prev_dish: DishOut | None = None
    next_dish: DishOut | None = None
    target_tuple = (target_date, 0 if target_meal_type == "midi" else 1)

    for s in planned_non_restes:
        s_tuple = _chronological_sort_key(s)
        if s_tuple < target_tuple and s.dish_id in dishes_by_id:
            prev_dish = dishes_by_id[s.dish_id]
        elif s_tuple > target_tuple and s.dish_id in dishes_by_id and next_dish is None:
            next_dish = dishes_by_id[s.dish_id]

    # Check if any restes slot in the planning points to this target slot
    target_is_restes_source = any(
        s.mode == "restes" and _restes_source_key(s) == (target_date, target_meal_type)
        for s in ordered
    )

    # Current week dish ids and protein counts (excluding target slot)
    t_week_start = t_date - timedelta(days=t_date.weekday())
    t_week_end = t_week_start + timedelta(days=6)
    used_dish_ids_in_period: set[int] = set()
    week_red_count = 0
    week_pork_count = 0
    week_vege_count = 0

    for s in planned_non_restes:
        if s.date == target_date and s.meal_type == target_meal_type:
            continue
        if s.dish_id is not None:
            used_dish_ids_in_period.add(s.dish_id)
            if t_week_start.isoformat() <= s.date <= t_week_end.isoformat():
                d_obj = dishes_by_id.get(s.dish_id)
                if d_obj:
                    if d_obj.protein_type == "viande_rouge":
                        week_red_count += 1
                    elif d_obj.protein_type == "porc":
                        week_pork_count += 1
                    elif d_obj.protein_type == "oeufs_vege":
                        week_vege_count += 1

    suggestions: list[DishSuggestion] = []
    for dish in dishes_by_id.values():
        score = 0
        reasons: list[str] = []

        if dish.id in used_dish_ids_in_period:
            score -= 280
            reasons.append("Déjà prévu sur la période")

        cd_score = _cooldown_score_for_slot(
            dish, t_date, last_cooked_map, rules.cooldown_days
        )
        score += cd_score
        if cd_score > 0:
            reasons.append("Pas mangé récemment")
        elif cd_score < -120:
            reasons.append("Cuisiné très récemment")

        # Adjacency checks
        if prev_dish:
            if len(allowed) > 1 and dish.protein_type == prev_dish.protein_type:
                score -= 180
                reasons.append("Même catégorie de protéine que la veille")
            if dish.starch_type != "aucun" and dish.starch_type == prev_dish.starch_type:
                score -= 120
            if dish.main_veggie != "aucun" and dish.main_veggie == prev_dish.main_veggie:
                score -= 100
        if next_dish:
            if len(allowed) > 1 and dish.protein_type == next_dish.protein_type:
                score -= 160
            if dish.starch_type != "aucun" and dish.starch_type == next_dish.starch_type:
                score -= 100

        # Weekly quota checks
        if dish.protein_type == "viande_rouge" and week_red_count >= rules.max_red_meat_per_week:
            score -= 180
            reasons.append("Quota viande rouge atteint")
        if dish.protein_type == "porc" and week_pork_count >= rules.max_pork_per_week:
            score -= 130
        if dish.protein_type == "oeufs_vege" and week_vege_count < rules.min_vege_per_week:
            score += 130
            reasons.append("Apporte un repas végétarien")

        # Quick weekday / restes / season
        if rules.prefer_quick_weekdays and is_weekday and target_meal_type == "soir":
            if dish.is_quick:
                score += 80
                reasons.append("Rapide pour un soir de semaine")
            else:
                score -= 70

        if target_is_restes_source:
            if dish.leftover_friendly:
                score += 180
                reasons.append("Parfait pour les restes")
            else:
                score -= 150
                reasons.append("Peu adapté aux restes")

        in_season, is_specific, period_lbl = dish_seasonality_status(dish, t_date)
        if rules.seasonality_mode == "souple":
            if in_season:
                score += 50 if is_specific else 25
                if is_specific:
                    reasons.append("De saison")
            else:
                score -= 120
                reasons.insert(
                    0, f"Hors saison ({period_lbl})" if period_lbl else "Hors saison"
                )
        elif rules.seasonality_mode == "strict":
            if in_season:
                score += 60 if is_specific else 25
                if is_specific:
                    reasons.append("De saison")
            else:
                score -= 500
                reasons.insert(
                    0, f"Hors saison ({period_lbl})" if period_lbl else "Hors saison"
                )

        score += 30 * dish.veggie_level
        if dish.source == "maison":
            score += 25

        if not reasons and score >= 40:
            reasons.append("Idéal pour la variété")

        suggestions.append(DishSuggestion(dish=dish, score=score, reasons=reasons[:3]))

    suggestions.sort(key=lambda item: (-item.score, item.dish.name.lower()))
    return suggestions


def compute_diversity_summary(
    slots: Iterable[MealSlotOut],
    dishes_by_id: dict[int, DishOut],
    rules: RulesSettings,
) -> DiversitySummary:
    """Compute diversity metrics and gentle French tips for a set of slots."""
    planned_dishes: list[DishOut] = []
    ordered = sorted(slots, key=_chronological_sort_key)

    for s in ordered:
        # Count distinct cooked meals (exclude restes to not double-count leftovers)
        if s.mode in ("auto", "manuel") and s.dish_id and s.dish_id in dishes_by_id:
            planned_dishes.append(dishes_by_id[s.dish_id])

    protein_counts: dict[str, int] = {p: 0 for p in VALID_PROTEINS}
    starch_counts: dict[str, int] = {}
    veggies_set: list[str] = []
    veggie_levels: list[int] = []
    calories_list: list[int] = []

    consecutive_same_protein = 0
    consecutive_gourmand = 0
    prev_d: DishOut | None = None

    for d in planned_dishes:
        protein_counts[d.protein_type] = protein_counts.get(d.protein_type, 0) + 1
        if d.starch_type != "aucun":
            starch_counts[d.starch_type] = starch_counts.get(d.starch_type, 0) + 1
        if d.main_veggie and d.main_veggie != "aucun" and d.main_veggie not in veggies_set:
            veggies_set.append(d.main_veggie)
        veggie_levels.append(d.veggie_level)
        calories_list.append(d.calories_est)

        if prev_d is not None:
            if prev_d.protein_type == d.protein_type:
                consecutive_same_protein += 1
            if prev_d.richness == "gourmand" and d.richness == "gourmand":
                consecutive_gourmand += 1
        prev_d = d

    total = len(planned_dishes)
    avg_veg = round(sum(veggie_levels) / total, 2) if total else 0.0
    avg_cal = int(round(sum(calories_list) / total)) if total else 0

    warnings: list[str] = []
    score = 100

    allowed = _allowed_proteins_set(rules)

    if total > 0:
        # Check protein balance
        num_weeks_approx = max(1, math.ceil(total / 9))
        if (
            "viande_rouge" in allowed
            and protein_counts["viande_rouge"] > rules.max_red_meat_per_week * num_weeks_approx
        ):
            warnings.append(
                f"Un peu beaucoup de viande rouge ({protein_counts['viande_rouge']} repas)."
            )
            score -= 10
        if (
            "porc" in allowed
            and protein_counts["porc"] > rules.max_pork_per_week * num_weeks_approx
        ):
            warnings.append(
                f"Plusieurs plats au porc ({protein_counts['porc']} repas)."
            )
            score -= 6
        if (
            "oeufs_vege" in allowed
            and total >= 4
            and protein_counts["oeufs_vege"] < rules.min_vege_per_week
        ):
            warnings.append("Pensez à glisser un repas végétarien.")
            score -= 8
        if len(allowed) > 1 and consecutive_same_protein > 0:
            warnings.append(
                f"{consecutive_same_protein} enchaînement(s) avec la même catégorie de protéine."
            )
            score -= min(18, consecutive_same_protein * 6)
        if rules.balance_richness and consecutive_gourmand > 0:
            warnings.append("Deux plats gourmands de suite : pensez à alléger un soir.")
            score -= min(12, consecutive_gourmand * 6)
        if total >= 4 and len(veggies_set) < min(4, total):
            warnings.append("Variété de légumes un peu limitée sur la période.")
            score -= 8
        if avg_veg < 1.7:
            warnings.append("Part de légumes un peu faible : ajoutez une crudité ou soupe.")
            score -= 8

        # Bonus for protein spread
        represented_proteins = sum(1 for v in protein_counts.values() if v > 0)
        if total >= 4 and represented_proteins < min(3, len(allowed)):
            score -= 8
    else:
        score = 0

    return DiversitySummary(
        total_planned=total,
        protein_counts=protein_counts,
        unique_veggies=len(veggies_set),
        veggies_list=veggies_set,
        unique_starches=len(starch_counts),
        starch_counts=starch_counts,
        avg_veggie_level=avg_veg,
        avg_calories_est=avg_cal,
        diversity_score=max(0, min(100, score)),
        warnings=warnings,
    )

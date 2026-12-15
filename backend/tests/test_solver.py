from __future__ import annotations

from datetime import date, timedelta

from app.database import default_settings
from app.models import DishOut, MealSlotOut, VALID_PROTEINS
from app.seasonality import bimester_for_date, dish_seasonality_status
from app.seed_data import SEED_DISHES
from app.solver import (
    compute_diversity_summary,
    generate_menu_plan,
    score_dish_candidates_for_slot,
)


def _make_seed_dishes() -> list[DishOut]:
    dishes = []
    for idx, item in enumerate(SEED_DISHES, start=1):
        dishes.append(
            DishOut(
                id=idx,
                name=item["name"],
                protein_type=item["protein_type"],
                main_veggie=item["main_veggie"],
                veggie_level=item["veggie_level"],
                starch_type=item["starch_type"],
                richness=item["richness"],
                calories_est=560,
                is_quick=item["is_quick"],
                leftover_friendly=item["leftover_friendly"],
                kid_friendly=item["kid_friendly"],
                season=item["season"],
                source=item["source"],
                frequency=item["frequency"],
                notes=item.get("notes", ""),
                active=True,
            )
        )
    return dishes


def _build_default_slots(start_monday: date, weeks: int) -> list[MealSlotOut]:
    cfg = default_settings()
    slots: list[MealSlotOut] = []
    for offset in range(weeks * 7):
        d = start_monday + timedelta(days=offset)
        tpl = cfg.default_template[str(d.weekday())]
        slots.append(
            MealSlotOut(
                date=d.isoformat(),
                meal_type="midi",
                mode=tpl.midi,
                locked=False,
            )
        )
        slots.append(
            MealSlotOut(
                date=d.isoformat(),
                meal_type="soir",
                mode=tpl.soir,
                locked=False,
            )
        )
    return slots


def test_solver_fills_only_auto_and_mirrors_restes():
    dishes = _make_seed_dishes()
    rules = default_settings().rules
    monday = date(2026, 12, 14)
    slots = _build_default_slots(monday, 1)

    # Lock Wednesday soir to dish #1 and make Friday soir manual custom
    for s in slots:
        if s.date == "2026-12-16" and s.meal_type == "soir":
            s.dish_id = 1
            s.locked = True
        if s.date == "2026-12-18" and s.meal_type == "soir":
            s.mode = "manuel"
            s.dish_id = None
            s.custom_label = "Raclette avec amis"

    assignments = generate_menu_plan(slots, dishes, rules, seed=42)
    dishes_by_id = {d.id: d for d in dishes}

    # Check Wednesday soir stayed dish #1
    assert assignments[("2026-12-16", "soir")] == 1
    # Check Thursday midi (restes) copied Wednesday soir (#1)
    assert assignments[("2026-12-17", "midi")] == 1
    # Check Tuesday midi (restes) copied Monday soir
    assert assignments[("2026-12-15", "midi")] == assignments[("2026-12-14", "soir")]
    # Check Monday midi (vide) stayed None
    assert assignments[("2026-12-14", "midi")] is None
    # Check Friday soir (manuel custom) stayed None
    assert assignments[("2026-12-18", "soir")] is None

    # All assigned dishes must have valid non-fish proteins
    for assigned_id in assignments.values():
        if assigned_id is not None:
            assert dishes_by_id[assigned_id].protein_type in VALID_PROTEINS


def test_solver_four_weeks_no_duplicates_and_balanced_meats():
    dishes = _make_seed_dishes()
    rules = default_settings().rules
    monday = date(2026, 12, 14)
    slots = _build_default_slots(monday, 4)

    assignments = generate_menu_plan(slots, dishes, rules, seed=123)

    # Collect non-restes auto assigned dish IDs
    cooked_ids = [
        assignments[(s.date, s.meal_type)]
        for s in slots
        if s.mode == "auto"
    ]
    assert all(did is not None for did in cooked_ids)
    # 4 weeks * 9 auto slots = 36 slots <= 48 dishes => strictly zero duplicates!
    assert len(cooked_ids) == len(set(cooked_ids))

    # Check diversity summary for each week
    dishes_by_id = {d.id: d for d in dishes}
    for s in slots:
        s.dish_id = assignments[(s.date, s.meal_type)]
    summary = compute_diversity_summary(slots, dishes_by_id, rules)
    assert summary.protein_counts["viande_rouge"] <= rules.max_red_meat_per_week * 4
    assert summary.protein_counts["oeufs_vege"] >= rules.min_vege_per_week * 4
    assert summary.diversity_score >= 75


def test_solver_respects_recent_cooldown_and_seed_variation():
    dishes = _make_seed_dishes()
    rules = default_settings().rules
    monday = date(2026, 12, 14)
    slots = _build_default_slots(monday, 1)

    # Mark first 10 dishes as cooked yesterday
    yesterday = monday - timedelta(days=1)
    last_cooked = {i: yesterday for i in range(1, 11)}

    a1 = generate_menu_plan(slots, dishes, rules, last_cooked_map=last_cooked, seed=1)
    a2 = generate_menu_plan(slots, dishes, rules, last_cooked_map=last_cooked, seed=99)

    assigned_1 = {did for did in a1.values() if did is not None}
    # None of the recently cooked dishes should appear in a1 when 38 fresh ones exist
    assert assigned_1.isdisjoint(set(range(1, 11)))
    # Different seeds should produce different plans
    assert a1 != a2


def test_solver_four_weeks_150_dishes_fast_and_all_auto():
    import json
    import time
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    maison = json.loads((root / "menus_ocr_maison.json").read_text(encoding="utf-8"))
    idees = json.loads(
        (root / "menus_idees_personnalisees.json").read_text(encoding="utf-8")
    )
    all_raw = (
        [dict(x, source="idee") for x in SEED_DISHES]
        + [dict(x, source="maison") for x in maison]
        + [dict(x, source="idee") for x in idees]
    )
    dishes = [
        DishOut(
            id=idx,
            name=item["name"],
            protein_type=item["protein_type"],
            main_veggie=item["main_veggie"],
            veggie_level=item["veggie_level"],
            starch_type=item["starch_type"],
            richness=item["richness"],
            calories_est=560,
            is_quick=item["is_quick"],
            leftover_friendly=item["leftover_friendly"],
            kid_friendly=item["kid_friendly"],
            season=item["season"],
            source=item["source"],
            frequency=item["frequency"],
            notes=item.get("notes", ""),
            active=True,
        )
        for idx, item in enumerate(all_raw, start=1)
    ]
    assert len(dishes) >= 145

    rules = default_settings().rules
    monday = date(2026, 12, 7)

    # Case 1: default template (36 auto slots over 4 weeks)
    slots_default = _build_default_slots(monday, 4)
    t0 = time.perf_counter()
    res_default = generate_menu_plan(slots_default, dishes, rules, seed=77)
    dt_default = time.perf_counter() - t0
    assert dt_default < 3.0
    cooked_default = [
        res_default[(s.date, s.meal_type)]
        for s in slots_default
        if s.mode == "auto"
    ]
    assert len(cooked_default) == 36
    assert len(set(cooked_default)) == 36

    # Case 2: worst-case ALL 56 slots set to auto
    slots_all_auto = [
        MealSlotOut(
            date=(monday + timedelta(days=o)).isoformat(),
            meal_type=mt,
            mode="auto",
            locked=False,
        )
        for o in range(28)
        for mt in ("midi", "soir")
    ]
    t1 = time.perf_counter()
    res_all = generate_menu_plan(slots_all_auto, dishes, rules, seed=88)
    dt_all = time.perf_counter() - t1
    assert dt_all < 3.0
    cooked_all = [res_all[(s.date, s.meal_type)] for s in slots_all_auto]
    assert len(cooked_all) == 56
    assert len(set(cooked_all)) == 56

    dishes_by_id = {d.id: d for d in dishes}
    for s in slots_all_auto:
        s.dish_id = res_all[(s.date, s.meal_type)]
    summary = compute_diversity_summary(slots_all_auto, dishes_by_id, rules)
    assert summary.diversity_score >= 80


def test_bimester_seasonality_and_modes():
    import json
    import time
    from pathlib import Path

    assert bimester_for_date(date(2026, 1, 15)) == 1
    assert bimester_for_date(date(2026, 4, 10)) == 2
    assert bimester_for_date(date(2026, 6, 1)) == 3
    assert bimester_for_date(date(2026, 8, 20)) == 4
    assert bimester_for_date(date(2026, 9, 5)) == 5
    assert bimester_for_date(date(2026, 12, 11)) == 6

    def make_dish(
        did: int, name: str, main_veggie: str, season: str = "toute_saison"
    ) -> DishOut:
        return DishOut(
            id=did,
            name=name,
            protein_type="volaille",
            main_veggie=main_veggie,
            veggie_level=2,
            starch_type="aucun",
            richness="equilibre",
            calories_est=560,
            is_quick=True,
            leftover_friendly=True,
            kid_friendly=True,
            season=season,
            source="maison",
            frequency="normal",
            notes="",
            active=True,
        )

    d_butternut = make_dish(1, "Gratin de butternut", "butternut", "automne_hiver")
    d_asperges = make_dish(2, "Asperges rôties", "asperges", "toute_saison")
    d_courgettes = make_dish(3, "Poêlée de courgettes", "courgettes", "toute_saison")
    d_bolo = make_dish(4, "Spaghettis bolognaise maison", "tomates", "toute_saison")
    d_tomates_farcies = make_dish(5, "Tomates farcies & riz", "tomates", "printemps_ete")

    # Butternut: Sep-Fev (bimesters 5, 6, 1) -> in in Dec/Jan, out in Apr/Jul
    assert dish_seasonality_status(d_butternut, date(2026, 12, 10))[0] is True
    assert dish_seasonality_status(d_butternut, date(2027, 1, 20))[0] is True
    assert dish_seasonality_status(d_butternut, date(2027, 4, 10))[0] is False
    assert dish_seasonality_status(d_butternut, date(2027, 7, 15))[0] is False

    # Asperges: Mar-Juin (bimesters 2, 3) -> in in Apr, out in Dec
    assert dish_seasonality_status(d_asperges, date(2027, 4, 15))[0] is True
    assert dish_seasonality_status(d_asperges, date(2026, 12, 10))[0] is False

    # Courgettes: Mai-Oct (bimesters 3, 4, 5) -> in in Jul, out in Jan
    assert dish_seasonality_status(d_courgettes, date(2027, 7, 15))[0] is True
    assert dish_seasonality_status(d_courgettes, date(2027, 1, 15))[0] is False

    # Bolognaise maison: tomato sauce -> all year; "maison" must NOT trigger "mais"
    assert dish_seasonality_status(d_bolo, date(2026, 12, 10)) == (True, False, None)
    assert dish_seasonality_status(d_bolo, date(2027, 1, 15)) == (True, False, None)

    # Fresh tomatoes farcies -> out in Dec, in in Jul
    assert dish_seasonality_status(d_tomates_farcies, date(2026, 12, 10))[0] is False
    assert dish_seasonality_status(d_tomates_farcies, date(2027, 7, 15))[0] is True

    # Full 149-dish strict 4-week solves in December AND July
    root = Path(__file__).resolve().parents[2]
    maison = json.loads((root / "menus_ocr_maison.json").read_text(encoding="utf-8"))
    idees = json.loads(
        (root / "menus_idees_personnalisees.json").read_text(encoding="utf-8")
    )
    all_raw = (
        [dict(x, source="idee") for x in SEED_DISHES]
        + [dict(x, source="maison") for x in maison]
        + [dict(x, source="idee") for x in idees]
    )
    full_dishes = [
        DishOut(
            id=idx,
            name=item["name"],
            protein_type=item["protein_type"],
            main_veggie=item["main_veggie"],
            veggie_level=item["veggie_level"],
            starch_type=item["starch_type"],
            richness=item["richness"],
            calories_est=560,
            is_quick=item["is_quick"],
            leftover_friendly=item["leftover_friendly"],
            kid_friendly=item["kid_friendly"],
            season=item["season"],
            source=item["source"],
            frequency=item["frequency"],
            notes=item.get("notes", ""),
            active=True,
        )
        for idx, item in enumerate(all_raw, start=1)
    ]
    full_by_id = {d.id: d for d in full_dishes}

    strict_rules = default_settings().rules.model_copy(
        update={"seasonality_mode": "strict"}
    )
    for monday in (date(2026, 12, 7), date(2027, 7, 5)):
        slots = _build_default_slots(monday, 4)
        t0 = time.perf_counter()
        res = generate_menu_plan(slots, full_dishes, strict_rules, seed=55)
        assert time.perf_counter() - t0 < 3.0
        auto_slots = [s for s in slots if s.mode == "auto"]
        assigned_ids = [res[(s.date, s.meal_type)] for s in auto_slots]
        assert len(assigned_ids) == 36
        assert len(set(assigned_ids)) == 36
        for s in auto_slots:
            did = res[(s.date, s.meal_type)]
            assert did is not None
            assert dish_seasonality_status(full_by_id[did], date.fromisoformat(s.date))[0] is True

    # Graceful fallback when strict is enabled on a tiny out-of-season catalog
    summer_only = [
        make_dish(i, f"Courgettes grillées #{i}", "courgettes", "printemps_ete")
        for i in range(1, 12)
    ]
    dec_slots = _build_default_slots(date(2026, 12, 7), 1)
    fallback_res = generate_menu_plan(dec_slots, summer_only, strict_rules, seed=3)
    assert all(
        fallback_res[(s.date, s.meal_type)] is not None
        for s in dec_slots
        if s.mode == "auto"
    )

    # Mode "off" does not penalize out-of-season dishes in suggestions
    off_rules = default_settings().rules.model_copy(
        update={"seasonality_mode": "off"}
    )
    souple_rules = default_settings().rules.model_copy(
        update={"seasonality_mode": "souple"}
    )
    dec_slots = _build_default_slots(date(2026, 12, 7), 1)
    sugs_off = score_dish_candidates_for_slot(
        "2026-12-07", "soir", dec_slots, [d_courgettes], off_rules
    )
    sugs_souple = score_dish_candidates_for_slot(
        "2026-12-07", "soir", dec_slots, [d_courgettes], souple_rules
    )
    assert sugs_off[0].score > sugs_souple[0].score
    assert not any("Hors saison" in r for r in sugs_off[0].reasons)
    assert any("Hors saison" in r for r in sugs_souple[0].reasons)


def test_allowed_proteins_filtering_and_diet_modes():
    dishes = _make_seed_dishes()
    dishes_by_id = {d.id: d for d in dishes}
    slots = _build_default_slots(date(2026, 12, 7), 2)

    # 1. Sans poisson -> aucun plat poisson généré ni suggéré
    no_fish_rules = default_settings().rules.model_copy(
        update={"allowed_proteins": ["volaille", "viande_rouge", "porc", "oeufs_vege"]}
    )
    res_no_fish = generate_menu_plan(slots, dishes, no_fish_rules, seed=11)
    for did in res_no_fish.values():
        if did is not None:
            assert dishes_by_id[did].protein_type != "poisson"
    sugs_no_fish = score_dish_candidates_for_slot(
        "2026-12-07", "soir", slots, dishes, no_fish_rules
    )
    assert all(s.dish.protein_type != "poisson" for s in sugs_no_fish)

    # 2. Avec poisson (défaut) -> des plats poisson sont éligibles et comptés
    all_rules = default_settings().rules
    assert "poisson" in all_rules.allowed_proteins
    res_all = generate_menu_plan(slots, dishes, all_rules, seed=11)
    planned_slots = [
        s.model_copy(update={"dish_id": res_all[(s.date, s.meal_type)]})
        for s in slots
    ]
    summary_all = compute_diversity_summary(planned_slots, dishes_by_id, all_rules)
    assert "poisson" in summary_all.protein_counts
    assert summary_all.protein_counts["poisson"] >= 1

    # 3. Pescétarien -> uniquement poisson et végétarien
    pesc_rules = default_settings().rules.model_copy(
        update={"allowed_proteins": ["poisson", "oeufs_vege"]}
    )
    res_pesc = generate_menu_plan(
        _build_default_slots(date(2026, 12, 7), 1), dishes, pesc_rules, seed=12
    )
    for did in res_pesc.values():
        if did is not None:
            assert dishes_by_id[did].protein_type in ("poisson", "oeufs_vege")

    # 4. Végétarien strict -> uniquement oeufs_vege et pas de faux avertissement d'enchaînement
    vege_rules = default_settings().rules.model_copy(
        update={"allowed_proteins": ["oeufs_vege"]}
    )
    w1_slots = _build_default_slots(date(2026, 12, 7), 1)
    res_vege = generate_menu_plan(w1_slots, dishes, vege_rules, seed=13)
    for did in res_vege.values():
        if did is not None:
            assert dishes_by_id[did].protein_type == "oeufs_vege"
    vege_planned = [
        s.model_copy(update={"dish_id": res_vege[(s.date, s.meal_type)]})
        for s in w1_slots
    ]
    vege_summary = compute_diversity_summary(vege_planned, dishes_by_id, vege_rules)
    assert not any("enchaînement" in w for w in vege_summary.warnings)


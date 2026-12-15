from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from ..database import (
    fetch_all_dishes,
    fetch_dish_by_id,
    get_connection,
    load_settings,
    row_to_dish_out,
)
from ..mealie import (
    MealieError,
    add_mealplan_entry,
    add_recipe_to_shopping_list,
    build_mealie_recipe_url,
    create_recipe,
    get_recipe,
    infer_dish_metadata_from_mealie,
    is_mealie_configured,
    list_all_recipes,
    list_recipes,
    normalize_recipe_name,
    test_connection,
)
from ..models import (
    DishOut,
    MealieAutoLinkResponse,
    MealieExportDishesResponse,
    MealieImportRecipesRequest,
    MealieImportRecipesResponse,
    MealieRecipeSummary,
    MealieSettings,
    MealieSyncPlanRequest,
    MealieSyncPlanResponse,
    MealieSyncShoppingRequest,
    MealieSyncShoppingResponse,
    MealieTestRequest,
    MealieTestResponse,
)
from .plans import _default_mode_for_slot, _fetch_slots_in_range, _parse_date

router = APIRouter(prefix="/api/mealie", tags=["mealie"])


def _require_mealie_settings(conn) -> MealieSettings:
    settings = load_settings(conn)
    if not is_mealie_configured(settings.mealie):
        raise HTTPException(
            status_code=400,
            detail="Mealie n'est pas activé ou configuré (URL interne et token requis).",
        )
    return settings.mealie


@router.post("/test", response_model=MealieTestResponse)
def test_mealie_connection(payload: Optional[MealieTestRequest] = None) -> MealieTestResponse:
    with get_connection() as conn:
        cfg = load_settings(conn).mealie

    effective = MealieSettings(
        enabled=True,
        internal_url=(
            payload.internal_url.strip()
            if payload and payload.internal_url is not None
            else cfg.internal_url
        ),
        public_url=cfg.public_url,
        api_token=(
            payload.api_token.strip()
            if payload and payload.api_token is not None and payload.api_token.strip()
            else cfg.api_token
        ),
        shopping_list_id=cfg.shopping_list_id,
        use_mealie_shopping=cfg.use_mealie_shopping,
    )
    if not effective.internal_url.strip() or not effective.api_token.strip():
        return MealieTestResponse(
            ok=False,
            message="Veuillez renseigner l'URL interne et le token API Mealie.",
        )

    try:
        user_label, shopping_lists = test_connection(effective)
        return MealieTestResponse(
            ok=True,
            user_label=user_label,
            shopping_lists=shopping_lists,
            message=f"Connexion réussie ({user_label or 'utilisateur Mealie'}).",
        )
    except MealieError as exc:
        return MealieTestResponse(ok=False, message=str(exc))


@router.get("/recipes", response_model=list[MealieRecipeSummary])
def search_mealie_recipes(
    q: str = Query(default="", max_length=160),
    page: int = Query(default=1, ge=1, le=50),
    per_page: int = Query(default=50, ge=1, le=100),
) -> list[MealieRecipeSummary]:
    with get_connection() as conn:
        cfg = _require_mealie_settings(conn)
    try:
        items = list_recipes(cfg, q=q, page=page, per_page=per_page)
    except MealieError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    results: list[MealieRecipeSummary] = []
    for it in items:
        rid = it.get("id")
        slug = it.get("slug")
        name = it.get("name")
        if not rid or not slug or not name:
            continue
        results.append(
            MealieRecipeSummary(
                id=str(rid),
                slug=str(slug),
                name=str(name),
                has_image=bool(it.get("image")),
                mealie_url=build_mealie_recipe_url(cfg, str(slug)),
            )
        )
    return results


@router.post("/auto-link", response_model=MealieAutoLinkResponse)
def auto_link_dishes() -> MealieAutoLinkResponse:
    with get_connection() as conn:
        cfg = _require_mealie_settings(conn)
        dishes = fetch_all_dishes(conn, include_inactive=False)

    unlinked = [d for d in dishes if not d.mealie_recipe_id]
    if not unlinked:
        return MealieAutoLinkResponse(
            linked_count=0,
            total_unlinked_before=0,
            linked_dishes=[],
        )

    try:
        mealie_recipes = list_all_recipes(cfg)
    except MealieError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    by_norm: dict[str, tuple[str, str]] = {}
    for r in mealie_recipes:
        rid = r.get("id")
        slug = r.get("slug")
        name = r.get("name")
        if rid and slug and name:
            norm = normalize_recipe_name(str(name))
            if norm and norm not in by_norm:
                by_norm[norm] = (str(rid), str(slug))

    linked_names: list[str] = []
    with get_connection() as conn:
        for d in unlinked:
            match = by_norm.get(normalize_recipe_name(d.name))
            if not match:
                continue
            rid, slug = match
            conn.execute(
                "UPDATE dishes SET mealie_recipe_id = ?, mealie_slug = ? WHERE id = ?",
                (rid, slug, d.id),
            )
            linked_names.append(d.name)

    return MealieAutoLinkResponse(
        linked_count=len(linked_names),
        total_unlinked_before=len(unlinked),
        linked_dishes=linked_names,
    )


@router.post("/export-dishes", response_model=MealieExportDishesResponse)
def export_dishes_to_mealie() -> MealieExportDishesResponse:
    with get_connection() as conn:
        cfg = _require_mealie_settings(conn)
        dishes = fetch_all_dishes(conn, include_inactive=False)

    unlinked = [d for d in dishes if not d.mealie_recipe_id]
    if not unlinked:
        return MealieExportDishesResponse(
            created_count=0,
            linked_existing_count=0,
            failed_count=0,
            details=["Tous vos plats actifs sont déjà liés à Mealie."],
        )

    try:
        mealie_recipes = list_all_recipes(cfg)
    except MealieError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    existing_by_norm: dict[str, tuple[str, str]] = {}
    for r in mealie_recipes:
        rid = r.get("id")
        slug = r.get("slug")
        name = r.get("name")
        if rid and slug and name:
            existing_by_norm[normalize_recipe_name(str(name))] = (str(rid), str(slug))

    created_count = 0
    linked_existing_count = 0
    failed_count = 0
    details: list[str] = []

    with get_connection() as conn:
        for d in unlinked:
            norm = normalize_recipe_name(d.name)
            if norm in existing_by_norm:
                rid, slug = existing_by_norm[norm]
                conn.execute(
                    "UPDATE dishes SET mealie_recipe_id = ?, mealie_slug = ? WHERE id = ?",
                    (rid, slug, d.id),
                )
                linked_existing_count += 1
                continue
            try:
                rid, slug = create_recipe(cfg, d.name, notes=d.notes)
                conn.execute(
                    "UPDATE dishes SET mealie_recipe_id = ?, mealie_slug = ? WHERE id = ?",
                    (rid, slug, d.id),
                )
                existing_by_norm[norm] = (rid, slug)
                created_count += 1
            except MealieError as exc:
                failed_count += 1
                details.append(f"{d.name} : {exc}")

    return MealieExportDishesResponse(
        created_count=created_count,
        linked_existing_count=linked_existing_count,
        failed_count=failed_count,
        details=details[:20],
    )


@router.post("/import-recipes", response_model=MealieImportRecipesResponse)
def import_recipes_from_mealie(
    payload: MealieImportRecipesRequest,
) -> MealieImportRecipesResponse:
    slugs = [s.strip() for s in payload.slugs if s and s.strip()]
    if not slugs:
        return MealieImportRecipesResponse(
            created_count=0,
            linked_existing_count=0,
            skipped_count=0,
        )

    with get_connection() as conn:
        cfg = _require_mealie_settings(conn)
        existing = fetch_all_dishes(conn, include_inactive=False)

    existing_by_norm = {normalize_recipe_name(d.name): d for d in existing}
    existing_by_mealie_id = {
        d.mealie_recipe_id: d for d in existing if d.mealie_recipe_id
    }

    created_count = 0
    linked_existing_count = 0
    skipped_count = 0
    created_dishes: list[DishOut] = []

    with get_connection() as conn:
        for slug in slugs:
            try:
                detail = get_recipe(cfg, slug)
            except MealieError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc

            rid = str(detail.get("id") or "").strip()
            r_slug = str(detail.get("slug") or slug).strip()
            r_name = str(detail.get("name") or "").strip()
            if not rid or not r_name:
                skipped_count += 1
                continue

            if rid in existing_by_mealie_id:
                skipped_count += 1
                continue

            norm = normalize_recipe_name(r_name)
            if norm in existing_by_norm:
                matched = existing_by_norm[norm]
                if not matched.mealie_recipe_id:
                    conn.execute(
                        "UPDATE dishes SET mealie_recipe_id = ?, mealie_slug = ? WHERE id = ?",
                        (rid, r_slug, matched.id),
                    )
                    linked_existing_count += 1
                else:
                    skipped_count += 1
                continue

            meta = infer_dish_metadata_from_mealie(detail)
            cur = conn.execute(
                """
                INSERT INTO dishes (
                    name, protein_type, main_veggie, veggie_level, starch_type,
                    richness, calories_est, is_quick, leftover_friendly, kid_friendly,
                    season, source, frequency, notes, mealie_recipe_id, mealie_slug, active
                ) VALUES (?, ?, ?, 2, ?, 'equilibre', 560, ?, 1, 1, 'toute_saison', ?, 'normal', ?, ?, ?, 1)
                """,
                (
                    meta["name"],
                    meta["protein_type"],
                    meta["main_veggie"],
                    meta["starch_type"],
                    1 if meta["is_quick"] else 0,
                    payload.source,
                    meta["notes"],
                    rid,
                    r_slug,
                ),
            )
            new_dish = fetch_dish_by_id(conn, int(cur.lastrowid))
            if new_dish:
                created_dishes.append(new_dish)
                existing_by_norm[norm] = new_dish
                existing_by_mealie_id[rid] = new_dish
            created_count += 1

    return MealieImportRecipesResponse(
        created_count=created_count,
        linked_existing_count=linked_existing_count,
        skipped_count=skipped_count,
        created_dishes=created_dishes,
    )


@router.post("/sync-plan", response_model=MealieSyncPlanResponse)
def sync_plan_to_mealie(payload: MealieSyncPlanRequest) -> MealieSyncPlanResponse:
    d = _parse_date(payload.start_date)
    mon = d - timedelta(days=d.weekday())
    mon_str = mon.isoformat()

    with get_connection() as conn:
        settings = load_settings(conn)
        if not is_mealie_configured(settings.mealie):
            raise HTTPException(
                status_code=400,
                detail="Mealie n'est pas activé ou configuré.",
            )
        cfg = settings.mealie
        dishes_by_id = {d_item.id: d_item for d_item in fetch_all_dishes(conn, include_inactive=True)}
        slots = _fetch_slots_in_range(conn, mon_str, payload.weeks, settings, dishes_by_id)

    synced = 0
    skipped = 0
    for s in slots:
        entry_type = "lunch" if s.meal_type == "midi" else "dinner"
        if s.dish is not None:
            title = f"{s.dish.name} (restes)" if s.mode == "restes" else s.dish.name
            recipe_id = None if s.mode == "restes" else s.dish.mealie_recipe_id
            try:
                add_mealplan_entry(cfg, s.date, entry_type, recipe_id, title)
                synced += 1
            except MealieError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
        elif s.custom_label:
            title = f"{s.custom_label} (restes)" if s.mode == "restes" else s.custom_label
            try:
                add_mealplan_entry(cfg, s.date, entry_type, None, title)
                synced += 1
            except MealieError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
        else:
            skipped += 1

    return MealieSyncPlanResponse(
        synced_entries=synced,
        skipped_entries=skipped,
        message=f"{synced} repas envoyés vers le calendrier Mealie.",
    )


@router.post("/sync-shopping", response_model=MealieSyncShoppingResponse)
def sync_shopping_to_mealie(
    payload: MealieSyncShoppingRequest,
) -> MealieSyncShoppingResponse:
    d = _parse_date(payload.start_date)
    mon = d - timedelta(days=d.weekday())
    mon_str = mon.isoformat()
    end_d = mon + timedelta(days=payload.weeks * 7 - 1)
    end_str = end_d.isoformat()

    with get_connection() as conn:
        settings = load_settings(conn)
        if not is_mealie_configured(settings.mealie):
            raise HTTPException(
                status_code=400,
                detail="Mealie n'est pas activé ou configuré.",
            )
        cfg = settings.mealie
        list_id = (payload.shopping_list_id or cfg.shopping_list_id or "").strip()
        if not list_id:
            try:
                _, lists = test_connection(cfg)
            except MealieError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
            if not lists:
                raise HTTPException(
                    status_code=400,
                    detail="Aucune liste de courses trouvée dans Mealie.",
                )
            list_id = lists[0].id

        dishes_by_id = {d_item.id: d_item for d_item in fetch_all_dishes(conn, include_inactive=True)}
        slots = _fetch_slots_in_range(conn, mon_str, payload.weeks, settings, dishes_by_id)

        leftover_counts: dict[tuple[str, str], int] = {}
        for s in slots:
            if s.mode == "restes" and s.inherited_from_date and s.inherited_from_meal_type:
                src_k = (s.inherited_from_date, s.inherited_from_meal_type)
                leftover_counts[src_k] = leftover_counts.get(src_k, 0) + 1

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

    base_portions = (
        payload.portions
        if payload.portions is not None
        else settings.household.adults + settings.household.children
    )

    synced_recipes = 0
    skipped_unlinked = 0
    for s in slots:
        if s.mode == "restes" or s.dish is None:
            continue
        if not s.dish.mealie_recipe_id:
            skipped_unlinked += 1
            continue
        mult = 1 + leftover_counts.get((s.date, s.meal_type), 0)
        scale = float(mult) * (float(base_portions) / 4.0) if base_portions != 4 else float(mult)
        try:
            add_recipe_to_shopping_list(
                cfg,
                list_id,
                s.dish.mealie_recipe_id,
                scale=max(1.0, scale),
            )
            synced_recipes += 1
        except MealieError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    return MealieSyncShoppingResponse(
        synced_recipes=synced_recipes,
        skipped_unlinked=skipped_unlinked,
        shopping_list_id=list_id,
        message=(
            f"{synced_recipes} recette(s) envoyée(s) vers la liste Mealie"
            + (
                f" ({skipped_unlinked} plat(s) non liés ignorés)."
                if skipped_unlinked
                else "."
            )
        ),
    )

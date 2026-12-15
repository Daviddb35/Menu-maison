from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Response

from ..database import (
    fetch_all_dishes,
    fetch_dish_by_id,
    get_connection,
    load_settings,
    row_to_dish_out,
)
from ..mealie import build_mealie_recipe_url, fetch_recipe_image, is_mealie_configured
from ..models import (
    BulkImportRequest,
    BulkImportResponse,
    DishCreate,
    DishOut,
    DishUpdate,
    default_calories_for_richness,
)

router = APIRouter(prefix="/api/dishes", tags=["dishes"])


@router.get("", response_model=list[DishOut])
def list_dishes(
    q: Optional[str] = Query(default=None),
    protein_type: Optional[str] = Query(default=None),
    source: Optional[str] = Query(default=None),
    is_quick: Optional[bool] = Query(default=None),
    season: Optional[str] = Query(default=None),
    include_inactive: bool = Query(default=False),
) -> list[DishOut]:
    with get_connection() as conn:
        dishes = fetch_all_dishes(conn, include_inactive=include_inactive)

    if q:
        q_low = q.strip().lower()
        dishes = [
            d
            for d in dishes
            if q_low in d.name.lower()
            or q_low in d.main_veggie.lower()
            or q_low in d.notes.lower()
        ]
    if protein_type:
        dishes = [d for d in dishes if d.protein_type == protein_type]
    if source:
        dishes = [d for d in dishes if d.source == source]
    if is_quick is not None:
        dishes = [d for d in dishes if d.is_quick is is_quick]
    if season:
        dishes = [d for d in dishes if d.season == season]
    return dishes


@router.get("/export", response_model=list[DishOut])
def export_dishes() -> list[DishOut]:
    with get_connection() as conn:
        return fetch_all_dishes(conn, include_inactive=False)


_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "fr-FR,fr;q=0.9",
}


def _clean_dish_query(raw_query: str) -> str:
    main = re.split(r"[&+(,]", raw_query, maxsplit=1)[0].strip()
    return main or raw_query.strip()


def _simplify_query(term: str) -> str:
    words = [
        w
        for w in term.split()
        if w.lower() not in ("maison", "façon", "facon", "secrète", "secrete", "doux", "douce")
    ]
    return " ".join(words[:3]).strip() or term


def _fetch_marmiton_images(term: str) -> tuple[list[dict[str, str]], bool]:
    search_url = (
        "https://www.marmiton.org/recettes/recherche.aspx?aqt="
        + urllib.parse.quote_plus(term)
    )
    req = urllib.request.Request(search_url, headers=_BROWSER_HEADERS)
    with urllib.request.urlopen(req, timeout=8) as resp:
        html = resp.read().decode("utf-8", "ignore")

    raw_urls = re.findall(
        r"https://assets\.afcdn\.com/recipe/[a-zA-Z0-9._/%-]+\.(?:jpg|jpeg|webp)",
        html,
    )
    results: list[dict[str, str]] = []
    seen_prefixes: set[str] = set()
    for url in raw_urls:
        low = url.lower()
        if "placeholder" in low or "default_img" in low:
            continue
        if not re.search(r"_w\d+h\d+", url):
            continue
        prefix = re.sub(r"_w\d+.*", "", url)
        if prefix in seen_prefixes:
            continue
        seen_prefixes.add(prefix)
        upgraded = re.sub(r"_w\d+h\d+", "_w600h450", url)
        results.append({"url": upgraded, "title": f"Marmiton — {term}"})
        if len(results) >= 3:
            break
    return results, True


def _fetch_cuisineaz_images(term: str) -> tuple[list[dict[str, str]], bool]:
    search_url = (
        "https://www.cuisineaz.com/recettes/recherche_terme.aspx?recherche="
        + urllib.parse.quote_plus(term)
    )
    req = urllib.request.Request(search_url, headers=_BROWSER_HEADERS)
    with urllib.request.urlopen(req, timeout=8) as resp:
        html = resp.read().decode("utf-8", "ignore")

    raw_urls = re.findall(
        r"https://img\.cuisineaz\.com/\d+x\d+/\d{4}/\d{2}/\d{2}/i\d+-[a-zA-Z0-9_-]+\.(?:webp|jpg|jpeg)",
        html,
    )
    results: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for url in raw_urls:
        if "default/default" in url.lower():
            continue
        m = re.search(r"/(i\d+)-", url)
        rid = m.group(1) if m else url
        if rid in seen_ids:
            continue
        seen_ids.add(rid)
        results.append({"url": url, "title": f"CuisineAZ — {term}"})
        if len(results) >= 3:
            break
    return results, True


@router.get("/{dish_id}/mealie-image")
def get_dish_mealie_image(dish_id: int) -> Response:
    with get_connection() as conn:
        dish = fetch_dish_by_id(conn, dish_id)
        if not dish or not dish.mealie_recipe_id:
            raise HTTPException(status_code=404, detail="Aucune image Mealie associée.")
        cfg = load_settings(conn).mealie

    if not is_mealie_configured(cfg):
        raise HTTPException(status_code=404, detail="Intégration Mealie désactivée.")

    fetched = fetch_recipe_image(cfg, dish.mealie_recipe_id)
    if fetched is None:
        raise HTTPException(status_code=404, detail="Image introuvable dans Mealie.")
    content, media_type = fetched
    return Response(
        content=content,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.get("/preview-image")
def preview_dish_image(
    q: str = Query(..., min_length=1, max_length=160),
    dish_id: Optional[int] = Query(default=None),
    refresh: bool = Query(default=False),
) -> dict:
    clean_full = q.strip()
    short_term = _clean_dish_query(clean_full)
    query_key = f"marmiton:v2:{clean_full.lower()}"
    search_url = (
        f"https://www.google.com/search?tbm=isch&q="
        f"{urllib.parse.quote_plus(f'{clean_full} recette')}"
    )
    marmiton_url = (
        "https://www.marmiton.org/recettes/recherche.aspx?aqt="
        + urllib.parse.quote_plus(short_term)
    )

    mealie_url: Optional[str] = None
    if dish_id is not None:
        with get_connection() as conn:
            dish = fetch_dish_by_id(conn, dish_id)
            cfg = load_settings(conn).mealie
        if dish and dish.mealie_recipe_id and is_mealie_configured(cfg):
            mealie_url = build_mealie_recipe_url(cfg, dish.mealie_slug)
            fetched = fetch_recipe_image(cfg, dish.mealie_recipe_id)
            if fetched is not None:
                return {
                    "query": clean_full,
                    "images": [
                        {
                            "url": f"/api/dishes/{dish.id}/mealie-image",
                            "title": f"Mealie — {dish.name}",
                        }
                    ],
                    "search_url": search_url,
                    "marmiton_url": marmiton_url,
                    "mealie_url": mealie_url,
                    "source": "mealie",
                }

    with get_connection() as conn:
        if not refresh:
            cached = conn.execute(
                "SELECT images_json FROM dish_image_cache WHERE query_key = ?",
                (query_key,),
            ).fetchone()
            if cached is not None:
                return {
                    "query": clean_full,
                    "images": json.loads(cached["images_json"]),
                    "search_url": search_url,
                    "marmiton_url": marmiton_url,
                    "mealie_url": mealie_url,
                    "source": "cache",
                }

    images: list[dict[str, str]] = []
    lookup_ok = False
    simple_term = _simplify_query(short_term)

    try:
        images, lookup_ok = _fetch_marmiton_images(short_term)
        if not images and simple_term.lower() != short_term.lower():
            images, lookup_ok = _fetch_marmiton_images(simple_term)
        if not images:
            images, lookup_ok = _fetch_cuisineaz_images(short_term)
        if not images and simple_term.lower() != short_term.lower():
            images, lookup_ok = _fetch_cuisineaz_images(simple_term)
    except Exception:
        images = []
        lookup_ok = False

    if lookup_ok:
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO dish_image_cache (query_key, images_json, cached_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(query_key) DO UPDATE SET
                    images_json = excluded.images_json,
                    cached_at = CURRENT_TIMESTAMP
                """,
                (query_key, json.dumps(images, ensure_ascii=False)),
            )

    return {
        "query": clean_full,
        "images": images,
        "search_url": search_url,
        "marmiton_url": marmiton_url,
        "mealie_url": mealie_url,
        "source": "web",
    }


@router.post("", response_model=DishOut, status_code=201)
def create_dish(payload: DishCreate) -> DishOut:
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO dishes (
                name, protein_type, main_veggie, veggie_level, starch_type,
                richness, calories_est, is_quick, leftover_friendly, kid_friendly,
                season, source, frequency, notes, mealie_recipe_id, mealie_slug, active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                payload.name,
                payload.protein_type,
                payload.main_veggie,
                payload.veggie_level,
                payload.starch_type,
                payload.richness,
                payload.calories_est,
                1 if payload.is_quick else 0,
                1 if payload.leftover_friendly else 0,
                1 if payload.kid_friendly else 0,
                payload.season,
                payload.source,
                payload.frequency,
                payload.notes,
                payload.mealie_recipe_id,
                payload.mealie_slug,
            ),
        )
        dish = fetch_dish_by_id(conn, int(cur.lastrowid))
        assert dish is not None
        return dish


@router.put("/{dish_id}", response_model=DishOut)
def update_dish(dish_id: int, payload: DishUpdate) -> DishOut:
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT * FROM dishes WHERE id = ?", (dish_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Plat introuvable.")

        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            dish = fetch_dish_by_id(conn, dish_id)
            assert dish is not None
            return dish

        if "name" in updates and updates["name"] is not None:
            updates["name"] = updates["name"].strip()
        if "main_veggie" in updates and updates["main_veggie"] is not None:
            updates["main_veggie"] = updates["main_veggie"].strip().lower()
        if "notes" in updates and updates["notes"] is not None:
            updates["notes"] = updates["notes"].strip()
        if "mealie_recipe_id" in updates and updates["mealie_recipe_id"] is not None:
            updates["mealie_recipe_id"] = updates["mealie_recipe_id"].strip() or None
        if "mealie_slug" in updates and updates["mealie_slug"] is not None:
            updates["mealie_slug"] = updates["mealie_slug"].strip() or None
        if (
            "richness" in updates
            and "calories_est" not in updates
            and existing["calories_est"]
            == default_calories_for_richness(existing["richness"])
        ):
            updates["calories_est"] = default_calories_for_richness(updates["richness"])

        for bool_field in ("is_quick", "leftover_friendly", "kid_friendly", "active"):
            if bool_field in updates and updates[bool_field] is not None:
                updates[bool_field] = 1 if updates[bool_field] else 0

        set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
        values = list(updates.values()) + [dish_id]
        conn.execute(f"UPDATE dishes SET {set_clause} WHERE id = ?", values)

        dish = fetch_dish_by_id(conn, dish_id)
        assert dish is not None
        return dish


@router.delete("/{dish_id}")
def delete_dish(dish_id: int, hard: bool = Query(default=False)) -> dict:
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM dishes WHERE id = ?", (dish_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Plat introuvable.")
        if hard:
            conn.execute("DELETE FROM dishes WHERE id = ?", (dish_id,))
        else:
            conn.execute("UPDATE dishes SET active = 0 WHERE id = ?", (dish_id,))
    return {"deleted": True, "id": dish_id, "hard": hard}


@router.post("/bulk-import", response_model=BulkImportResponse)
def bulk_import_dishes(payload: BulkImportRequest) -> BulkImportResponse:
    created: list[DishOut] = []
    skipped: list[str] = []

    with get_connection() as conn:
        existing_rows = conn.execute(
            "SELECT LOWER(TRIM(name)) AS norm_name FROM dishes WHERE active = 1"
        ).fetchall()
        existing_names = {r["norm_name"] for r in existing_rows}

        for item in payload.dishes:
            clean_name = item.name.strip()
            if not clean_name:
                continue
            norm = clean_name.lower()
            if payload.skip_duplicates and norm in existing_names:
                skipped.append(clean_name)
                continue

            cal = item.calories_est or default_calories_for_richness(item.richness)
            cur = conn.execute(
                """
                INSERT INTO dishes (
                    name, protein_type, main_veggie, veggie_level, starch_type,
                    richness, calories_est, is_quick, leftover_friendly, kid_friendly,
                    season, source, frequency, notes, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    clean_name,
                    item.protein_type,
                    (item.main_veggie or "légumes variés").strip().lower(),
                    item.veggie_level,
                    item.starch_type,
                    item.richness,
                    cal,
                    1 if item.is_quick else 0,
                    1 if item.leftover_friendly else 0,
                    1 if item.kid_friendly else 0,
                    item.season,
                    payload.source,
                    item.frequency,
                    (item.notes or "").strip(),
                ),
            )
            existing_names.add(norm)
            row = conn.execute(
                "SELECT * FROM dishes WHERE id = ?", (int(cur.lastrowid),)
            ).fetchone()
            if row:
                created.append(row_to_dish_out(row))

    return BulkImportResponse(
        created_count=len(created),
        skipped_names=skipped,
        created_dishes=created,
    )

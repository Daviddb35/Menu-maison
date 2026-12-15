from __future__ import annotations

import math
import re
import unicodedata
from typing import Any, Optional

import httpx

from .models import (
    MealieSettings,
    MealieShoppingListSummary,
    ShoppingCategory,
    ShoppingItem,
)
from .shopping import CATEGORY_ORDER, _normalize

DEFAULT_TIMEOUT = 5.0


class MealieError(Exception):
    """Raised when Mealie is unreachable, misconfigured, or returns an error."""


def normalize_recipe_name(text: str) -> str:
    """Normalize a dish or recipe name for fuzzy exact matching."""
    norm = _normalize(text)
    norm = re.sub(r"[^\w\s]", " ", norm)
    return re.sub(r"\s+", " ", norm).strip()


def is_mealie_configured(cfg: MealieSettings) -> bool:
    """Return True only when Mealie integration is enabled with URL and API token."""
    return bool(cfg.enabled and cfg.internal_url.strip() and cfg.api_token.strip())


def _base_internal_url(cfg: MealieSettings) -> str:
    url = cfg.internal_url.strip().rstrip("/")
    if not url:
        raise MealieError("URL interne Mealie manquante.")
    return url


def _auth_headers(cfg: MealieSettings) -> dict[str, str]:
    token = cfg.api_token.strip()
    if not token:
        raise MealieError("Token API Mealie manquant.")
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }


def build_mealie_recipe_url(cfg: MealieSettings, slug: Optional[str]) -> Optional[str]:
    """Build the user-facing Mealie URL for a recipe slug."""
    if not slug:
        return None
    base = (cfg.public_url or "").strip().rstrip("/")
    if not base:
        return None
    return f"{base}/g/home/r/{slug.strip()}"


def _request_json(
    cfg: MealieSettings,
    method: str,
    path: str,
    *,
    params: Optional[dict[str, Any]] = None,
    json_body: Any = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> Any:
    url = f"{_base_internal_url(cfg)}{path}"
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.request(
                method,
                url,
                headers=_auth_headers(cfg),
                params=params,
                json=json_body,
            )
    except httpx.TimeoutException as exc:
        raise MealieError("Délai dépassé lors de la connexion à Mealie.") from exc
    except httpx.HTTPError as exc:
        raise MealieError(f"Impossible de joindre Mealie ({exc}).") from exc

    if resp.status_code in (401, 403):
        raise MealieError("Token API Mealie refusé (401/403).")
    if resp.status_code == 404:
        raise MealieError(f"Ressource Mealie introuvable ({path}).")
    if resp.status_code >= 400:
        detail = ""
        try:
            payload = resp.json()
            if isinstance(payload, dict) and payload.get("detail"):
                detail = f" : {payload['detail']}"
        except Exception:
            pass
        raise MealieError(f"Erreur Mealie HTTP {resp.status_code}{detail}")

    if not resp.content:
        return None
    try:
        return resp.json()
    except Exception:
        return resp.text


def test_connection(
    cfg: MealieSettings,
) -> tuple[Optional[str], list[MealieShoppingListSummary]]:
    """Verify Mealie connectivity/token and return user label + available shopping lists."""
    user_data = _request_json(cfg, "GET", "/api/users/self")
    user_label: Optional[str] = None
    if isinstance(user_data, dict):
        user_label = (
            user_data.get("fullName")
            or user_data.get("username")
            or user_data.get("email")
        )

    lists_raw = _request_json(
        cfg,
        "GET",
        "/api/households/shopping/lists",
        params={"page": 1, "perPage": 50},
    )
    items = (
        lists_raw.get("items", [])
        if isinstance(lists_raw, dict)
        else (lists_raw if isinstance(lists_raw, list) else [])
    )
    shopping_lists: list[MealieShoppingListSummary] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        lid = item.get("id")
        name = item.get("name") or "Liste de courses"
        if lid:
            shopping_lists.append(
                MealieShoppingListSummary(id=str(lid), name=str(name))
            )

    return user_label, shopping_lists


def list_recipes(
    cfg: MealieSettings,
    q: str = "",
    page: int = 1,
    per_page: int = 50,
) -> list[dict[str, Any]]:
    """Fetch a single page of recipes from Mealie."""
    params: dict[str, Any] = {"page": page, "perPage": per_page}
    if q.strip():
        params["search"] = q.strip()
    data = _request_json(cfg, "GET", "/api/recipes", params=params)
    if isinstance(data, dict):
        items = data.get("items", [])
        return [it for it in items if isinstance(it, dict)]
    if isinstance(data, list):
        return [it for it in data if isinstance(it, dict)]
    return []


def list_all_recipes(
    cfg: MealieSettings,
    max_pages: int = 10,
    per_page: int = 100,
) -> list[dict[str, Any]]:
    """Fetch all Mealie recipes across paginated results (up to max_pages)."""
    all_items: list[dict[str, Any]] = []
    for page in range(1, max_pages + 1):
        data = _request_json(
            cfg,
            "GET",
            "/api/recipes",
            params={"page": page, "perPage": per_page},
        )
        if not isinstance(data, dict):
            if isinstance(data, list):
                all_items.extend(it for it in data if isinstance(it, dict))
            break
        items = [it for it in data.get("items", []) if isinstance(it, dict)]
        all_items.extend(items)
        total_pages = int(data.get("total_pages") or 1)
        if page >= total_pages or not items:
            break
    return all_items


def get_recipe(cfg: MealieSettings, slug: str) -> dict[str, Any]:
    """Fetch full recipe detail from Mealie by slug."""
    data = _request_json(cfg, "GET", f"/api/recipes/{slug}")
    if not isinstance(data, dict):
        raise MealieError(f"Réponse recette invalide pour {slug}.")
    return data


def create_recipe(
    cfg: MealieSettings,
    name: str,
    notes: str = "",
) -> tuple[str, str]:
    """Create a recipe skeleton in Mealie and return (recipe_id, slug)."""
    created = _request_json(
        cfg,
        "POST",
        "/api/recipes",
        json_body={"name": name.strip()},
    )
    slug: Optional[str] = None
    if isinstance(created, str):
        slug = created.strip().strip('"')
    elif isinstance(created, dict):
        slug = created.get("slug")
        rid = created.get("id")
        if rid and slug:
            if notes.strip():
                try:
                    _request_json(
                        cfg,
                        "PATCH",
                        f"/api/recipes/{slug}",
                        json_body={"description": notes.strip()},
                    )
                except MealieError:
                    pass
            return str(rid), str(slug)

    if not slug:
        raise MealieError(f"Slug manquant après création de « {name} » dans Mealie.")

    detail = get_recipe(cfg, slug)
    rid = detail.get("id")
    if not rid:
        raise MealieError(f"ID recette manquant pour « {slug} » dans Mealie.")

    if notes.strip():
        try:
            _request_json(
                cfg,
                "PATCH",
                f"/api/recipes/{slug}",
                json_body={"description": notes.strip()},
            )
        except MealieError:
            pass

    return str(rid), str(detail.get("slug") or slug)


def fetch_recipe_image(
    cfg: MealieSettings,
    recipe_id: str,
) -> Optional[tuple[bytes, str]]:
    """Download a Mealie recipe image, trying min-original.webp then original.webp."""
    if not recipe_id or not is_mealie_configured(cfg):
        return None
    base = _base_internal_url(cfg)
    headers = {"Authorization": f"Bearer {cfg.api_token.strip()}"}

    for filename in ("min-original.webp", "original.webp"):
        url = f"{base}/api/media/recipes/{recipe_id}/images/{filename}"
        try:
            with httpx.Client(timeout=DEFAULT_TIMEOUT) as client:
                resp = client.get(url, headers=headers)
        except httpx.HTTPError:
            return None
        if resp.status_code == 200 and resp.content:
            ctype = resp.headers.get("content-type", "image/webp")
            return resp.content, ctype
    return None


def add_mealplan_entry(
    cfg: MealieSettings,
    date_str: str,
    entry_type: str,
    recipe_id: Optional[str],
    title: str,
) -> None:
    """Create a meal plan entry in Mealie ('lunch' or 'dinner')."""
    payload: dict[str, Any] = {
        "date": date_str,
        "entryType": entry_type,
        "title": title,
    }
    if recipe_id:
        payload["recipeId"] = recipe_id
    _request_json(cfg, "POST", "/api/households/mealplans", json_body=payload)


def add_recipe_to_shopping_list(
    cfg: MealieSettings,
    list_id: str,
    recipe_id: str,
    scale: float = 1.0,
) -> None:
    """Push a Mealie recipe's ingredients into a Mealie shopping list."""
    path = f"/api/households/shopping/lists/{list_id}/recipe/{recipe_id}"
    try:
        _request_json(
            cfg,
            "POST",
            path,
            json_body={"recipeIncrementQuantity": max(1.0, float(scale))},
        )
    except MealieError as exc:
        if "HTTP 422" in str(exc):
            _request_json(cfg, "POST", path)
        else:
            raise


def _parse_minutes(raw: Any) -> Optional[int]:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return int(raw)
    s = str(raw).strip().lower()
    if not s:
        return None
    # ISO 8601 duration like PT30M or PT1H15M
    m_iso = re.match(r"^pt(?:(\d+)h)?(?:(\d+)m)?", s)
    if m_iso and (m_iso.group(1) or m_iso.group(2)):
        hours = int(m_iso.group(1) or 0)
        mins = int(m_iso.group(2) or 0)
        return hours * 60 + mins
    m_num = re.search(r"(\d+)\s*(?:min|mn|m\b)", s)
    if m_num:
        return int(m_num.group(1))
    m_h = re.search(r"(\d+)\s*h", s)
    if m_h:
        return int(m_h.group(1)) * 60
    return None


def _ingredient_text(ing: dict[str, Any]) -> str:
    parts: list[str] = []
    if ing.get("display"):
        parts.append(str(ing["display"]))
    if isinstance(ing.get("food"), dict) and ing["food"].get("name"):
        parts.append(str(ing["food"]["name"]))
    if ing.get("note"):
        parts.append(str(ing["note"]))
    if ing.get("originalText"):
        parts.append(str(ing["originalText"]))
    return " ".join(parts)


def infer_dish_metadata_from_mealie(recipe_detail: dict[str, Any]) -> dict[str, Any]:
    """Infer Menu Maison dish fields from a Mealie recipe detail payload."""
    name = str(recipe_detail.get("name") or "").strip()
    ingredients = recipe_detail.get("recipeIngredient") or []
    ing_text = " ".join(
        _ingredient_text(it) for it in ingredients if isinstance(it, dict)
    )
    combined = _normalize(f"{name} {ing_text}")

    # Protein detection
    protein_type = "oeufs_vege"
    if re.search(r"\b(saumons?|cabillauds?|colins?|thons?|crevettes?|truites?|merlus?|lieux?|dorades?|daurades?|poissons?|sardines?|maquereaux?|moules?|calamars?)\b", combined):
        protein_type = "poisson"
    elif re.search(r"\b(boeuf|steaks?|haches?|bolognaise|veau|agneau|bavettes?|entrecotes?)\b", combined):
        protein_type = "viande_rouge"
    elif re.search(r"\b(porc|lardons?|jambons?|saucisses?|chipolatas?|merguez|chorizos?|bacon|echines?|roti de porc)\b", combined):
        protein_type = "porc"
    elif re.search(r"\b(poulets?|dindes?|volailles?|canards?|escalopes?|nuggets)\b", combined):
        protein_type = "volaille"

    # Main veggie detection
    veggie_candidates = (
        "courgette",
        "tomate",
        "carotte",
        "haricot vert",
        "brocoli",
        "poireau",
        "epinard",
        "champignon",
        "poivron",
        "aubergine",
        "chou-fleur",
        "chou",
        "potimarron",
        "butternut",
        "petit pois",
        "salade",
        "endive",
        "oignon",
    )
    main_veggie = "légumes variés"
    for veg in veggie_candidates:
        if veg in combined:
            main_veggie = veg
            break

    # Starch detection
    starch_type = "aucun"
    if re.search(r"\b(pates?|spaghettis?|tagliatelles?|pennes?|lasagnes?|gnocchis?|macaronis?|nouilles?)\b", combined):
        starch_type = "pates"
    elif re.search(r"\b(riz|risotto)\b", combined):
        starch_type = "riz"
    elif re.search(r"\b(pommes? de terre|patates?|puree|frites)\b", combined):
        starch_type = "pommes_de_terre"
    elif re.search(r"\b(lentilles?|pois chiches?|haricots? rouges?|haricots? blancs?|flageolets?)\b", combined):
        starch_type = "legumineuses"
    elif re.search(r"\b(pate brisee|pate feuilletee|pate a pizza|pain|tortillas?|wraps?|galettes?|burgers?|quiches?|tartes?|pizzas?)\b", combined):
        starch_type = "pain_pate"
    elif re.search(r"\b(semoule|boulgour|quinoa|couscous)\b", combined):
        starch_type = "semoule_cereales"

    # Quickness
    mins = _parse_minutes(recipe_detail.get("totalTime")) or _parse_minutes(
        recipe_detail.get("performTime")
    )
    is_quick = True if mins is None else mins <= 30

    notes = str(recipe_detail.get("description") or "").strip()[:500]
    return {
        "name": name[:160],
        "protein_type": protein_type,
        "main_veggie": main_veggie,
        "starch_type": starch_type,
        "is_quick": is_quick,
        "notes": notes,
    }


def _categorize_ingredient(text: str) -> str:
    norm = _normalize(text)
    if re.search(
        r"\b(poulets?|dindes?|volailles?|boeuf|steaks?|haches?|veau|agneau|porc|lardons?|jambons?|saucisses?|merguez|chipolatas?|chorizos?|bacon|viandes?|escalopes?|saumons?|cabillauds?|colins?|thons?|crevettes?|truites?|merlus?|lieux?|dorades?|daurades?|poissons?)\b",
        norm,
    ):
        return "viandes"
    if re.search(
        r"\b(tomates?|courgettes?|carottes?|oignons?|ails?|echalotes?|poivrons?|aubergines?|brocolis?|choux?|poireaux?|epinards?|champignons?|salades?|laitues?|haricots? verts?|petits? pois|potimarrons?|butternuts?|citrons?|pommes?|persil|basilic|coriandre|concombres?|avocats?|celeris?|navets?|endives?)\b",
        norm,
    ):
        return "legumes"
    if re.search(
        r"\b(pates?|spaghettis?|pennes?|tagliatelles?|lasagnes?|riz|pommes? de terre|patates?|farine|pain|baguettes?|pate brisee|pate feuilletee|pate a pizza|tortillas?|wraps?|semoule|boulgour|quinoa|lentilles?|pois chiches?|gnocchis?)\b",
        norm,
    ):
        return "feculents"
    if re.search(
        r"\b(lait|creme|beurre|oeufs?|fromages?|emmental|gruyere|parmesan|mozzarella|cheddar|comte|chevre|feta|ricotta|mascarpone|yaourts?|reblochon|raclette)\b",
        norm,
    ):
        return "cremerie"
    return "epicerie"


def _format_scaled_number(val: float) -> str:
    rounded = round(val, 2)
    if abs(rounded - round(rounded)) < 0.05:
        return str(int(round(rounded)))
    return f"{rounded:.1f}".rstrip("0").rstrip(".")


def extract_shopping_items_from_mealie_recipe(
    recipe_detail: dict[str, Any],
    dish_name: str,
    target_portions: int,
    cook_multiplier: int,
) -> list[dict[str, Any]]:
    """Extract normalized shopping entries from a Mealie recipe's recipeIngredient list."""
    raw_ingredients = recipe_detail.get("recipeIngredient") or []
    if not isinstance(raw_ingredients, list) or not raw_ingredients:
        return []

    recipe_yield = recipe_detail.get("recipeYieldQuantity")
    scale = float(max(1, cook_multiplier))
    if isinstance(recipe_yield, (int, float)) and recipe_yield > 0:
        scale = max(0.25, float(target_portions) / float(recipe_yield))

    dish_label = f"{dish_name} (×{cook_multiplier})" if cook_multiplier > 1 else dish_name
    extracted: list[dict[str, Any]] = []

    for ing in raw_ingredients:
        if not isinstance(ing, dict):
            continue
        food = ing.get("food")
        food_name = (
            str(food.get("name")).strip()
            if isinstance(food, dict) and food.get("name")
            else ""
        )
        note = str(ing.get("note") or "").strip()
        display = str(ing.get("display") or ing.get("originalText") or "").strip()

        base_name = food_name or note or display
        if not base_name:
            continue

        unit_obj = ing.get("unit")
        unit_name = (
            str(unit_obj.get("abbreviation") or unit_obj.get("name") or "").strip()
            if isinstance(unit_obj, dict)
            else ""
        )
        qty_raw = ing.get("quantity")
        qty: Optional[float] = None
        if isinstance(qty_raw, (int, float)) and qty_raw > 0:
            qty = float(qty_raw) * scale

        if qty is not None:
            qty_str = _format_scaled_number(qty)
            qty_display = f"{qty_str} {unit_name}".strip()
        elif display and food_name and _normalize(display) != _normalize(food_name):
            qty_display = display
        else:
            qty_display = "à prévoir"

        cat = _categorize_ingredient(f"{base_name} {display}")
        key = f"mealie:{normalize_recipe_name(base_name)}:{_normalize(unit_name)}"
        extracted.append(
            {
                "id": key,
                "name": base_name[0].upper() + base_name[1:] if len(base_name) > 1 else base_name.upper(),
                "category": cat,
                "amount": qty,
                "unit": unit_name,
                "quantity_display": qty_display,
                "total_portions": target_portions,
                "dishes": [dish_label],
            }
        )

    return extracted


def merge_mealie_and_fallback_shopping(
    mealie_raw_items: list[dict[str, Any]],
    fallback_categories: list[ShoppingCategory],
) -> list[ShoppingCategory]:
    """Merge Mealie ingredient entries with fallback ShoppingCategory lists."""
    if not mealie_raw_items:
        return fallback_categories

    agg: dict[str, dict[str, Any]] = {}
    for item in mealie_raw_items:
        key = item["id"]
        if key not in agg:
            agg[key] = {
                "id": key,
                "name": item["name"],
                "category": item["category"],
                "amount": item["amount"],
                "unit": item["unit"],
                "quantity_display": item["quantity_display"],
                "total_portions": item["total_portions"],
                "dishes": list(item["dishes"]),
            }
        else:
            cur = agg[key]
            cur["total_portions"] += item["total_portions"]
            for d in item["dishes"]:
                if d not in cur["dishes"]:
                    cur["dishes"].append(d)
            if cur["amount"] is not None and item["amount"] is not None:
                cur["amount"] += item["amount"]
                unit_suffix = f" {cur['unit']}".rstrip()
                cur["quantity_display"] = f"{_format_scaled_number(cur['amount'])}{unit_suffix}".strip()

    by_cat: dict[str, list[ShoppingItem]] = {cat_key: [] for cat_key, _ in CATEGORY_ORDER}
    for cat in fallback_categories:
        by_cat.setdefault(cat.key, []).extend(cat.items)

    for entry in agg.values():
        by_cat.setdefault(entry["category"], []).append(
            ShoppingItem(
                id=entry["id"],
                name=entry["name"],
                category=entry["category"],
                quantity_display=entry["quantity_display"],
                total_portions=entry["total_portions"],
                dishes=entry["dishes"],
            )
        )

    merged: list[ShoppingCategory] = []
    for cat_key, cat_label in CATEGORY_ORDER:
        items = by_cat.get(cat_key, [])
        if not items:
            continue
        items.sort(key=lambda x: _normalize(x.name))
        merged.append(ShoppingCategory(key=cat_key, label=cat_label, items=items))
    return merged

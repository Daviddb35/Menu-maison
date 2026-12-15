from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import mealie as mealie_mod
from app.database import init_db
from app.models import SettingsModel


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_mealie.db"
    monkeypatch.setenv("MENU_DB_PATH", str(db_file))
    from app.main import app

    with TestClient(app) as c:
        yield c


def _enable_mealie(client: TestClient) -> dict:
    settings = client.get("/api/settings").json()
    settings["mealie"] = {
        "enabled": True,
        "internal_url": "http://mealie.local:9000",
        "public_url": "http://mealie.public:9925",
        "api_token": "secret-token",
        "shopping_list_id": "list-1",
        "use_mealie_shopping": True,
    }
    res = client.put("/api/settings", json=settings)
    assert res.status_code == 200
    return res.json()


def test_legacy_settings_and_sqlite_migration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_file))
    conn.executescript(
        """
        CREATE TABLE dishes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            protein_type TEXT NOT NULL,
            main_veggie TEXT NOT NULL DEFAULT 'légumes variés',
            veggie_level INTEGER NOT NULL DEFAULT 2,
            starch_type TEXT NOT NULL DEFAULT 'aucun',
            richness TEXT NOT NULL DEFAULT 'equilibre',
            calories_est INTEGER NOT NULL DEFAULT 560,
            is_quick INTEGER NOT NULL DEFAULT 1,
            leftover_friendly INTEGER NOT NULL DEFAULT 1,
            kid_friendly INTEGER NOT NULL DEFAULT 1,
            season TEXT NOT NULL DEFAULT 'toute_saison',
            source TEXT NOT NULL DEFAULT 'maison',
            frequency TEXT NOT NULL DEFAULT 'normal',
            notes TEXT NOT NULL DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """
    )
    legacy_settings = {
        "household": {"adults": 2, "children": 2},
        "default_template": {"0": {"midi": "vide", "soir": "auto"}},
        "rules": {"cooldown_days": 14},
    }
    conn.execute(
        "INSERT INTO settings (key, value) VALUES ('app_settings', ?)",
        (json.dumps(legacy_settings),),
    )
    conn.execute(
        "INSERT INTO dishes (name, protein_type) VALUES ('Poulet rôti test', 'volaille')"
    )
    conn.commit()
    conn.close()

    monkeypatch.setenv("MENU_DB_PATH", str(db_file))
    init_db()

    conn2 = sqlite3.connect(str(db_file))
    cols = {r[1] for r in conn2.execute("PRAGMA table_info(dishes)").fetchall()}
    assert "mealie_recipe_id" in cols
    assert "mealie_slug" in cols
    row = conn2.execute("SELECT value FROM settings WHERE key='app_settings'").fetchone()
    parsed = SettingsModel.model_validate_json(row[0])
    assert parsed.mealie.enabled is False
    conn2.close()


def test_graceful_degradation_when_mealie_disabled_or_down(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    # Create a linked dish
    d_res = client.post(
        "/api/dishes",
        json={
            "name": "Poulet basquaise test",
            "protein_type": "volaille",
            "main_veggie": "poivron",
            "starch_type": "riz",
            "mealie_recipe_id": "rec-1",
            "mealie_slug": "poulet-basquaise",
        },
    )
    assert d_res.status_code == 201
    dish_id = d_res.json()["id"]

    # Put it on Monday soir
    client.put(
        "/api/plans/slot",
        json={
            "date": "2026-12-14",
            "meal_type": "soir",
            "mode": "manuel",
            "dish_id": dish_id,
            "locked": True,
        },
    )

    # 1. Mealie disabled -> export works normally without fallback notice
    exp1 = client.get("/api/plans/export?start_date=2026-12-14&weeks=1")
    assert exp1.status_code == 200
    assert exp1.json()["mealie_ingredients_used"] == 0
    assert exp1.json()["mealie_fallback_notice"] is None
    assert len(exp1.json()["shopping_categories"]) > 0

    # 2. Mealie enabled but unreachable -> export falls back gracefully
    _enable_mealie(client)

    def _boom(*args, **kwargs):
        raise mealie_mod.MealieError("Délai dépassé lors de la connexion à Mealie.")

    monkeypatch.setattr("app.routers.plans.get_mealie_recipe", _boom)
    exp2 = client.get("/api/plans/export?start_date=2026-12-14&weeks=1")
    assert exp2.status_code == 200
    body2 = exp2.json()
    assert body2["mealie_linked_count"] == 1
    assert body2["mealie_ingredients_used"] == 0
    assert body2["mealie_fallback_notice"] is not None
    assert len(body2["shopping_categories"]) > 0

    # 3. Photo proxy returns 404 and preview-image falls back without crashing
    monkeypatch.setattr("app.routers.dishes.fetch_recipe_image", lambda cfg, rid: None)
    monkeypatch.setattr(
        "app.routers.dishes._fetch_marmiton_images",
        lambda term: ([{"url": "https://example.com/p.jpg", "title": "Marmiton"}], True),
    )
    img_res = client.get(f"/api/dishes/{dish_id}/mealie-image")
    assert img_res.status_code == 404

    prev_res = client.get(
        f"/api/dishes/preview-image?q=Poulet+basquaise+test&dish_id={dish_id}"
    )
    assert prev_res.status_code == 200
    assert prev_res.json()["images"][0]["url"] == "https://example.com/p.jpg"


def test_mealie_image_proxy_and_preview_priority(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    _enable_mealie(client)
    d_res = client.post(
        "/api/dishes",
        json={
            "name": "Lasagnes maison test",
            "protein_type": "viande_rouge",
            "main_veggie": "tomate",
            "starch_type": "pates",
            "mealie_recipe_id": "rec-lasagne",
            "mealie_slug": "lasagnes-maison",
        },
    )
    dish_id = d_res.json()["id"]

    monkeypatch.setattr(
        "app.routers.dishes.fetch_recipe_image",
        lambda cfg, rid: (b"FAKEWEBP", "image/webp") if rid == "rec-lasagne" else None,
    )

    proxy_res = client.get(f"/api/dishes/{dish_id}/mealie-image")
    assert proxy_res.status_code == 200
    assert proxy_res.content == b"FAKEWEBP"
    assert proxy_res.headers["content-type"].startswith("image/webp")

    prev_res = client.get(
        f"/api/dishes/preview-image?q=Lasagnes+maison+test&dish_id={dish_id}"
    )
    assert prev_res.status_code == 200
    prev = prev_res.json()
    assert prev["source"] == "mealie"
    assert prev["images"][0]["url"] == f"/api/dishes/{dish_id}/mealie-image"
    assert prev["mealie_url"] == "http://mealie.public:9925/g/home/r/lasagnes-maison"


def test_mealie_endpoints_and_hybrid_shopping(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    _enable_mealie(client)

    fake_recipes = [
        {
            "id": "m-1",
            "slug": "poulet-roti-et-haricots-verts",
            "name": "Poulet rôti & haricots verts",
            "image": "img.webp",
            "totalTime": "45 min",
            "recipeYieldQuantity": 4,
            "recipeIngredient": [
                {
                    "quantity": 600,
                    "unit": {"name": "gramme", "abbreviation": "g"},
                    "food": {"name": "blanc de poulet"},
                    "display": "600 g blanc de poulet",
                },
                {
                    "quantity": 400,
                    "unit": {"name": "gramme", "abbreviation": "g"},
                    "food": {"name": "haricots verts"},
                    "display": "400 g haricots verts",
                },
            ],
        },
        {
            "id": "m-2",
            "slug": "dahl-de-lentilles-corail",
            "name": "Dahl de lentilles corail",
            "image": None,
            "totalTime": "25 min",
            "recipeYieldQuantity": 4,
            "recipeIngredient": [
                {
                    "quantity": 250,
                    "unit": {"name": "gramme", "abbreviation": "g"},
                    "food": {"name": "lentilles corail"},
                    "display": "250 g lentilles corail",
                }
            ],
        },
    ]

    created_recipes: list[dict] = []
    synced_meals: list[dict] = []
    synced_shopping: list[dict] = []

    def fake_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "GET" and path == "/api/users/self":
            return httpx.Response(200, json={"fullName": "David"})
        if request.method == "GET" and path == "/api/households/shopping/lists":
            return httpx.Response(
                200, json={"items": [{"id": "list-1", "name": "Courses semaine"}]}
            )
        if request.method == "GET" and path == "/api/recipes":
            q = (request.url.params.get("search") or "").lower()
            items = (
                [r for r in fake_recipes if q in r["name"].lower()]
                if q
                else fake_recipes
            )
            return httpx.Response(200, json={"items": items, "total_pages": 1})
        if request.method == "GET" and path.startswith("/api/recipes/"):
            slug = path.split("/api/recipes/", 1)[1]
            for r in fake_recipes:
                if r["slug"] == slug:
                    return httpx.Response(200, json=r)
            return httpx.Response(404, json={"detail": "Not found"})
        if request.method == "POST" and path == "/api/recipes":
            body = json.loads(request.content.decode("utf-8"))
            new_slug = body["name"].lower().replace(" ", "-")
            rec = {
                "id": f"new-{len(created_recipes)+1}",
                "slug": new_slug,
                "name": body["name"],
                "recipeIngredient": [],
            }
            created_recipes.append(rec)
            fake_recipes.append(rec)
            return httpx.Response(201, json=new_slug)
        if request.method == "PATCH" and path.startswith("/api/recipes/"):
            return httpx.Response(200, json={})
        if request.method == "POST" and path == "/api/households/mealplans":
            synced_meals.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(201, json={"id": "mp-1"})
        if request.method == "POST" and "/api/households/shopping/lists/" in path:
            synced_shopping.append({"path": path})
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404, json={"detail": path})

    transport = httpx.MockTransport(fake_handler)
    real_client = httpx.Client

    def patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(mealie_mod.httpx, "Client", patched_client)

    # 1. Test connection
    t_res = client.post("/api/mealie/test", json={})
    assert t_res.status_code == 200
    t_body = t_res.json()
    assert t_body["ok"] is True
    assert t_body["user_label"] == "David"
    assert t_body["shopping_lists"][0]["id"] == "list-1"

    # 2. Import 1 recipe from Mealie
    imp_res = client.post(
        "/api/mealie/import-recipes",
        json={"slugs": ["dahl-de-lentilles-corail"], "source": "maison"},
    )
    assert imp_res.status_code == 200
    imp_body = imp_res.json()
    assert imp_body["created_count"] == 1
    dahl = imp_body["created_dishes"][0]
    assert dahl["mealie_recipe_id"] == "m-2"
    assert dahl["starch_type"] == "legumineuses"
    assert dahl["is_quick"] is True

    # 3. Auto-link an existing dish matching "Poulet rôti & haricots verts"
    d_match = client.post(
        "/api/dishes",
        json={"name": "Poulet rôti & haricots verts", "protein_type": "volaille"},
    ).json()
    auto_res = client.post("/api/mealie/auto-link")
    assert auto_res.status_code == 200
    assert auto_res.json()["linked_count"] >= 1

    # 4. Hybrid export: linked dish (m-1) + unlinked dish
    unlinked = client.post(
        "/api/dishes",
        json={
            "name": "Quiche lorraine & salade",
            "protein_type": "porc",
            "main_veggie": "salade",
            "starch_type": "pain_pate",
        },
    ).json()

    client.put(
        "/api/plans/slot",
        json={
            "date": "2026-12-14",
            "meal_type": "soir",
            "mode": "manuel",
            "dish_id": d_match["id"],
            "locked": True,
        },
    )
    # Tuesday midi has default mode = restes pointing to Monday soir -> cook_multiplier = 2 -> 8 portions -> 2x yield!
    client.put(
        "/api/plans/slot",
        json={
            "date": "2026-12-15",
            "meal_type": "soir",
            "mode": "manuel",
            "dish_id": unlinked["id"],
            "locked": True,
        },
    )

    exp_res = client.get("/api/plans/export?start_date=2026-12-14&weeks=1")
    assert exp_res.status_code == 200
    exp_body = exp_res.json()
    assert exp_body["mealie_linked_count"] == 1
    assert exp_body["mealie_ingredients_used"] == 1
    assert exp_body["mealie_fallback_notice"] is None

    all_items = [
        it
        for cat in exp_body["shopping_categories"]
        for it in cat["items"]
    ]
    names = {it["name"]: it for it in all_items}
    # 600g * 2 (because Tuesday midi is restes of Monday soir) = 1200 g
    assert "Blanc de poulet" in names
    assert names["Blanc de poulet"]["quantity_display"] == "1200 g"
    # Unlinked quiche fell back to shopping.py (lardons)
    assert any("Lardons" in n for n in names)

    # 5. Sync plan and shopping to Mealie
    sp_res = client.post(
        "/api/mealie/sync-plan", json={"start_date": "2026-12-14", "weeks": 1}
    )
    assert sp_res.status_code == 200
    assert sp_res.json()["synced_entries"] >= 2
    assert len(synced_meals) >= 2

    ss_res = client.post(
        "/api/mealie/sync-shopping", json={"start_date": "2026-12-14", "weeks": 1}
    )
    assert ss_res.status_code == 200
    assert ss_res.json()["synced_recipes"] == 1
    assert ss_res.json()["skipped_unlinked"] == 1
    assert len(synced_shopping) == 1

    # 6. Export dishes to Mealie creates skeleton for remaining unlinked dishes
    ex_dishes = client.post("/api/mealie/export-dishes")
    assert ex_dishes.status_code == 200
    assert ex_dishes.json()["created_count"] > 0

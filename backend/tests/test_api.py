from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_menu.db"
    monkeypatch.setenv("MENU_DB_PATH", str(db_file))
    from app.main import app

    with TestClient(app) as c:
        yield c


def test_health_and_seeded_dishes(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}

    dishes_res = client.get("/api/dishes")
    assert dishes_res.status_code == 200
    dishes = dishes_res.json()
    assert len(dishes) >= 45
    assert all(
        d["protein_type"] in ("volaille", "viande_rouge", "porc", "oeufs_vege")
        for d in dishes
    )


def test_dish_crud_and_bulk_import(client: TestClient):
    # Create
    create_res = client.post(
        "/api/dishes",
        json={
            "name": "Poulet citron & courgettes test",
            "protein_type": "volaille",
            "main_veggie": "courgettes",
            "veggie_level": 2,
            "starch_type": "riz",
            "richness": "equilibre",
            "is_quick": True,
            "leftover_friendly": True,
            "kid_friendly": True,
            "season": "toute_saison",
            "source": "maison",
            "frequency": "favori",
            "notes": "",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["calories_est"] == 560

    # Update
    upd_res = client.put(
        f"/api/dishes/{created['id']}",
        json={"notes": "Validé par les enfants"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["notes"] == "Validé par les enfants"

    # Bulk import with duplicate detection
    bulk_res = client.post(
        "/api/dishes/bulk-import",
        json={
            "source": "maison",
            "skip_duplicates": True,
            "dishes": [
                {"name": "Poulet citron & courgettes test"},
                {"name": "Pâtes maison aux légumes du soleil"},
            ],
        },
    )
    assert bulk_res.status_code == 200
    bdata = bulk_res.json()
    assert bdata["created_count"] == 1
    assert "Poulet citron & courgettes test" in bdata["skipped_names"]

    # Delete soft
    del_res = client.delete(f"/api/dishes/{created['id']}")
    assert del_res.status_code == 200
    listed_names = [d["name"] for d in client.get("/api/dishes").json()]
    assert "Poulet citron & courgettes test" not in listed_names


def test_plan_generate_swap_suggestions_and_settings(client: TestClient):
    # Check default settings (show_calories=False)
    set_res = client.get("/api/settings")
    assert set_res.status_code == 200
    settings = set_res.json()
    assert settings["rules"]["show_calories"] is False
    assert settings["household"] == {"adults": 2, "children": 2}

    # Generate 2 weeks starting 2026-12-14
    gen_res = client.post(
        "/api/plans/generate",
        json={"start_date": "2026-12-14", "weeks": 2, "seed": 7},
    )
    assert gen_res.status_code == 200
    plan = gen_res.json()
    assert len(plan["slots"]) == 28
    assert len(plan["weekly_summaries"]) == 2
    assert plan["global_summary"]["diversity_score"] > 0

    slot_map = {(s["date"], s["meal_type"]): s for s in plan["slots"]}
    # Tuesday midi should mirror Monday soir
    assert (
        slot_map[("2026-12-15", "midi")]["dish_id"]
        == slot_map[("2026-12-14", "soir")]["dish_id"]
    )
    assert slot_map[("2026-12-14", "midi")]["mode"] == "vide"

    # Suggestions for Wednesday soir
    sug_res = client.get(
        "/api/plans/suggestions",
        params={
            "date": "2026-12-16",
            "meal_type": "soir",
            "start_date": "2026-12-14",
            "weeks": 2,
        },
    )
    assert sug_res.status_code == 200
    assert len(sug_res.json()) >= 45

    # Swap Monday soir and Friday soir
    mon_soir_before = slot_map[("2026-12-14", "soir")]["dish_id"]
    fri_soir_before = slot_map[("2026-12-18", "soir")]["dish_id"]
    swap_res = client.post(
        "/api/plans/swap",
        json={
            "date_a": "2026-12-14",
            "meal_type_a": "soir",
            "date_b": "2026-12-18",
            "meal_type_b": "soir",
        },
    )
    assert swap_res.status_code == 200

    plan_after = client.get(
        "/api/plans", params={"start_date": "2026-12-14", "weeks": 2}
    ).json()
    after_map = {(s["date"], s["meal_type"]): s for s in plan_after["slots"]}
    assert after_map[("2026-12-14", "soir")]["dish_id"] == fri_soir_before
    assert after_map[("2026-12-18", "soir")]["dish_id"] == mon_soir_before
    # Tuesday midi restes should have auto-synced to the swapped Monday soir!
    assert after_map[("2026-12-15", "midi")]["dish_id"] == fri_soir_before

    # History is empty before explicit save (drafts don't clutter history)
    hist_before = client.get("/api/plans/history")
    assert hist_before.status_code == 200
    assert len(hist_before.json()["weeks"]) == 0

    # Explicitly save the 2 weeks to history
    save_res = client.post(
        "/api/plans/save",
        json={"start_date": "2026-12-14", "weeks": 2},
    )
    assert save_res.status_code == 200
    saved_plan = save_res.json()
    assert all(ws["is_saved"] is True for ws in saved_plan["weekly_summaries"])

    hist_res = client.get("/api/plans/history")
    assert hist_res.status_code == 200
    assert len(hist_res.json()["weeks"]) == 2

    # Delete week 1 from history
    del_hist = client.delete("/api/plans/history/2026-12-14")
    assert del_hist.status_code == 200
    hist_after_del = client.get("/api/plans/history")
    assert len(hist_after_del.json()["weeks"]) == 1

    # Lock a slot on week 2 and reset with include_locked=True
    client.put(
        "/api/plans/slot",
        json={
            "date": "2026-12-21",
            "meal_type": "soir",
            "mode": "manuel",
            "custom_label": "Repas verrouillé",
            "locked": True,
        },
    )
    reset_res = client.post(
        "/api/plans/reset-week",
        json={"start_date": "2026-12-21", "weeks": 1, "include_locked": True},
    )
    assert reset_res.status_code == 200
    assert reset_res.json()["global_summary"]["total_planned"] == 0
    assert len(client.get("/api/plans/history").json()["weeks"]) == 0


def test_reroll_slot_and_custom_restes_source(client: TestClient):
    gen_res = client.post(
        "/api/plans/generate",
        json={"start_date": "2026-12-14", "weeks": 1, "seed": 11},
    )
    assert gen_res.status_code == 200
    plan = gen_res.json()
    s_map = {(s["date"], s["meal_type"]): s for s in plan["slots"]}

    mon_soir_id = s_map[("2026-12-14", "soir")]["dish_id"]
    assert mon_soir_id is not None

    # Link Wednesday soir to Monday soir leftovers
    upd_res = client.put(
        "/api/plans/slot",
        json={
            "date": "2026-12-16",
            "meal_type": "soir",
            "mode": "restes",
            "restes_from_date": "2026-12-14",
            "restes_from_meal_type": "soir",
        },
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["dish_id"] == mon_soir_id
    assert upd_res.json()["inherited_from_date"] == "2026-12-14"
    assert upd_res.json()["inherited_from_meal_type"] == "soir"

    # Monday soir should now report has_leftover_dependents=True
    plan_check = client.get(
        "/api/plans", params={"start_date": "2026-12-14", "weeks": 1}
    ).json()
    check_map = {(s["date"], s["meal_type"]): s for s in plan_check["slots"]}
    assert check_map[("2026-12-14", "soir")]["has_leftover_dependents"] is True
    assert check_map[("2026-12-16", "soir")]["dish_id"] == mon_soir_id

    # Reroll Monday soir excluding its current dish
    reroll_res = client.post(
        "/api/plans/reroll-slot",
        json={
            "date": "2026-12-14",
            "meal_type": "soir",
            "start_date": "2026-12-14",
            "weeks": 1,
            "exclude_dish_ids": [mon_soir_id],
        },
    )
    assert reroll_res.status_code == 200
    rerolled_plan = reroll_res.json()
    r_map = {(s["date"], s["meal_type"]): s for s in rerolled_plan["slots"]}
    new_mon_id = r_map[("2026-12-14", "soir")]["dish_id"]
    assert new_mon_id is not None
    assert new_mon_id != mon_soir_id
    # Both default Tuesday midi restes AND custom Wednesday soir restes should auto-sync!
    assert r_map[("2026-12-15", "midi")]["dish_id"] == new_mon_id
    assert r_map[("2026-12-16", "soir")]["dish_id"] == new_mon_id


def test_dish_preview_image_cached(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    import io
    import urllib.request

    calls = {"count": 0}
    sample_html = """
    <html><body>
      <img src="https://assets.afcdn.com/recipe/20100101/recipe_default_img_placeholder_w225h225c1.webp" />
      <img src="https://assets.afcdn.com/recipe/20161116/7224_w225h225c1cx1972cy3850.webp" />
      <img src="https://assets.afcdn.com/recipe/20161116/7224_w100h100c1.webp" />
      <img src="https://assets.afcdn.com/recipe/20130712/734_w225h225c1.webp" />
      <img src="https://assets.afcdn.com/recipe/20200702/112439_w225h225c1.jpg" />
    </body></html>
    """

    def fake_urlopen(req, timeout=8):
        calls["count"] += 1
        return io.BytesIO(sample_html.encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    r1 = client.get(
        "/api/dishes/preview-image", params={"q": "Poulet basquaise & riz"}
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert calls["count"] == 1
    assert len(d1["images"]) == 3
    assert (
        d1["images"][0]["url"]
        == "https://assets.afcdn.com/recipe/20161116/7224_w600h450c1cx1972cy3850.webp"
    )
    assert all("placeholder" not in img["url"] for img in d1["images"])
    assert "google.com/search?tbm=isch" in d1["search_url"]
    assert "marmiton.org/recettes/recherche.aspx" in d1["marmiton_url"]

    # Second call should read from SQLite cache without calling urlopen
    r2 = client.get(
        "/api/dishes/preview-image", params={"q": "Poulet basquaise & riz"}
    )
    assert r2.status_code == 200
    assert calls["count"] == 1
    assert r2.json()["images"] == d1["images"]


def test_settings_seasonality_mode_persistence(client: TestClient):
    res = client.get("/api/settings")
    assert res.status_code == 200
    cfg = res.json()
    assert cfg["rules"]["seasonality_mode"] == "souple"

    for mode in ("strict", "off", "souple"):
        cfg["rules"]["seasonality_mode"] = mode
        put_res = client.put("/api/settings", json=cfg)
        assert put_res.status_code == 200
        assert put_res.json()["rules"]["seasonality_mode"] == mode

        check_res = client.get("/api/settings")
        assert check_res.status_code == 200
        assert check_res.json()["rules"]["seasonality_mode"] == mode


def test_export_saved_plan_with_restes_and_portions(client: TestClient):
    dishes = client.get("/api/dishes").json()
    poulet_haricots = next(
        d for d in dishes if "Poulet rôti & haricots verts" in d["name"]
    )
    roti_porc = next(
        d for d in dishes if "Rôti de porc, pommes de terre & haricots verts" in d["name"]
    )

    # Clear week first
    client.post(
        "/api/plans/reset-week",
        json={"start_date": "2027-03-01", "weeks": 1, "include_locked": True},
    )

    # Monday soir: Poulet rôti & haricots verts (Tuesday midi is default 'restes' -> x2!)
    client.put(
        "/api/plans/slot",
        json={
            "date": "2027-03-01",
            "meal_type": "soir",
            "mode": "auto",
            "dish_id": poulet_haricots["id"],
            "locked": True,
        },
    )
    # Friday soir: Rôti de porc, pommes de terre & haricots verts (Saturday midi is auto -> x1)
    client.put(
        "/api/plans/slot",
        json={
            "date": "2027-03-05",
            "meal_type": "soir",
            "mode": "auto",
            "dish_id": roti_porc["id"],
            "locked": True,
        },
    )
    # Wednesday midi: manual free note "Cantine"
    client.put(
        "/api/plans/slot",
        json={
            "date": "2027-03-03",
            "meal_type": "midi",
            "mode": "manuel",
            "custom_label": "Cantine",
            "locked": True,
        },
    )

    # Save week
    save_res = client.post(
        "/api/plans/save", json={"start_date": "2027-03-01", "weeks": 1}
    )
    assert save_res.status_code == 200

    # Export with default household portions (2 + 2 = 4)
    exp_res = client.get(
        "/api/plans/export", params={"start_date": "2027-03-01", "weeks": 1}
    )
    assert exp_res.status_code == 200
    exp = exp_res.json()
    assert exp["is_saved"] is True
    assert exp["base_portions"] == 4
    assert len(exp["days"]) == 7

    mon_soir = exp["days"][0]["soir"]
    tue_midi = exp["days"][1]["midi"]
    wed_midi = exp["days"][2]["midi"]
    fri_soir = exp["days"][4]["soir"]

    assert mon_soir["title"] == poulet_haricots["name"]
    assert mon_soir["cook_multiplier"] == 2
    assert mon_soir["portions"] == 8
    assert tue_midi["is_leftover"] is True
    assert tue_midi["portions"] == 0
    assert fri_soir["cook_multiplier"] == 1
    assert fri_soir["portions"] == 4
    assert "Cantine" in exp["custom_notes"]
    assert wed_midi["custom_label"] == "Cantine"

    # Check shopping list aggregation: haricots verts from 8 + 4 = 12 portions = 1.5 kg
    all_items = {
        it["id"]: it
        for cat in exp["shopping_categories"]
        for it in cat["items"]
    }
    assert "haricots_verts" in all_items
    assert all_items["haricots_verts"]["total_portions"] == 12
    assert all_items["haricots_verts"]["quantity_display"] == "1,5 kg"
    assert "poulet_roti" in all_items
    assert all_items["poulet_roti"]["quantity_display"] == "2 pièces"

    # Export with custom portions=6 -> Monday soir (x2) becomes 12 portions
    exp6 = client.get(
        "/api/plans/export",
        params={"start_date": "2027-03-01", "weeks": 1, "portions": 6},
    ).json()
    assert exp6["base_portions"] == 6
    assert exp6["days"][0]["soir"]["portions"] == 12

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterator

from .models import (
    DayTemplate,
    DishOut,
    HouseholdSettings,
    MealieSettings,
    RulesSettings,
    SettingsModel,
    VALID_PROTEINS,
    default_calories_for_richness,
)
from .seed_data import SEED_DISHES

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "menu_maison.db"


def get_db_path() -> Path:
    env_path = os.environ.get("MENU_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def default_settings() -> SettingsModel:
    return SettingsModel(
        household=HouseholdSettings(adults=2, children=2),
        default_template={
            "0": DayTemplate(midi="vide", soir="auto"),      # Lundi
            "1": DayTemplate(midi="restes", soir="auto"),    # Mardi
            "2": DayTemplate(midi="vide", soir="auto"),      # Mercredi
            "3": DayTemplate(midi="restes", soir="auto"),    # Jeudi
            "4": DayTemplate(midi="vide", soir="auto"),      # Vendredi
            "5": DayTemplate(midi="auto", soir="auto"),      # Samedi
            "6": DayTemplate(midi="auto", soir="auto"),      # Dimanche
        },
        rules=RulesSettings(
            cooldown_days=14,
            max_red_meat_per_week=2,
            max_pork_per_week=2,
            min_vege_per_week=1,
            prefer_quick_weekdays=True,
            idea_ratio_percent=30,
            show_calories=False,
            balance_richness=True,
            seasonality_mode="souple",
            allowed_proteins=list(VALID_PROTEINS),  # type: ignore[arg-type]
        ),
        mealie=MealieSettings(
            internal_url=os.environ.get("MEALIE_INTERNAL_URL", "http://mealie:9000"),
            public_url=os.environ.get("MEALIE_PUBLIC_URL", "http://localhost:9925"),
        ),
    )


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS dishes (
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
                mealie_recipe_id TEXT,
                mealie_slug TEXT,
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS meal_slots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                meal_type TEXT NOT NULL,
                mode TEXT NOT NULL,
                dish_id INTEGER REFERENCES dishes(id) ON DELETE SET NULL,
                custom_label TEXT,
                locked INTEGER NOT NULL DEFAULT 0,
                restes_from_date TEXT,
                restes_from_meal_type TEXT,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(date, meal_type)
            );

            CREATE INDEX IF NOT EXISTS idx_meal_slots_date ON meal_slots(date);
            CREATE INDEX IF NOT EXISTS idx_meal_slots_dish ON meal_slots(dish_id);

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS saved_weeks (
                start_date TEXT PRIMARY KEY,
                saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS dish_image_cache (
                query_key TEXT PRIMARY KEY,
                images_json TEXT NOT NULL,
                cached_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        existing_dish_cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(dishes)").fetchall()
        }
        if "mealie_recipe_id" not in existing_dish_cols:
            conn.execute("ALTER TABLE dishes ADD COLUMN mealie_recipe_id TEXT")
        if "mealie_slug" not in existing_dish_cols:
            conn.execute("ALTER TABLE dishes ADD COLUMN mealie_slug TEXT")

        existing_cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(meal_slots)").fetchall()
        }
        if "restes_from_date" not in existing_cols:
            conn.execute("ALTER TABLE meal_slots ADD COLUMN restes_from_date TEXT")
        if "restes_from_meal_type" not in existing_cols:
            conn.execute("ALTER TABLE meal_slots ADD COLUMN restes_from_meal_type TEXT")

        existing_settings = conn.execute(
            "SELECT value FROM settings WHERE key = 'app_settings'"
        ).fetchone()
        if not existing_settings:
            cfg = default_settings()
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?)",
                ("app_settings", cfg.model_dump_json()),
            )

        dish_count = conn.execute("SELECT COUNT(*) AS cnt FROM dishes").fetchone()["cnt"]
        if dish_count == 0:
            for item in SEED_DISHES:
                cal = item.get("calories_est") or default_calories_for_richness(
                    item.get("richness", "equilibre")
                )
                conn.execute(
                    """
                    INSERT INTO dishes (
                        name, protein_type, main_veggie, veggie_level, starch_type,
                        richness, calories_est, is_quick, leftover_friendly, kid_friendly,
                        season, source, frequency, notes, active
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        item["name"],
                        item["protein_type"],
                        item["main_veggie"].lower(),
                        item["veggie_level"],
                        item["starch_type"],
                        item["richness"],
                        cal,
                        1 if item["is_quick"] else 0,
                        1 if item["leftover_friendly"] else 0,
                        1 if item["kid_friendly"] else 0,
                        item["season"],
                        item["source"],
                        item["frequency"],
                        item.get("notes", ""),
                    ),
                )


def load_settings(conn: sqlite3.Connection) -> SettingsModel:
    row = conn.execute(
        "SELECT value FROM settings WHERE key = 'app_settings'"
    ).fetchone()
    if not row:
        return default_settings()
    data = json.loads(row["value"])
    return SettingsModel.model_validate(data)


def save_settings(conn: sqlite3.Connection, settings: SettingsModel) -> SettingsModel:
    conn.execute(
        """
        INSERT INTO settings (key, value) VALUES ('app_settings', ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (settings.model_dump_json(),),
    )
    return settings


def fetch_dish_stats(
    conn: sqlite3.Connection, reference_date: str | None = None
) -> dict[int, tuple[str | None, int | None, int]]:
    ref_d = date.fromisoformat(reference_date) if reference_date else date.today()
    saved_rows = conn.execute("SELECT start_date FROM saved_weeks").fetchall()
    saved_mondays = {r["start_date"] for r in saved_rows}
    if not saved_mondays:
        return {}

    rows = conn.execute(
        """
        SELECT dish_id, date
        FROM meal_slots
        WHERE dish_id IS NOT NULL AND mode != 'restes' AND date <= ?
        ORDER BY date ASC
        """,
        (ref_d.isoformat(),),
    ).fetchall()

    counts: dict[int, int] = {}
    last_dates: dict[int, str] = {}
    for r in rows:
        d_obj = date.fromisoformat(r["date"])
        monday_str = (d_obj - timedelta(days=d_obj.weekday())).isoformat()
        if monday_str not in saved_mondays:
            continue
        did = int(r["dish_id"])
        counts[did] = counts.get(did, 0) + 1
        if did not in last_dates or r["date"] > last_dates[did]:
            last_dates[did] = r["date"]

    stats: dict[int, tuple[str | None, int | None, int]] = {}
    for did, cnt in counts.items():
        last_str = last_dates.get(did)
        days_since = (
            (ref_d - date.fromisoformat(last_str)).days if last_str else None
        )
        stats[did] = (last_str, days_since, cnt)
    return stats


def row_to_dish_out(
    row: sqlite3.Row,
    stats: dict[int, tuple[str | None, int | None, int]] | None = None,
) -> DishOut:
    dish_id = int(row["id"])
    last_cooked, days_since, times_cooked = (
        stats.get(dish_id, (None, None, 0)) if stats else (None, None, 0)
    )
    return DishOut(
        id=dish_id,
        name=row["name"],
        protein_type=row["protein_type"],
        main_veggie=row["main_veggie"],
        veggie_level=int(row["veggie_level"]),
        starch_type=row["starch_type"],
        richness=row["richness"],
        calories_est=int(row["calories_est"]),
        is_quick=bool(row["is_quick"]),
        leftover_friendly=bool(row["leftover_friendly"]),
        kid_friendly=bool(row["kid_friendly"]),
        season=row["season"],
        source=row["source"],
        frequency=row["frequency"],
        notes=row["notes"] or "",
        mealie_recipe_id=row["mealie_recipe_id"] if "mealie_recipe_id" in row.keys() else None,
        mealie_slug=row["mealie_slug"] if "mealie_slug" in row.keys() else None,
        active=bool(row["active"]),
        created_at=row["created_at"],
        last_cooked_date=last_cooked,
        days_since_cooked=days_since,
        times_cooked=times_cooked,
    )


def fetch_all_dishes(
    conn: sqlite3.Connection,
    include_inactive: bool = False,
    reference_date: str | None = None,
) -> list[DishOut]:
    stats = fetch_dish_stats(conn, reference_date=reference_date)
    query = "SELECT * FROM dishes"
    if not include_inactive:
        query += " WHERE active = 1"
    query += " ORDER BY source ASC, name COLLATE NOCASE ASC"
    rows = conn.execute(query).fetchall()
    return [row_to_dish_out(r, stats) for r in rows]


def fetch_dish_by_id(
    conn: sqlite3.Connection, dish_id: int, reference_date: str | None = None
) -> DishOut | None:
    row = conn.execute("SELECT * FROM dishes WHERE id = ?", (dish_id,)).fetchone()
    if not row:
        return None
    stats = fetch_dish_stats(conn, reference_date=reference_date)
    return row_to_dish_out(row, stats)

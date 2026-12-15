from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator

ProteinType = Literal["volaille", "viande_rouge", "porc", "poisson", "oeufs_vege"]
StarchType = Literal[
    "pates",
    "riz",
    "pommes_de_terre",
    "legumineuses",
    "pain_pate",
    "semoule_cereales",
    "aucun",
]
RichnessLevel = Literal["leger", "equilibre", "gourmand"]
SeasonType = Literal["toute_saison", "printemps_ete", "automne_hiver"]
SeasonalityMode = Literal["souple", "strict", "off"]
DishSource = Literal["maison", "idee"]
DishFrequency = Literal["favori", "normal", "occasionnel"]
MealType = Literal["midi", "soir"]
SlotMode = Literal["auto", "restes", "manuel", "vide"]

VALID_PROTEINS: tuple[str, ...] = ("volaille", "viande_rouge", "porc", "poisson", "oeufs_vege")

RICHNESS_DEFAULT_CALORIES: dict[str, int] = {
    "leger": 420,
    "equilibre": 560,
    "gourmand": 740,
}


def default_calories_for_richness(richness: str) -> int:
    return RICHNESS_DEFAULT_CALORIES.get(richness, 560)


class DishBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    protein_type: ProteinType = "volaille"
    main_veggie: str = Field(default="légumes variés", min_length=1, max_length=80)
    veggie_level: int = Field(default=2, ge=1, le=3)
    starch_type: StarchType = "aucun"
    richness: RichnessLevel = "equilibre"
    calories_est: Optional[int] = Field(default=None, ge=100, le=2000)
    is_quick: bool = True
    leftover_friendly: bool = True
    kid_friendly: bool = True
    season: SeasonType = "toute_saison"
    source: DishSource = "maison"
    frequency: DishFrequency = "normal"
    notes: str = Field(default="", max_length=500)
    mealie_recipe_id: Optional[str] = Field(default=None, max_length=120)
    mealie_slug: Optional[str] = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def ensure_calories_and_clean_strings(self) -> "DishBase":
        self.name = self.name.strip()
        self.main_veggie = (self.main_veggie or "aucun").strip().lower()
        self.notes = (self.notes or "").strip()
        if self.mealie_recipe_id is not None:
            self.mealie_recipe_id = self.mealie_recipe_id.strip() or None
        if self.mealie_slug is not None:
            self.mealie_slug = self.mealie_slug.strip() or None
        if self.calories_est is None:
            self.calories_est = default_calories_for_richness(self.richness)
        return self


class DishCreate(DishBase):
    pass


class DishUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    protein_type: Optional[ProteinType] = None
    main_veggie: Optional[str] = Field(default=None, min_length=1, max_length=80)
    veggie_level: Optional[int] = Field(default=None, ge=1, le=3)
    starch_type: Optional[StarchType] = None
    richness: Optional[RichnessLevel] = None
    calories_est: Optional[int] = Field(default=None, ge=100, le=2000)
    is_quick: Optional[bool] = None
    leftover_friendly: Optional[bool] = None
    kid_friendly: Optional[bool] = None
    season: Optional[SeasonType] = None
    source: Optional[DishSource] = None
    frequency: Optional[DishFrequency] = None
    notes: Optional[str] = Field(default=None, max_length=500)
    active: Optional[bool] = None
    mealie_recipe_id: Optional[str] = Field(default=None, max_length=120)
    mealie_slug: Optional[str] = Field(default=None, max_length=200)


class DishOut(DishBase):
    id: int
    calories_est: int
    active: bool = True
    created_at: Optional[str] = None
    last_cooked_date: Optional[str] = None
    days_since_cooked: Optional[int] = None
    times_cooked: int = 0


class BulkImportDishItem(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    protein_type: ProteinType = "volaille"
    main_veggie: str = "légumes variés"
    veggie_level: int = Field(default=2, ge=1, le=3)
    starch_type: StarchType = "aucun"
    richness: RichnessLevel = "equilibre"
    calories_est: Optional[int] = Field(default=None, ge=100, le=2000)
    is_quick: bool = True
    leftover_friendly: bool = True
    kid_friendly: bool = True
    season: SeasonType = "toute_saison"
    frequency: DishFrequency = "normal"
    notes: str = ""


class BulkImportRequest(BaseModel):
    dishes: list[BulkImportDishItem]
    source: DishSource = "maison"
    skip_duplicates: bool = True


class BulkImportResponse(BaseModel):
    created_count: int
    skipped_names: list[str]
    created_dishes: list[DishOut]


class MealSlotOut(BaseModel):
    date: str
    meal_type: MealType
    mode: SlotMode
    dish_id: Optional[int] = None
    dish: Optional[DishOut] = None
    custom_label: Optional[str] = None
    locked: bool = False
    is_default: bool = True
    inherited_from_date: Optional[str] = None
    inherited_from_meal_type: Optional[MealType] = None
    restes_from_date: Optional[str] = None
    restes_from_meal_type: Optional[MealType] = None
    has_leftover_dependents: bool = False


class MealSlotUpdate(BaseModel):
    date: str
    meal_type: MealType
    mode: SlotMode
    dish_id: Optional[int] = None
    custom_label: Optional[str] = None
    locked: Optional[bool] = None
    restes_from_date: Optional[str] = None
    restes_from_meal_type: Optional[MealType] = None


class RerollSlotRequest(BaseModel):
    date: str
    meal_type: MealType
    start_date: Optional[str] = None
    weeks: int = Field(default=1, ge=1, le=4)
    exclude_dish_ids: list[int] = Field(default_factory=list)


class SlotOverride(BaseModel):
    date: str
    meal_type: MealType
    mode: SlotMode
    dish_id: Optional[int] = None
    custom_label: Optional[str] = None
    locked: bool = False


class GenerateRequest(BaseModel):
    start_date: str
    weeks: int = Field(default=1, ge=1, le=4)
    slots_override: Optional[list[SlotOverride]] = None
    seed: Optional[int] = None


class SwapSlotsRequest(BaseModel):
    date_a: str
    meal_type_a: MealType
    date_b: str
    meal_type_b: MealType


class ResetWeekRequest(BaseModel):
    start_date: str
    weeks: int = Field(default=1, ge=1, le=4)
    include_locked: bool = False


class SavePlanRequest(BaseModel):
    start_date: str
    weeks: int = Field(default=1, ge=1, le=4)


class DiversitySummary(BaseModel):
    total_planned: int
    protein_counts: dict[str, int]
    unique_veggies: int
    veggies_list: list[str]
    unique_starches: int
    starch_counts: dict[str, int]
    avg_veggie_level: float
    avg_calories_est: int
    diversity_score: int
    warnings: list[str]


class WeekSummary(BaseModel):
    week_index: int
    start_date: str
    end_date: str
    summary: DiversitySummary
    is_saved: bool = False
    saved_at: Optional[str] = None


class PlanResponse(BaseModel):
    start_date: str
    weeks: int
    slots: list[MealSlotOut]
    weekly_summaries: list[WeekSummary]
    global_summary: DiversitySummary


class DishSuggestion(BaseModel):
    dish: DishOut
    score: int
    reasons: list[str]


class HouseholdSettings(BaseModel):
    adults: int = Field(default=2, ge=1, le=10)
    children: int = Field(default=2, ge=0, le=10)


class DayTemplate(BaseModel):
    midi: SlotMode = "vide"
    soir: SlotMode = "auto"


class RulesSettings(BaseModel):
    cooldown_days: int = Field(default=14, ge=0, le=60)
    max_red_meat_per_week: int = Field(default=2, ge=0, le=7)
    max_pork_per_week: int = Field(default=2, ge=0, le=7)
    min_vege_per_week: int = Field(default=1, ge=0, le=7)
    prefer_quick_weekdays: bool = True
    idea_ratio_percent: int = Field(default=30, ge=0, le=100)
    show_calories: bool = False
    balance_richness: bool = True
    seasonality_mode: SeasonalityMode = "souple"
    allowed_proteins: list[ProteinType] = Field(
        default_factory=lambda: ["volaille", "viande_rouge", "porc", "poisson", "oeufs_vege"]
    )

    @model_validator(mode="after")
    def ensure_allowed_proteins(self) -> "RulesSettings":
        seen: list[ProteinType] = []
        allowed_set = set(self.allowed_proteins)
        for p in VALID_PROTEINS:
            if p in allowed_set:
                seen.append(p)  # type: ignore[arg-type]
        if not seen:
            seen = list(VALID_PROTEINS)  # type: ignore[assignment]
        self.allowed_proteins = seen
        return self


class MealieSettings(BaseModel):
    enabled: bool = False
    internal_url: str = "http://mealie:9000"
    public_url: str = "http://localhost:9925"
    api_token: str = ""
    shopping_list_id: Optional[str] = None
    use_mealie_shopping: bool = True


class SettingsModel(BaseModel):
    household: HouseholdSettings = Field(default_factory=HouseholdSettings)
    default_template: dict[str, DayTemplate]
    rules: RulesSettings = Field(default_factory=RulesSettings)
    mealie: MealieSettings = Field(default_factory=MealieSettings)


class HistoryWeek(BaseModel):
    start_date: str
    end_date: str
    saved_at: Optional[str] = None
    slots: list[MealSlotOut]
    summary: DiversitySummary


class HistoryResponse(BaseModel):
    weeks: list[HistoryWeek]
    most_cooked: list[DishOut]
    not_cooked_recently: list[DishOut]


class ExportMealEntry(BaseModel):
    date: str
    meal_type: MealType
    mode: SlotMode
    title: str
    is_leftover: bool = False
    leftover_source_date: Optional[str] = None
    leftover_source_meal_type: Optional[MealType] = None
    cook_multiplier: int = 1
    portions: int = 0
    protein_type: Optional[ProteinType] = None
    main_veggie: Optional[str] = None
    custom_label: Optional[str] = None


class ExportDay(BaseModel):
    date: str
    midi: ExportMealEntry
    soir: ExportMealEntry


class ShoppingItem(BaseModel):
    id: str
    name: str
    category: str
    quantity_display: str
    total_portions: int
    dishes: list[str]


class ShoppingCategory(BaseModel):
    key: str
    label: str
    items: list[ShoppingItem]


class PlanExportResponse(BaseModel):
    start_date: str
    end_date: str
    weeks: int
    is_saved: bool
    adults: int
    children: int
    base_portions: int
    total_cooked_meals: int
    total_leftover_meals: int
    days: list[ExportDay]
    shopping_categories: list[ShoppingCategory]
    custom_notes: list[str]
    mealie_linked_count: int = 0
    mealie_ingredients_used: int = 0
    mealie_fallback_notice: Optional[str] = None


class MealieShoppingListSummary(BaseModel):
    id: str
    name: str


class MealieTestRequest(BaseModel):
    internal_url: Optional[str] = None
    api_token: Optional[str] = None


class MealieTestResponse(BaseModel):
    ok: bool
    user_label: Optional[str] = None
    shopping_lists: list[MealieShoppingListSummary] = Field(default_factory=list)
    message: str = ""


class MealieRecipeSummary(BaseModel):
    id: str
    slug: str
    name: str
    has_image: bool = False
    mealie_url: Optional[str] = None


class MealieAutoLinkResponse(BaseModel):
    linked_count: int
    total_unlinked_before: int
    linked_dishes: list[str] = Field(default_factory=list)


class MealieExportDishesResponse(BaseModel):
    created_count: int
    linked_existing_count: int
    failed_count: int = 0
    details: list[str] = Field(default_factory=list)


class MealieImportRecipesRequest(BaseModel):
    slugs: list[str]
    source: DishSource = "maison"


class MealieImportRecipesResponse(BaseModel):
    created_count: int
    linked_existing_count: int
    skipped_count: int
    created_dishes: list[DishOut] = Field(default_factory=list)


class MealieSyncPlanRequest(BaseModel):
    start_date: str
    weeks: int = Field(default=1, ge=1, le=4)


class MealieSyncPlanResponse(BaseModel):
    synced_entries: int
    skipped_entries: int
    message: str = ""


class MealieSyncShoppingRequest(BaseModel):
    start_date: str
    weeks: int = Field(default=1, ge=1, le=4)
    portions: Optional[int] = Field(default=None, ge=1, le=20)
    shopping_list_id: Optional[str] = None


class MealieSyncShoppingResponse(BaseModel):
    synced_recipes: int
    skipped_unlinked: int
    shopping_list_id: str
    message: str = ""

export type ProteinType =
  | 'volaille'
  | 'viande_rouge'
  | 'porc'
  | 'poisson'
  | 'oeufs_vege';
export type StarchType =
  | 'pates'
  | 'riz'
  | 'pommes_de_terre'
  | 'legumineuses'
  | 'pain_pate'
  | 'semoule_cereales'
  | 'aucun';
export type RichnessLevel = 'leger' | 'equilibre' | 'gourmand';
export type SeasonType = 'toute_saison' | 'printemps_ete' | 'automne_hiver';
export type SeasonalityMode = 'souple' | 'strict' | 'off';
export type DishSource = 'maison' | 'idee';
export type DishFrequency = 'favori' | 'normal' | 'occasionnel';
export type MealType = 'midi' | 'soir';
export type SlotMode = 'auto' | 'restes' | 'manuel' | 'vide';

export interface Dish {
  id: number;
  name: string;
  protein_type: ProteinType;
  main_veggie: string;
  veggie_level: number;
  starch_type: StarchType;
  richness: RichnessLevel;
  calories_est: number;
  is_quick: boolean;
  leftover_friendly: boolean;
  kid_friendly: boolean;
  season: SeasonType;
  source: DishSource;
  frequency: DishFrequency;
  notes: string;
  mealie_recipe_id?: string | null;
  mealie_slug?: string | null;
  active: boolean;
  created_at?: string | null;
  last_cooked_date?: string | null;
  days_since_cooked?: number | null;
  times_cooked: number;
}

export interface DishPayload {
  name: string;
  protein_type: ProteinType;
  main_veggie: string;
  veggie_level: number;
  starch_type: StarchType;
  richness: RichnessLevel;
  calories_est?: number | null;
  is_quick: boolean;
  leftover_friendly: boolean;
  kid_friendly: boolean;
  season: SeasonType;
  source: DishSource;
  frequency: DishFrequency;
  notes: string;
  mealie_recipe_id?: string | null;
  mealie_slug?: string | null;
}

export interface MealSlot {
  date: string;
  meal_type: MealType;
  mode: SlotMode;
  dish_id: number | null;
  dish: Dish | null;
  custom_label: string | null;
  locked: boolean;
  is_default: boolean;
  inherited_from_date?: string | null;
  inherited_from_meal_type?: MealType | null;
  restes_from_date?: string | null;
  restes_from_meal_type?: MealType | null;
  has_leftover_dependents?: boolean;
}

export interface DiversitySummary {
  total_planned: number;
  protein_counts: Record<ProteinType, number>;
  unique_veggies: number;
  veggies_list: string[];
  unique_starches: number;
  starch_counts: Record<string, number>;
  avg_veggie_level: number;
  avg_calories_est: number;
  diversity_score: number;
  warnings: string[];
}

export interface WeekSummary {
  week_index: number;
  start_date: string;
  end_date: string;
  summary: DiversitySummary;
  is_saved: boolean;
  saved_at?: string | null;
}

export interface PlanResponse {
  start_date: string;
  weeks: number;
  slots: MealSlot[];
  weekly_summaries: WeekSummary[];
  global_summary: DiversitySummary;
}

export interface DishSuggestion {
  dish: Dish;
  score: number;
  reasons: string[];
}

export interface DayTemplate {
  midi: SlotMode;
  soir: SlotMode;
}

export interface RulesSettings {
  cooldown_days: number;
  max_red_meat_per_week: number;
  max_pork_per_week: number;
  min_vege_per_week: number;
  prefer_quick_weekdays: boolean;
  idea_ratio_percent: number;
  show_calories: boolean;
  balance_richness: boolean;
  seasonality_mode: SeasonalityMode;
  allowed_proteins?: ProteinType[];
}

export interface MealieSettings {
  enabled: boolean;
  internal_url: string;
  public_url: string;
  api_token: string;
  shopping_list_id?: string | null;
  use_mealie_shopping: boolean;
}

export interface SettingsModel {
  household: {
    adults: number;
    children: number;
  };
  default_template: Record<string, DayTemplate>;
  rules: RulesSettings;
  mealie?: MealieSettings;
}

export interface MealieShoppingListSummary {
  id: string;
  name: string;
}

export interface MealieTestResponse {
  ok: boolean;
  user_label?: string | null;
  shopping_lists: MealieShoppingListSummary[];
  message: string;
}

export interface MealieRecipeSummary {
  id: string;
  slug: string;
  name: string;
  has_image: boolean;
  mealie_url?: string | null;
}

export interface MealieAutoLinkResponse {
  linked_count: number;
  total_unlinked_before: number;
  linked_dishes: string[];
}

export interface MealieExportDishesResponse {
  created_count: number;
  linked_existing_count: number;
  failed_count: number;
  details: string[];
}

export interface MealieImportRecipesResponse {
  created_count: number;
  linked_existing_count: number;
  skipped_count: number;
  created_dishes: Dish[];
}

export interface MealieSyncPlanResponse {
  synced_entries: number;
  skipped_entries: number;
  message: string;
}

export interface MealieSyncShoppingResponse {
  synced_recipes: number;
  skipped_unlinked: number;
  shopping_list_id: string;
  message: string;
}

export interface HistoryWeek {
  start_date: string;
  end_date: string;
  saved_at?: string | null;
  slots: MealSlot[];
  summary: DiversitySummary;
}

export interface HistoryResponse {
  weeks: HistoryWeek[];
  most_cooked: Dish[];
  not_cooked_recently: Dish[];
}

export interface ExportMealEntry {
  date: string;
  meal_type: MealType;
  mode: SlotMode;
  title: string;
  is_leftover: boolean;
  leftover_source_date?: string | null;
  leftover_source_meal_type?: MealType | null;
  cook_multiplier: number;
  portions: number;
  protein_type?: ProteinType | null;
  main_veggie?: string | null;
  custom_label?: string | null;
}

export interface ExportDay {
  date: string;
  midi: ExportMealEntry;
  soir: ExportMealEntry;
}

export interface ShoppingItem {
  id: string;
  name: string;
  category: string;
  quantity_display: string;
  total_portions: number;
  dishes: string[];
}

export interface ShoppingCategory {
  key: string;
  label: string;
  items: ShoppingItem[];
}

export interface PlanExportResponse {
  start_date: string;
  end_date: string;
  weeks: number;
  is_saved: boolean;
  adults: number;
  children: number;
  base_portions: number;
  total_cooked_meals: number;
  total_leftover_meals: number;
  days: ExportDay[];
  shopping_categories: ShoppingCategory[];
  custom_notes: string[];
  mealie_linked_count?: number;
  mealie_ingredients_used?: number;
  mealie_fallback_notice?: string | null;
}

import type {
  Dish,
  DishPayload,
  DishSuggestion,
  HistoryResponse,
  MealSlot,
  MealType,
  PlanExportResponse,
  PlanResponse,
  SettingsModel,
  SlotMode,
} from './types';

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: {
      'Content-Type': 'application/json',
      ...(options?.headers || {}),
    },
    ...options,
  });
  if (!res.ok) {
    let msg = `Erreur ${res.status}`;
    try {
      const data = await res.json();
      if (data?.detail) msg = String(data.detail);
    } catch {
      // ignore json parse failure
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getSettings(): Promise<SettingsModel> {
    return request<SettingsModel>('/api/settings');
  },
  updateSettings(payload: SettingsModel): Promise<SettingsModel> {
    return request<SettingsModel>('/api/settings', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },
  listDishes(params?: {
    q?: string;
    protein_type?: string;
    source?: string;
    is_quick?: boolean;
  }): Promise<Dish[]> {
    const sp = new URLSearchParams();
    if (params?.q) sp.set('q', params.q);
    if (params?.protein_type) sp.set('protein_type', params.protein_type);
    if (params?.source) sp.set('source', params.source);
    if (params?.is_quick !== undefined) sp.set('is_quick', String(params.is_quick));
    const qs = sp.toString();
    return request<Dish[]>(`/api/dishes${qs ? `?${qs}` : ''}`);
  },
  createDish(payload: DishPayload): Promise<Dish> {
    return request<Dish>('/api/dishes', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
  updateDish(id: number, payload: Partial<DishPayload>): Promise<Dish> {
    return request<Dish>(`/api/dishes/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },
  deleteDish(id: number): Promise<{ deleted: boolean }> {
    return request<{ deleted: boolean }>(`/api/dishes/${id}`, {
      method: 'DELETE',
    });
  },
  getDishPreviewImages(query: string): Promise<{
    query: string;
    images: Array<{ url: string; title: string }>;
    search_url: string;
    marmiton_url?: string;
  }> {
    return request(
      `/api/dishes/preview-image?q=${encodeURIComponent(query)}`
    );
  },
  bulkImportDishes(
    dishes: Partial<DishPayload>[],
    source: 'maison' | 'idee' = 'maison'
  ): Promise<{ created_count: number; skipped_names: string[]; created_dishes: Dish[] }> {
    return request('/api/dishes/bulk-import', {
      method: 'POST',
      body: JSON.stringify({ dishes, source, skip_duplicates: true }),
    });
  },
  getPlan(startDate: string, weeks: number): Promise<PlanResponse> {
    return request<PlanResponse>(
      `/api/plans?start_date=${encodeURIComponent(startDate)}&weeks=${weeks}`
    );
  },
  generatePlan(payload: {
    start_date: string;
    weeks: number;
    slots_override?: Array<{
      date: string;
      meal_type: MealType;
      mode: SlotMode;
      dish_id?: number | null;
      custom_label?: string | null;
      locked: boolean;
    }>;
    seed?: number;
  }): Promise<PlanResponse> {
    return request<PlanResponse>('/api/plans/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
  updateSlot(payload: {
    date: string;
    meal_type: MealType;
    mode: SlotMode;
    dish_id?: number | null;
    custom_label?: string | null;
    locked?: boolean;
    restes_from_date?: string | null;
    restes_from_meal_type?: MealType | null;
  }): Promise<MealSlot> {
    return request<MealSlot>('/api/plans/slot', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },
  rerollSlot(payload: {
    date: string;
    meal_type: MealType;
    start_date?: string;
    weeks?: number;
    exclude_dish_ids?: number[];
  }): Promise<PlanResponse> {
    return request<PlanResponse>('/api/plans/reroll-slot', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
  swapSlots(payload: {
    date_a: string;
    meal_type_a: MealType;
    date_b: string;
    meal_type_b: MealType;
  }): Promise<{ swapped: boolean }> {
    return request<{ swapped: boolean }>('/api/plans/swap', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
  savePlan(start_date: string, weeks: number): Promise<PlanResponse> {
    return request<PlanResponse>('/api/plans/save', {
      method: 'POST',
      body: JSON.stringify({ start_date, weeks }),
    });
  },
  exportPlan(
    startDate: string,
    weeks = 1,
    portions?: number
  ): Promise<PlanExportResponse> {
    const sp = new URLSearchParams({
      start_date: startDate,
      weeks: String(weeks),
    });
    if (portions !== undefined) {
      sp.set('portions', String(portions));
    }
    return request<PlanExportResponse>(`/api/plans/export?${sp.toString()}`);
  },
  resetWeek(
    start_date: string,
    weeks: number,
    includeLocked = false
  ): Promise<PlanResponse> {
    return request<PlanResponse>('/api/plans/reset-week', {
      method: 'POST',
      body: JSON.stringify({ start_date, weeks, include_locked: includeLocked }),
    });
  },
  getSuggestions(params: {
    date: string;
    meal_type: MealType;
    start_date: string;
    weeks: number;
  }): Promise<DishSuggestion[]> {
    const sp = new URLSearchParams({
      date: params.date,
      meal_type: params.meal_type,
      start_date: params.start_date,
      weeks: String(params.weeks),
    });
    return request<DishSuggestion[]>(`/api/plans/suggestions?${sp.toString()}`);
  },
  getHistory(limitWeeks = 12): Promise<HistoryResponse> {
    return request<HistoryResponse>(`/api/plans/history?limit_weeks=${limitWeeks}`);
  },
  deleteHistoryWeek(
    startDate: string,
    clearSlots = true
  ): Promise<{ deleted: boolean; start_date: string }> {
    return request<{ deleted: boolean; start_date: string }>(
      `/api/plans/history/${encodeURIComponent(startDate)}?clear_slots=${clearSlots}`,
      { method: 'DELETE' }
    );
  },
};

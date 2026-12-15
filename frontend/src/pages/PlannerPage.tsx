import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  BookmarkCheck,
  Calendar,
  Check,
  ChevronLeft,
  ChevronRight,
  RotateCcw,
  ShoppingBasket,
  Sparkles,
  Wand2,
} from 'lucide-react';
import { api } from '../api';
import { DiversitySummaryCard } from '../components/DiversitySummaryCard';
import { DishPhotoModal } from '../components/DishPhotoModal';
import { DishPickerModal } from '../components/DishPickerModal';
import { LeftoverPickerModal } from '../components/LeftoverPickerModal';
import { MenuExportModal } from '../components/MenuExportModal';
import { SlotCard } from '../components/SlotCard';
import {
  addDaysIso,
  formatFrenchDayShort,
  formatFrenchWeekRange,
  formatIsoDate,
  getMondayOfWeek,
} from '../labels';
import type {
  Dish,
  MealSlot,
  MealType,
  PlanResponse,
  SettingsModel,
  SlotMode,
} from '../types';

interface Props {
  settings: SettingsModel;
}

export const PlannerPage: React.FC<Props> = ({ settings }) => {
  const [startDate, setStartDate] = useState<string>(() =>
    formatIsoDate(getMondayOfWeek(new Date()))
  );
  const [weeks, setWeeks] = useState<number>(1);
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [generating, setGenerating] = useState<boolean>(false);
  const [saving, setSaving] = useState<boolean>(false);
  const [saveToast, setSaveToast] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [pickerSlot, setPickerSlot] = useState<MealSlot | null>(null);
  const [leftoverPickerSlot, setLeftoverPickerSlot] = useState<MealSlot | null>(null);
  const [photoTarget, setPhotoTarget] = useState<{
    id?: number;
    name: string;
  } | null>(null);
  const [exportTarget, setExportTarget] = useState<{
    startDate: string;
    weeks: number;
  } | null>(null);
  const [swapSource, setSwapSource] = useState<MealSlot | null>(null);
  const [rerollingKey, setRerollingKey] = useState<string | null>(null);
  const rerollHistoryRef = useRef<Record<string, number[]>>({});

  const fetchPlan = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getPlan(startDate, weeks);
      setPlan(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Impossible de charger le menu');
    } finally {
      setLoading(false);
    }
  }, [startDate, weeks]);

  useEffect(() => {
    fetchPlan();
  }, [fetchPlan]);

  const hasPopulatedDishes = useMemo(
    () =>
      plan?.slots.some(
        (s) => s.mode === 'auto' && s.dish_id !== null
      ) ?? false,
    [plan]
  );

  const hasAnyPlannedMeal = useMemo(
    () =>
      plan?.slots.some(
        (s) => s.dish_id !== null || Boolean(s.custom_label?.trim())
      ) ?? false,
    [plan]
  );

  const allPlannedWeeksSaved = useMemo(() => {
    if (!plan) return false;
    const activeWeeks = plan.weekly_summaries.filter(
      (ws) => ws.summary.total_planned > 0
    );
    return activeWeeks.length > 0 && activeWeeks.every((ws) => ws.is_saved);
  }, [plan]);

  const handleSavePlan = async () => {
    if (!plan) return;
    setSaving(true);
    setError(null);
    setSaveToast(false);
    try {
      const updated = await api.savePlan(startDate, weeks);
      setPlan(updated);
      setSaveToast(true);
      setTimeout(() => setSaveToast(false), 3000);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Erreur lors de l'enregistrement"
      );
    } finally {
      setSaving(false);
    }
  };

  const handleGenerate = async () => {
    if (!plan) return;
    setGenerating(true);
    setError(null);
    setSwapSource(null);
    try {
      const seed = Math.floor(Math.random() * 1_000_000);
      const updated = await api.generatePlan({
        start_date: startDate,
        weeks,
        seed,
      });
      setPlan(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur lors de la génération');
    } finally {
      setGenerating(false);
    }
  };

  const handleReset = async () => {
    const hasLockedOrSaved =
      plan?.slots.some((s) => s.locked) ||
      plan?.weekly_summaries.some((ws) => ws.is_saved);
    if (
      hasLockedOrSaved &&
      !window.confirm(
        'Vider tous les repas affichés (y compris les cadenas et la semaine enregistrée) ?'
      )
    ) {
      return;
    }
    setGenerating(true);
    setSwapSource(null);
    try {
      const updated = await api.resetWeek(startDate, weeks, true);
      setPlan(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur lors de la réinitialisation');
    } finally {
      setGenerating(false);
    }
  };

  const handleChangeMode = async (slot: MealSlot, newMode: SlotMode) => {
    setError(null);
    if (newMode === 'restes') {
      setLeftoverPickerSlot(slot);
      return;
    }
    try {
      await api.updateSlot({
        date: slot.date,
        meal_type: slot.meal_type,
        mode: newMode,
        dish_id: newMode === 'auto' ? slot.dish_id : null,
        custom_label: null,
        locked: newMode === 'vide' ? false : slot.locked,
      });
      await fetchPlan();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur lors de la modification');
    }
  };

  const handleSelectLeftoverSource = async (
    targetSlot: MealSlot,
    sourceDate: string | null,
    sourceMealType: MealType | null
  ) => {
    setLeftoverPickerSlot(null);
    setError(null);
    try {
      await api.updateSlot({
        date: targetSlot.date,
        meal_type: targetSlot.meal_type,
        mode: 'restes',
        restes_from_date: sourceDate,
        restes_from_meal_type: sourceMealType,
        locked: false,
      });
      await fetchPlan();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur lors du choix des restes');
    }
  };

  const handleRerollSlot = async (slot: MealSlot) => {
    const key = `${slot.date}-${slot.meal_type}`;
    setRerollingKey(key);
    setError(null);
    try {
      const prevExcluded = rerollHistoryRef.current[key] || [];
      const nextExcluded =
        slot.dish_id && !prevExcluded.includes(slot.dish_id)
          ? [...prevExcluded, slot.dish_id].slice(-8)
          : prevExcluded;
      rerollHistoryRef.current[key] = nextExcluded;

      const updated = await api.rerollSlot({
        date: slot.date,
        meal_type: slot.meal_type,
        start_date: startDate,
        weeks,
        exclude_dish_ids: nextExcluded,
      });
      setPlan(updated);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Erreur lors du tirage d’un autre plat'
      );
    } finally {
      setRerollingKey(null);
    }
  };

  const handleToggleLock = async (slot: MealSlot) => {
    try {
      await api.updateSlot({
        date: slot.date,
        meal_type: slot.meal_type,
        mode: slot.mode,
        dish_id: slot.dish_id,
        custom_label: slot.custom_label,
        locked: !slot.locked,
      });
      await fetchPlan();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur de verrouillage');
    }
  };

  const handleClearSlot = async (slot: MealSlot) => {
    try {
      await api.updateSlot({
        date: slot.date,
        meal_type: slot.meal_type,
        mode: slot.mode === 'manuel' ? (slot.dish_id ? 'auto' : 'vide') : slot.mode,
        dish_id: null,
        custom_label: null,
        locked: false,
      });
      await fetchPlan();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur lors de la suppression');
    }
  };

  const handleSelectDish = async (slot: MealSlot, dish: Dish) => {
    setPickerSlot(null);
    try {
      await api.updateSlot({
        date: slot.date,
        meal_type: slot.meal_type,
        mode: slot.mode === 'manuel' ? 'manuel' : 'auto',
        dish_id: dish.id,
        custom_label: null,
        locked: true,
      });
      await fetchPlan();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur lors du choix du plat');
    }
  };

  const handleSetCustomLabel = async (slot: MealSlot, label: string) => {
    setPickerSlot(null);
    try {
      await api.updateSlot({
        date: slot.date,
        meal_type: slot.meal_type,
        mode: 'manuel',
        dish_id: null,
        custom_label: label,
        locked: true,
      });
      await fetchPlan();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur lors de la saisie libre');
    }
  };

  const handleStartOrFinishSwap = async (slot: MealSlot) => {
    if (!swapSource) {
      setSwapSource(slot);
      return;
    }
    if (
      swapSource.date === slot.date &&
      swapSource.meal_type === slot.meal_type
    ) {
      setSwapSource(null);
      return;
    }
    try {
      await api.swapSlots({
        date_a: swapSource.date,
        meal_type_a: swapSource.meal_type,
        date_b: slot.date,
        meal_type_b: slot.meal_type,
      });
      setSwapSource(null);
      await fetchPlan();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur lors de l'échange");
      setSwapSource(null);
    }
  };

  const shiftWeek = (deltaWeeks: number) => {
    setSwapSource(null);
    setStartDate((prev) => addDaysIso(prev, deltaWeeks * 7));
  };

  const goThisWeek = () => {
    setSwapSource(null);
    setStartDate(formatIsoDate(getMondayOfWeek(new Date())));
  };

  const todayIso = formatIsoDate(new Date());
  const currentWeekMonday = formatIsoDate(getMondayOfWeek(new Date()));
  const isCurrentWeek = startDate === currentWeekMonday;

  // Group slots into weeks -> 7 days -> {midi, soir}
  const weekBlocks = useMemo(() => {
    if (!plan) return [];
    const blocks = [];
    for (let w = 0; w < plan.weeks; w++) {
      const wStart = addDaysIso(plan.start_date, w * 7);
      const days = [];
      for (let d = 0; d < 7; d++) {
        const dIso = addDaysIso(wStart, d);
        const midi = plan.slots.find(
          (s) => s.date === dIso && s.meal_type === 'midi'
        );
        const soir = plan.slots.find(
          (s) => s.date === dIso && s.meal_type === 'soir'
        );
        days.push({ date: dIso, midi, soir });
      }
      const summary = plan.weekly_summaries.find((ws) => ws.week_index === w);
      blocks.push({
        weekIndex: w,
        startDate: wStart,
        days,
        summary: summary?.summary,
        isSaved: summary?.is_saved ?? false,
      });
    }
    return blocks;
  }, [plan]);

  return (
    <div className="space-y-5">
      {/* Top Toolbar */}
      <div className="bg-white border border-warmborder rounded-2xl p-4 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        {/* Week Navigator */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => shiftWeek(-weeks)}
            className="p-2 rounded-xl border border-warmborder hover:bg-linen text-charcoal transition"
            title={weeks > 1 ? `${weeks} semaines précédentes` : 'Semaine précédente'}
          >
            <ChevronLeft className="w-4 h-4" />
          </button>

          <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-linen border border-warmborder">
            <Calendar className="w-4 h-4 text-terracotta" />
            <span className="text-sm font-semibold text-charcoal">
              {formatFrenchWeekRange(startDate, weeks)}
            </span>
          </div>

          <button
            type="button"
            onClick={() => shiftWeek(weeks)}
            className="p-2 rounded-xl border border-warmborder hover:bg-linen text-charcoal transition"
            title={weeks > 1 ? `${weeks} semaines suivantes` : 'Semaine suivante'}
          >
            <ChevronRight className="w-4 h-4" />
          </button>

          {!isCurrentWeek && (
            <button
              type="button"
              onClick={goThisWeek}
              title="Revenir à la semaine en cours"
              className="px-3 py-2 rounded-xl text-xs font-medium border border-warmborder hover:bg-linen text-stone-700 transition"
            >
              Cette semaine
            </button>
          )}
        </div>

        {/* Horizon + Generate CTA */}
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center bg-linen p-1 rounded-xl border border-warmborder">
            {[1, 2, 3, 4].map((w) => (
              <button
                key={w}
                type="button"
                onClick={() => setWeeks(w)}
                className={`px-2.5 py-1 rounded-lg text-xs font-medium transition ${
                  weeks === w
                    ? 'bg-white text-charcoal shadow-sm'
                    : 'text-stone-500 hover:text-charcoal'
                }`}
              >
                {w} sem
              </button>
            ))}
          </div>

          {hasAnyPlannedMeal && (
            <button
              type="button"
              onClick={handleReset}
              disabled={generating || saving}
              title="Vider tous les repas de la période affichée"
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-medium border border-warmborder text-stone-600 hover:bg-stone-100 transition"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Vider
            </button>
          )}

          {hasAnyPlannedMeal && (
            <button
              type="button"
              onClick={handleSavePlan}
              disabled={saving || generating}
              title="Enregistrer ce menu dans l'historique"
              className={`inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl text-xs font-semibold shadow-sm transition ${
                allPlannedWeeksSaved
                  ? 'bg-sage-soft text-sage border border-sage/40 hover:bg-sage/15'
                  : 'bg-sage text-white hover:bg-sage/90'
              }`}
            >
              {allPlannedWeeksSaved ? (
                <>
                  <Check className="w-4 h-4" />
                  {saving ? 'Enregistrement...' : 'Enregistré'}
                </>
              ) : (
                <>
                  <BookmarkCheck className="w-4 h-4" />
                  {saving ? 'Enregistrement...' : 'Enregistrer le menu'}
                </>
              )}
            </button>
          )}

          {allPlannedWeeksSaved && (
            <button
              type="button"
              onClick={() => setExportTarget({ startDate, weeks })}
              title="Exporter le menu vertical et la liste de courses"
              className="inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl text-xs font-semibold border border-terracotta/40 bg-terracotta-soft text-terracotta hover:bg-terracotta hover:text-white shadow-sm transition"
            >
              <ShoppingBasket className="w-4 h-4" />
              Menu &amp; Courses
            </button>
          )}

          <button
            type="button"
            onClick={handleGenerate}
            disabled={generating || loading}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold bg-terracotta text-white hover:bg-terracotta-hover shadow-sm disabled:opacity-50 transition"
          >
            {hasPopulatedDishes ? (
              <>
                <Sparkles className="w-4 h-4" />
                {generating ? 'Génération...' : 'Régénérer (hors cadenas)'}
              </>
            ) : (
              <>
                <Wand2 className="w-4 h-4" />
                {generating ? 'Génération...' : 'Générer le menu'}
              </>
            )}
          </button>
        </div>
      </div>

      {saveToast && (
        <div className="bg-sage-soft border border-sage/30 text-sage rounded-xl px-4 py-2.5 text-xs font-semibold flex items-center gap-2">
          <Check className="w-4 h-4 shrink-0" />
          Menu enregistré dans l’historique !
        </div>
      )}

      {/* Swap notice banner */}
      {swapSource && (
        <div className="bg-terracotta-soft border border-terracotta/40 text-terracotta rounded-xl px-4 py-2.5 flex items-center justify-between text-xs font-medium">
          <span>
            Mode échange actif : cliquez sur un autre créneau pour échanger avec{' '}
            <strong>{swapSource.dish?.name || swapSource.custom_label || 'ce repas'}</strong>.
          </span>
          <button
            type="button"
            onClick={() => setSwapSource(null)}
            className="underline ml-3"
          >
            Annuler
          </button>
        </div>
      )}

      {/* Subtle mode helper */}
      <div className="text-xs text-stone-500 flex flex-wrap items-center gap-x-4 gap-y-1 px-1">
        <span>
          Astuce : cliquez sur <strong>Auto / Restes / Libre / Vide</strong> sur chaque
          repas avant de générer.
        </span>
        <span>
          Verrouillez (cadenas) vos plats préférés avant de cliquer sur{' '}
          <strong>Régénérer</strong>.
        </span>
      </div>

      {error && (
        <div className="bg-rose-50 border border-rose-200 text-rose-700 text-sm rounded-xl p-3.5">
          {error}
        </div>
      )}

      {loading && !plan ? (
        <div className="text-center py-16 text-stone-500 text-sm">
          Chargement du planning...
        </div>
      ) : (
        <div className="space-y-8">
          {weekBlocks.map((block) => (
            <section key={block.startDate} className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 px-1">
                {weeks > 1 ? (
                  <h2 className="font-semibold text-sm text-charcoal">
                    Semaine {block.weekIndex + 1} — {formatFrenchWeekRange(block.startDate)}
                  </h2>
                ) : (
                  <span />
                )}
                {block.summary && block.summary.total_planned > 0 && (
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`text-[11px] font-medium px-2.5 py-0.5 rounded-full border ${
                        block.isSaved
                          ? 'bg-sage-soft text-sage border-sage/30'
                          : 'bg-stone-100 text-stone-600 border-stone-200'
                      }`}
                    >
                      {block.isSaved
                        ? 'Enregistré dans l’historique'
                        : 'Brouillon non enregistré'}
                    </span>
                    {weeks > 1 && block.isSaved && (
                      <button
                        type="button"
                        onClick={() =>
                          setExportTarget({
                            startDate: block.startDate,
                            weeks: 1,
                          })
                        }
                        className="inline-flex items-center gap-1 text-[11px] font-semibold px-2.5 py-0.5 rounded-full border border-terracotta/40 bg-terracotta-soft text-terracotta hover:bg-terracotta hover:text-white transition"
                      >
                        <ShoppingBasket className="w-3 h-3" />
                        Menu &amp; Courses
                      </button>
                    )}
                  </div>
                )}
              </div>

              {/* 7-day grid */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 2xl:grid-cols-7 gap-3">
                {block.days.map((day) => {
                  const isToday = day.date === todayIso;
                  return (
                    <div
                      key={day.date}
                      className={`rounded-2xl border p-2.5 space-y-2.5 min-w-0 ${
                        isToday
                          ? 'bg-terracotta-soft/30 border-terracotta/50'
                          : 'bg-white/60 border-warmborder'
                      }`}
                    >
                      <div className="flex items-center justify-between px-1">
                        <span
                          className={`text-xs font-bold ${
                            isToday ? 'text-terracotta' : 'text-charcoal'
                          }`}
                        >
                          {formatFrenchDayShort(day.date)}
                        </span>
                        {isToday && (
                          <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-terracotta text-white">
                            Aujourd’hui
                          </span>
                        )}
                      </div>

                      {day.midi && (
                        <SlotCard
                          slot={day.midi}
                          showCalories={settings.rules.show_calories}
                          isSwapSource={
                            swapSource?.date === day.midi.date &&
                            swapSource?.meal_type === 'midi'
                          }
                          hasActiveSwap={Boolean(swapSource)}
                          rerolling={rerollingKey === `${day.midi.date}-midi`}
                          onChangeMode={handleChangeMode}
                          onOpenPicker={setPickerSlot}
                          onOpenLeftoverPicker={setLeftoverPickerSlot}
                          onOpenPhotoPreview={(name, id) =>
                            setPhotoTarget({ id, name })
                          }
                          onRerollSlot={handleRerollSlot}
                          onToggleLock={handleToggleLock}
                          onStartOrFinishSwap={handleStartOrFinishSwap}
                          onClearSlot={handleClearSlot}
                          onSetCustomLabel={handleSetCustomLabel}
                        />
                      )}

                      {day.soir && (
                        <SlotCard
                          slot={day.soir}
                          showCalories={settings.rules.show_calories}
                          isSwapSource={
                            swapSource?.date === day.soir.date &&
                            swapSource?.meal_type === 'soir'
                          }
                          hasActiveSwap={Boolean(swapSource)}
                          rerolling={rerollingKey === `${day.soir.date}-soir`}
                          onChangeMode={handleChangeMode}
                          onOpenPicker={setPickerSlot}
                          onOpenLeftoverPicker={setLeftoverPickerSlot}
                          onOpenPhotoPreview={(name, id) =>
                            setPhotoTarget({ id, name })
                          }
                          onRerollSlot={handleRerollSlot}
                          onToggleLock={handleToggleLock}
                          onStartOrFinishSwap={handleStartOrFinishSwap}
                          onClearSlot={handleClearSlot}
                          onSetCustomLabel={handleSetCustomLabel}
                        />
                      )}
                    </div>
                  );
                })}
              </div>

              {block.summary && (
                <DiversitySummaryCard
                  title={
                    weeks > 1
                      ? `Équilibre de la semaine ${block.weekIndex + 1}`
                      : 'Équilibre de la semaine'
                  }
                  summary={block.summary}
                  showCalories={settings.rules.show_calories}
                  allowedProteins={settings.rules.allowed_proteins}
                />
              )}
            </section>
          ))}

          {weeks > 1 && plan && (
            <DiversitySummaryCard
              title={`Bilan global sur ${weeks} semaines`}
              summary={plan.global_summary}
              showCalories={settings.rules.show_calories}
              allowedProteins={settings.rules.allowed_proteins}
            />
          )}
        </div>
      )}

      <DishPickerModal
        slot={pickerSlot}
        startDate={startDate}
        weeks={weeks}
        onClose={() => setPickerSlot(null)}
        onSelectDish={handleSelectDish}
        onSetCustomLabel={handleSetCustomLabel}
      />

      <LeftoverPickerModal
        slot={leftoverPickerSlot}
        allSlots={plan?.slots || []}
        onClose={() => setLeftoverPickerSlot(null)}
        onSelectSource={handleSelectLeftoverSource}
      />

      <DishPhotoModal
        dishId={photoTarget?.id ?? null}
        dishName={photoTarget?.name ?? null}
        onClose={() => setPhotoTarget(null)}
      />

      <MenuExportModal
        startDate={exportTarget?.startDate ?? null}
        weeks={exportTarget?.weeks ?? 1}
        mealieEnabled={Boolean(settings.mealie?.enabled)}
        onClose={() => setExportTarget(null)}
      />
    </div>
  );
};

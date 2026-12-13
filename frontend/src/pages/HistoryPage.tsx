import React, { useCallback, useEffect, useState } from 'react';
import {
  CalendarDays,
  Flame,
  History,
  ShoppingBasket,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { api } from '../api';
import { MenuExportModal } from '../components/MenuExportModal';
import {
  formatFrenchDayShort,
  formatFrenchWeekRange,
  PROTEIN_COLORS,
  PROTEIN_LABELS,
} from '../labels';
import type { HistoryResponse, MealSlot } from '../types';

export const HistoryPage: React.FC = () => {
  const [data, setData] = useState<HistoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [exportWeekStart, setExportWeekStart] = useState<string | null>(null);

  const loadHistory = useCallback(() => {
    setLoading(true);
    api
      .getHistory(12)
      .then(setData)
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const handleDeleteWeek = async (startDate: string) => {
    if (
      !window.confirm(
        `Supprimer la semaine du ${formatFrenchWeekRange(startDate)} de l’historique (et vider son planning) ?`
      )
    ) {
      return;
    }
    await api.deleteHistoryWeek(startDate, true);
    loadHistory();
  };

  const handleRemoveSlot = async (slot: MealSlot) => {
    await api.updateSlot({
      date: slot.date,
      meal_type: slot.meal_type,
      mode: 'vide',
      dish_id: null,
      custom_label: null,
      locked: false,
    });
    loadHistory();
  };

  if (loading) {
    return (
      <div className="text-center py-12 text-sm text-stone-500">
        Chargement de l’historique...
      </div>
    );
  }

  if (!data) return null;

  return (
    <div className="space-y-6">
      {/* Highlights */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-white border border-warmborder rounded-2xl p-4 shadow-sm space-y-3">
          <div className="flex items-center gap-2">
            <Flame className="w-4 h-4 text-terracotta" />
            <h3 className="font-semibold text-sm text-charcoal">
              Plats les plus souvent au menu
            </h3>
          </div>
          {data.most_cooked.length === 0 ? (
            <p className="text-xs text-stone-500">
              Aucun historique pour le moment — générez votre première semaine !
            </p>
          ) : (
            <div className="space-y-1.5">
              {data.most_cooked.map((dish) => (
                <div
                  key={dish.id}
                  className="flex items-center justify-between text-xs py-1.5 border-b border-stone-100 last:border-0"
                >
                  <span className="font-medium text-charcoal">{dish.name}</span>
                  <span className="px-2 py-0.5 rounded-full bg-terracotta-soft text-terracotta font-semibold">
                    {dish.times_cooked}x
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white border border-warmborder rounded-2xl p-4 shadow-sm space-y-3">
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-sage" />
            <h3 className="font-semibold text-sm text-charcoal">
              À remettre au menu bientôt
            </h3>
          </div>
          <div className="space-y-1.5">
            {data.not_cooked_recently.slice(0, 8).map((dish) => (
              <div
                key={dish.id}
                className="flex items-center justify-between text-xs py-1.5 border-b border-stone-100 last:border-0 gap-2"
              >
                <span className="font-medium text-charcoal truncate">{dish.name}</span>
                <span className="text-[11px] text-stone-400 shrink-0">
                  {dish.last_cooked_date
                    ? `Fait le ${dish.last_cooked_date}`
                    : 'Jamais fait'}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Past / planned weeks */}
      <div className="space-y-3">
        <div className="px-1 space-y-0.5">
          <div className="flex items-center gap-2">
            <History className="w-4 h-4 text-charcoal" />
            <h3 className="font-semibold text-sm text-charcoal">
              Semaines enregistrées
            </h3>
          </div>
          <p className="text-xs text-stone-500">
            Retrouvez ici uniquement les menus validés via « Enregistrer le menu ».
          </p>
        </div>

        {data.weeks.length === 0 ? (
          <div className="bg-white border border-warmborder rounded-2xl p-8 text-center text-sm text-stone-500">
            Aucune semaine enregistrée pour l’instant. Générez un menu puis cliquez sur « Enregistrer le menu ».
          </div>
        ) : (
          <div className="space-y-4">
            {data.weeks.map((week) => (
              <div
                key={week.start_date}
                className="bg-white border border-warmborder rounded-2xl p-4 shadow-sm space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <CalendarDays className="w-4 h-4 text-terracotta" />
                    <h4 className="font-semibold text-sm text-charcoal">
                      {formatFrenchWeekRange(week.start_date)}
                    </h4>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs px-2.5 py-0.5 rounded-full bg-sage-soft text-sage font-medium">
                      Équilibre {week.summary.diversity_score}/100
                    </span>
                    <button
                      type="button"
                      onClick={() => setExportWeekStart(week.start_date)}
                      title="Exporter le menu vertical et la liste de courses"
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold border border-terracotta/40 bg-terracotta-soft text-terracotta hover:bg-terracotta hover:text-white transition"
                    >
                      <ShoppingBasket className="w-3.5 h-3.5" />
                      Menu &amp; Courses
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteWeek(week.start_date)}
                      title="Supprimer cette semaine de l'historique"
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium text-stone-500 hover:text-rose-600 hover:bg-rose-50 border border-warmborder transition"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      Supprimer
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
                  {week.slots.map((slot) => (
                    <div
                      key={`${slot.date}-${slot.meal_type}`}
                      className="p-2.5 rounded-xl bg-linen/70 border border-warmborder/70 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between text-[11px] text-stone-500 gap-1">
                        <span className="font-semibold text-charcoal">
                          {formatFrenchDayShort(slot.date)} ·{' '}
                          {slot.meal_type === 'midi' ? 'Midi' : 'Soir'}
                        </span>
                        <div className="flex items-center gap-1">
                          {slot.mode === 'restes' && (
                            <span className="text-amber-700 font-medium">Restes</span>
                          )}
                          <button
                            type="button"
                            onClick={() => handleRemoveSlot(slot)}
                            title="Retirer ce repas"
                            className="p-0.5 rounded text-stone-400 hover:text-rose-600 hover:bg-rose-50"
                          >
                            <X className="w-3 h-3" />
                          </button>
                        </div>
                      </div>
                      <p className="font-medium text-charcoal line-clamp-1">
                        {slot.dish?.name || slot.custom_label || '—'}
                      </p>
                      {slot.dish && (
                        <span
                          className={`inline-block text-[10px] px-1.5 py-0.5 rounded-full border ${
                            PROTEIN_COLORS[slot.dish.protein_type].bg
                          } ${PROTEIN_COLORS[slot.dish.protein_type].text}`}
                        >
                          {PROTEIN_LABELS[slot.dish.protein_type]}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <MenuExportModal
        startDate={exportWeekStart}
        weeks={1}
        onClose={() => setExportWeekStart(null)}
      />
    </div>
  );
};

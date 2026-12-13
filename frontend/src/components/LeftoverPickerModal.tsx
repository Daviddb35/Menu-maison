import React, { useMemo } from 'react';
import { Sparkles, Wand2, X } from 'lucide-react';
import {
  addDaysIso,
  formatFrenchDateFull,
  formatFrenchDayShort,
  PROTEIN_COLORS,
  PROTEIN_LABELS,
} from '../labels';
import type { MealSlot, MealType } from '../types';

interface Props {
  slot: MealSlot | null;
  allSlots: MealSlot[];
  onClose: () => void;
  onSelectSource: (
    targetSlot: MealSlot,
    sourceDate: string | null,
    sourceMealType: MealType | null
  ) => void;
}

export const LeftoverPickerModal: React.FC<Props> = ({
  slot,
  allSlots,
  onClose,
  onSelectSource,
}) => {
  const { earlierMeals, laterMeals } = useMemo(() => {
    if (!slot) {
      return { earlierMeals: [] as MealSlot[], laterMeals: [] as MealSlot[] };
    }
    const targetOrder = `${slot.date}-${slot.meal_type === 'midi' ? '0' : '1'}`;

    const candidates = allSlots.filter((s) => {
      if (s.date === slot.date && s.meal_type === slot.meal_type) return false;
      if (s.mode === 'vide' || s.mode === 'restes') return false;
      return s.mode === 'auto' || Boolean(s.dish || s.custom_label);
    });

    const earlier: MealSlot[] = [];
    const later: MealSlot[] = [];
    for (const c of candidates) {
      const cOrder = `${c.date}-${c.meal_type === 'midi' ? '0' : '1'}`;
      if (cOrder < targetOrder) {
        earlier.push(c);
      } else {
        later.push(c);
      }
    }
    earlier.reverse(); // most recent first
    return { earlierMeals: earlier, laterMeals: later };
  }, [slot, allSlots]);

  if (!slot) return null;

  const activeSourceDate = slot.restes_from_date || slot.inherited_from_date;
  const activeSourceMeal = slot.restes_from_meal_type || slot.inherited_from_meal_type;
  const prevDayIso = addDaysIso(slot.date, -1);

  const renderCandidate = (c: MealSlot) => {
    const isCurrent =
      slot.mode === 'restes' &&
      activeSourceDate === c.date &&
      activeSourceMeal === c.meal_type;
    const isPrevEvening = c.date === prevDayIso && c.meal_type === 'soir';
    const title = c.dish?.name || c.custom_label;

    return (
      <button
        key={`${c.date}-${c.meal_type}`}
        type="button"
        onClick={() => onSelectSource(slot, c.date, c.meal_type)}
        className={`w-full text-left p-3 rounded-xl border transition flex items-start justify-between gap-3 ${
          isCurrent
            ? 'border-amberwarm bg-amberwarm-soft/70'
            : 'border-warmborder hover:border-amberwarm hover:bg-amberwarm-soft/30'
        }`}
      >
        <div className="space-y-1 min-w-0">
          <div className="flex items-center gap-2 text-[11px] text-stone-500">
            <span className="font-semibold text-charcoal">
              {formatFrenchDayShort(c.date)} ·{' '}
              {c.meal_type === 'midi' ? 'Midi' : 'Soir'}
            </span>
            {isPrevEvening && (
              <span className="px-1.5 py-0.5 rounded bg-amberwarm-soft text-amber-800 border border-amber-200 text-[10px] font-medium">
                Veille
              </span>
            )}
          </div>

          {title ? (
            <p className="text-sm font-semibold text-charcoal break-words">{title}</p>
          ) : (
            <p className="inline-flex items-center gap-1.5 text-xs font-medium text-stone-500 italic">
              <Wand2 className="w-3.5 h-3.5 text-terracotta" />
              Plat Auto (sera généré en ×2)
            </p>
          )}

          {c.dish && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span
                className={`text-[10px] px-2 py-0.5 rounded-full border ${
                  PROTEIN_COLORS[c.dish.protein_type].bg
                } ${PROTEIN_COLORS[c.dish.protein_type].text}`}
              >
                {PROTEIN_LABELS[c.dish.protein_type]}
              </span>
              {c.dish.leftover_friendly && (
                <span className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-sage-soft text-sage">
                  <Sparkles className="w-2.5 h-2.5" />
                  Bon en restes
                </span>
              )}
            </div>
          )}
        </div>
      </button>
    );
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4">
      <div className="bg-white border border-warmborder rounded-2xl w-full max-w-lg max-h-[85vh] flex flex-col shadow-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-warmborder flex items-center justify-between bg-amberwarm-soft/40">
          <div>
            <h2 className="font-semibold text-base text-charcoal capitalize">
              Restes pour {formatFrenchDateFull(slot.date)} —{' '}
              {slot.meal_type === 'midi' ? 'Midi' : 'Soir'}
            </h2>
            <p className="text-xs text-stone-600">
              Choisissez le repas dont vous prévoyez des restes (il sera marqué ×2).
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-stone-500 hover:bg-stone-200/70"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {earlierMeals.length === 0 && laterMeals.length === 0 ? (
            <div className="text-center py-6 text-xs text-stone-500">
              Aucun autre repas en mode Auto ou Libre sur cette période.
            </div>
          ) : (
            <>
              {earlierMeals.length > 0 && (
                <div className="space-y-2">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-stone-500 px-1">
                    Repas avant ce créneau
                  </p>
                  {earlierMeals.map(renderCandidate)}
                </div>
              )}

              {laterMeals.length > 0 && (
                <div className="space-y-2 pt-2">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-stone-400 px-1">
                    Autres repas de la période
                  </p>
                  {laterMeals.map(renderCandidate)}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};

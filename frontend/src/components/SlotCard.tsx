import React, { useEffect, useState } from 'react';
import {
  ArrowLeftRight,
  Check,
  Clock,
  Dices,
  Edit3,
  Image as ImageIcon,
  Leaf,
  Lock,
  Repeat,
  Unlock,
  X,
} from 'lucide-react';
import { formatFrenchDayShort, PROTEIN_COLORS, PROTEIN_LABELS } from '../labels';
import type { MealSlot, SlotMode } from '../types';

interface Props {
  slot: MealSlot;
  showCalories: boolean;
  isSwapSource: boolean;
  hasActiveSwap: boolean;
  rerolling?: boolean;
  onChangeMode: (slot: MealSlot, mode: SlotMode) => void;
  onOpenPicker: (slot: MealSlot) => void;
  onOpenLeftoverPicker: (slot: MealSlot) => void;
  onOpenPhotoPreview: (dishName: string, dishId?: number) => void;
  onRerollSlot: (slot: MealSlot) => void;
  onToggleLock: (slot: MealSlot) => void;
  onStartOrFinishSwap: (slot: MealSlot) => void;
  onClearSlot: (slot: MealSlot) => void;
  onSetCustomLabel: (slot: MealSlot, label: string) => void;
}

const MODE_PILLS: Array<{ mode: SlotMode; short: string; title: string }> = [
  { mode: 'auto', short: 'Auto', title: 'Rempli automatiquement par le générateur' },
  { mode: 'restes', short: 'Restes', title: 'Choisir un repas dont vous mangez les restes' },
  { mode: 'manuel', short: 'Libre', title: 'Choisir soi-même ou saisir un texte libre' },
  { mode: 'vide', short: 'Vide', title: 'Créneau non planifié (cantine, resto...)' },
];

export const SlotCard: React.FC<Props> = ({
  slot,
  showCalories,
  isSwapSource,
  hasActiveSwap,
  rerolling = false,
  onChangeMode,
  onOpenPicker,
  onOpenLeftoverPicker,
  onOpenPhotoPreview,
  onRerollSlot,
  onToggleLock,
  onStartOrFinishSwap,
  onClearSlot,
  onSetCustomLabel,
}) => {
  const isMidi = slot.meal_type === 'midi';
  const dish = slot.dish;
  const hasContent = Boolean(dish || slot.custom_label);
  const [editingCustom, setEditingCustom] = useState(false);
  const [customDraft, setCustomDraft] = useState('');

  useEffect(() => {
    if (slot.mode !== 'vide' || hasActiveSwap) {
      setEditingCustom(false);
    }
  }, [slot.mode, hasActiveSwap]);

  const cardBg = isSwapSource
    ? 'bg-terracotta-soft border-terracotta ring-2 ring-terracotta/40'
    : hasActiveSwap
    ? 'bg-white border-terracotta/50 hover:border-terracotta cursor-pointer'
    : slot.mode === 'restes'
    ? 'bg-amberwarm-soft/60 border-amber-200'
    : slot.mode === 'vide'
    ? editingCustom
      ? 'bg-white border-terracotta/60 ring-2 ring-terracotta/15'
      : 'bg-stone-50/70 border-stone-200/80 hover:border-terracotta/50 hover:bg-white cursor-pointer group'
    : 'bg-white border-warmborder';

  const handleCardClick = () => {
    if (hasActiveSwap) {
      onStartOrFinishSwap(slot);
      return;
    }
    if (slot.mode === 'vide' && !editingCustom) {
      setCustomDraft('');
      setEditingCustom(true);
      return;
    }
    if (slot.mode === 'manuel' && !hasContent) {
      onOpenPicker(slot);
    }
  };

  return (
    <div
      onClick={handleCardClick}
      className={`rounded-xl border p-2.5 transition-all flex flex-col justify-between min-h-[118px] min-w-0 overflow-hidden ${cardBg}`}
    >
      {/* Header row: Midi / Soir + mode selector */}
      <div
        className="flex flex-wrap items-center justify-between gap-1.5 mb-2"
        onClick={(e) => e.stopPropagation()}
      >
        <span
          className={`text-[11px] font-semibold uppercase tracking-wide ${
            isMidi ? 'text-stone-500' : 'text-terracotta'
          }`}
        >
          {isMidi ? 'Midi' : 'Soir'}
        </span>

        {/* 1-click mode pills */}
        <div className="flex flex-wrap items-center bg-stone-100 rounded-lg p-0.5 border border-stone-200/70 max-w-full">
          {MODE_PILLS.map((p) => {
            const active = slot.mode === p.mode;
            let activeStyle = 'bg-white text-charcoal shadow-sm';
            if (active && p.mode === 'auto') {
              activeStyle = 'bg-terracotta text-white shadow-sm';
            } else if (active && p.mode === 'restes') {
              activeStyle = 'bg-amberwarm text-white shadow-sm';
            } else if (active && p.mode === 'manuel') {
              activeStyle = 'bg-sage text-white shadow-sm';
            } else if (active && p.mode === 'vide') {
              activeStyle = 'bg-stone-600 text-white shadow-sm';
            }
            return (
              <button
                key={p.mode}
                type="button"
                title={p.title}
                onClick={() => {
                  if (p.mode === 'manuel') {
                    onOpenPicker(slot);
                  } else {
                    onChangeMode(slot, p.mode);
                  }
                }}
                className={`px-1.5 py-0.5 rounded-md text-[10px] font-medium whitespace-nowrap transition ${
                  active ? activeStyle : 'text-stone-500 hover:text-charcoal'
                }`}
              >
                {p.short}
              </button>
            );
          })}
        </div>
      </div>

      {/* Main body */}
      {slot.mode === 'vide' ? (
        editingCustom && !hasActiveSwap ? (
          <form
            onClick={(e) => e.stopPropagation()}
            onSubmit={(e) => {
              e.preventDefault();
              const trimmed = customDraft.trim();
              if (!trimmed) return;
              onSetCustomLabel(slot, trimmed);
              setEditingCustom(false);
            }}
            className="flex-1 flex flex-col justify-between gap-2"
          >
            <input
              type="text"
              autoFocus
              value={customDraft}
              onChange={(e) => setCustomDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') {
                  setEditingCustom(false);
                }
              }}
              placeholder="Ex : Cantine, Resto, Chez mamie..."
              className="w-full px-2 py-1.5 text-xs rounded-lg border border-terracotta/50 bg-white focus:outline-none focus:ring-2 focus:ring-terracotta/30"
            />
            <div className="flex items-center justify-end gap-1">
              <button
                type="button"
                onClick={() => setEditingCustom(false)}
                title="Annuler"
                className="p-1 rounded-md text-stone-400 hover:text-charcoal hover:bg-stone-100 transition"
              >
                <X className="w-3.5 h-3.5" />
              </button>
              <button
                type="submit"
                disabled={!customDraft.trim()}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-sage text-white hover:bg-sage/90 disabled:opacity-40 transition"
              >
                <Check className="w-3 h-3" />
                Valider
              </button>
            </div>
          </form>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center text-center py-2 gap-1">
            <span className="text-xs text-stone-400 italic">Non planifié</span>
            {!hasActiveSwap && (
              <span className="inline-flex items-center gap-1 text-[11px] font-medium text-stone-400 group-hover:text-terracotta transition">
                <Edit3 className="w-3 h-3" />
                Écrire un repas libre
              </span>
            )}
          </div>
        )
      ) : slot.mode === 'restes' ? (
        <div className="flex-1 flex flex-col justify-between gap-2">
          <button
            type="button"
            onClick={() => {
              if (!hasActiveSwap) onOpenLeftoverPicker(slot);
            }}
            className="text-left w-full min-w-0 group"
            title={hasActiveSwap ? undefined : 'Choisir de quel repas proviennent ces restes'}
          >
            {(() => {
              const srcDate = slot.restes_from_date || slot.inherited_from_date;
              const srcMeal = slot.restes_from_meal_type || slot.inherited_from_meal_type;
              return (
                <>
                  <div className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-800 mb-1">
                    <Repeat className="w-3 h-3 shrink-0" />
                    <span>
                      {srcDate && srcMeal
                        ? `Restes de ${formatFrenchDayShort(srcDate)} · ${
                            srcMeal === 'midi' ? 'Midi' : 'Soir'
                          }`
                        : 'Restes à choisir'}
                    </span>
                  </div>
                  {dish ? (
                    <p className="text-xs font-medium text-charcoal group-hover:text-terracotta transition leading-snug line-clamp-2 break-words">
                      {dish.name}
                    </p>
                  ) : slot.custom_label ? (
                    <p className="text-xs font-medium text-charcoal group-hover:text-terracotta transition leading-snug line-clamp-2 break-words">
                      {slot.custom_label}
                    </p>
                  ) : srcDate && srcMeal ? (
                    <p className="text-xs text-amber-700/90 italic">
                      Sera rempli avec le plat de {formatFrenchDayShort(srcDate)} ·{' '}
                      {srcMeal === 'midi' ? 'Midi' : 'Soir'}
                    </p>
                  ) : (
                    <p className="text-xs text-amber-700/80 italic">
                      Cliquez pour choisir le repas source
                    </p>
                  )}
                </>
              );
            })()}
          </button>
          {!hasActiveSwap && (
            <div
              className="flex items-center justify-between pt-1 border-t border-amber-200/70"
              onClick={(e) => e.stopPropagation()}
            >
              <button
                type="button"
                onClick={() => onOpenLeftoverPicker(slot)}
                className="text-[11px] font-semibold text-amber-800 hover:text-terracotta hover:underline transition"
                title="Choisir de quel repas proviennent ces restes"
              >
                Changer la source
              </button>
              <div className="flex items-center gap-0.5">
                {dish && (
                  <button
                    type="button"
                    onClick={() => onOpenPhotoPreview(dish.name, dish.id)}
                    title="Aperçu photo du plat"
                    className="p-1 rounded-md text-amber-700/70 hover:text-terracotta hover:bg-amber-100/70 transition"
                  >
                    <ImageIcon className="w-3.5 h-3.5" />
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => onStartOrFinishSwap(slot)}
                  title="Échanger avec un autre repas"
                  className="p-1 rounded-md text-amber-700/70 hover:text-charcoal hover:bg-amber-100/70 transition"
                >
                  <ArrowLeftRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>
      ) : dish ? (
        <div className="flex-1 flex flex-col justify-between gap-2 min-w-0">
          <button
            type="button"
            onClick={() => {
              if (!hasActiveSwap) onOpenPicker(slot);
            }}
            className="text-left group w-full min-w-0"
            title={hasActiveSwap ? undefined : 'Cliquer pour changer ce plat'}
          >
            <p className="text-xs font-semibold text-charcoal leading-snug group-hover:text-terracotta transition line-clamp-2 break-words">
              {dish.name}
            </p>
            <div className="flex flex-wrap items-center gap-1 mt-1.5">
              <span
                className={`text-[10px] font-medium px-1.5 py-0.5 rounded-full border ${
                  PROTEIN_COLORS[dish.protein_type].bg
                } ${PROTEIN_COLORS[dish.protein_type].text}`}
              >
                {PROTEIN_LABELS[dish.protein_type]}
              </span>
              {dish.main_veggie && dish.main_veggie !== 'aucun' && (
                <span className="inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded-full bg-sage-soft text-sage border border-sage/20">
                  <Leaf className="w-2.5 h-2.5" />
                  {dish.main_veggie}
                </span>
              )}
              {slot.has_leftover_dependents && (
                <span
                  className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-amberwarm-soft text-amber-800 border border-amber-300"
                  title="Prévoir une plus grande quantité : utilisé ensuite en restes"
                >
                  ×2 restes
                </span>
              )}
              {dish.is_quick && (
                <span
                  className="inline-flex items-center text-[10px] text-stone-500"
                  title="Plat rapide"
                >
                  <Clock className="w-3 h-3" />
                </span>
              )}
              {showCalories && (
                <span className="text-[10px] text-stone-400">
                  ~{dish.calories_est} kcal
                </span>
              )}
            </div>
          </button>

          {/* Action bar (hidden during swap mode so target footer takes its place) */}
          {!hasActiveSwap && (
            <div
              className="flex items-center justify-between pt-1 border-t border-stone-100"
              onClick={(e) => e.stopPropagation()}
            >
              <button
                type="button"
                onClick={() => onToggleLock(slot)}
                title={
                  slot.locked
                    ? 'Verrouillé (conservé lors de la régénération)'
                    : 'Verrouiller ce plat'
                }
                className={`p-1 rounded-md transition ${
                  slot.locked
                    ? 'text-terracotta bg-terracotta-soft'
                    : 'text-stone-400 hover:text-charcoal hover:bg-stone-100'
                }`}
              >
                {slot.locked ? (
                  <Lock className="w-3.5 h-3.5" />
                ) : (
                  <Unlock className="w-3.5 h-3.5" />
                )}
              </button>
              <div className="flex items-center gap-0.5">
                <button
                  type="button"
                  onClick={() => onOpenPhotoPreview(dish.name, dish.id)}
                  title="Aperçu photo du plat"
                  className="p-1 rounded-md text-stone-400 hover:text-terracotta hover:bg-terracotta-soft transition"
                >
                  <ImageIcon className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => onRerollSlot(slot)}
                  disabled={rerolling}
                  title="Piocher un autre plat équilibré"
                  className="p-1 rounded-md text-stone-400 hover:text-terracotta hover:bg-terracotta-soft transition disabled:opacity-40"
                >
                  <Dices
                    className={`w-3.5 h-3.5 ${rerolling ? 'animate-spin' : ''}`}
                  />
                </button>
                <button
                  type="button"
                  onClick={() => onStartOrFinishSwap(slot)}
                  title="Échanger avec un autre repas"
                  className="p-1 rounded-md text-stone-400 hover:text-charcoal hover:bg-stone-100 transition"
                >
                  <ArrowLeftRight className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => onOpenPicker(slot)}
                  title="Changer de plat"
                  className="p-1 rounded-md text-stone-400 hover:text-charcoal hover:bg-stone-100 transition"
                >
                  <Edit3 className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => onClearSlot(slot)}
                  title="Vider ce créneau"
                  className="p-1 rounded-md text-stone-400 hover:text-rose-600 hover:bg-rose-50 transition"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>
      ) : slot.custom_label ? (
        <div className="flex-1 flex flex-col justify-between gap-2 min-w-0">
          <button
            type="button"
            onClick={() => {
              if (!hasActiveSwap) onOpenPicker(slot);
            }}
            className="text-left w-full min-w-0"
          >
            <div className="flex flex-wrap items-center gap-1 mb-1">
              <span className="inline-block text-[10px] font-medium px-1.5 py-0.5 rounded bg-sage-soft text-sage">
                Repas libre
              </span>
              {slot.has_leftover_dependents && (
                <span
                  className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-amberwarm-soft text-amber-800 border border-amber-300"
                  title="Prévoir une plus grande quantité : utilisé ensuite en restes"
                >
                  ×2 restes
                </span>
              )}
            </div>
            <p className="text-xs font-semibold text-charcoal leading-snug break-words">
              {slot.custom_label}
            </p>
          </button>
          {!hasActiveSwap && (
            <div className="flex items-center justify-end gap-1 pt-1 border-t border-stone-100">
              <button
                type="button"
                onClick={() => onStartOrFinishSwap(slot)}
                title="Échanger avec un autre repas"
                className="p-1 rounded-md text-stone-400 hover:text-charcoal hover:bg-stone-100"
              >
                <ArrowLeftRight className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => onClearSlot(slot)}
                title="Effacer"
                className="p-1 rounded-md text-stone-400 hover:text-rose-600 hover:bg-rose-50"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
        </div>
      ) : (
        <div className="flex-1 flex flex-col items-center justify-center text-center py-2 gap-1.5">
          {slot.has_leftover_dependents && (
            <span
              className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-amberwarm-soft text-amber-800 border border-amber-300"
              title="Prévoir une plus grande quantité : utilisé ensuite en restes"
            >
              ×2 restes
            </span>
          )}
          <span className="text-xs text-stone-400">
            {slot.mode === 'auto' ? 'Prêt à générer' : 'Choisir un plat'}
          </span>
          {!hasActiveSwap && (
            <button
              type="button"
              onClick={() => onOpenPicker(slot)}
              className="text-[11px] font-medium text-terracotta hover:underline"
            >
              + Choisir manuellement
            </button>
          )}
        </div>
      )}

      {hasActiveSwap && (
        <div
          className={`mt-2 pt-1.5 border-t border-terracotta/25 flex items-center justify-center gap-1 text-[11px] font-semibold rounded-md py-0.5 ${
            isSwapSource
              ? 'bg-terracotta text-white'
              : 'text-terracotta bg-terracotta-soft/70'
          }`}
        >
          <ArrowLeftRight className="w-3 h-3 shrink-0" />
          <span>{isSwapSource ? 'Sélectionné (annuler)' : 'Échanger ici'}</span>
        </div>
      )}
    </div>
  );
};

import React, { useEffect, useMemo, useState } from 'react';
import { Clock, Leaf, Search, Sparkles, X } from 'lucide-react';
import { api } from '../api';
import {
  formatFrenchDateFull,
  PROTEIN_COLORS,
  PROTEIN_LABELS,
} from '../labels';
import type { Dish, DishSuggestion, MealSlot, ProteinType } from '../types';

interface Props {
  slot: MealSlot | null;
  startDate: string;
  weeks: number;
  onClose: () => void;
  onSelectDish: (slot: MealSlot, dish: Dish) => void;
  onSetCustomLabel: (slot: MealSlot, label: string) => void;
}

export const DishPickerModal: React.FC<Props> = ({
  slot,
  startDate,
  weeks,
  onClose,
  onSelectDish,
  onSetCustomLabel,
}) => {
  const [suggestions, setSuggestions] = useState<DishSuggestion[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [proteinFilter, setProteinFilter] = useState<ProteinType | 'all'>('all');
  const [onlyMaison, setOnlyMaison] = useState(false);
  const [onlyQuick, setOnlyQuick] = useState(false);
  const [customText, setCustomText] = useState('');

  useEffect(() => {
    if (!slot) return;
    setCustomText(slot.custom_label || '');
    setSearch('');
    setProteinFilter('all');
    setLoading(true);
    api
      .getSuggestions({
        date: slot.date,
        meal_type: slot.meal_type,
        start_date: startDate,
        weeks,
      })
      .then(setSuggestions)
      .catch(() => setSuggestions([]))
      .finally(() => setLoading(false));
  }, [slot, startDate, weeks]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return suggestions.filter(({ dish }) => {
      if (proteinFilter !== 'all' && dish.protein_type !== proteinFilter) return false;
      if (onlyMaison && dish.source !== 'maison') return false;
      if (onlyQuick && !dish.is_quick) return false;
      if (
        q &&
        !dish.name.toLowerCase().includes(q) &&
        !dish.main_veggie.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [suggestions, search, proteinFilter, onlyMaison, onlyQuick]);

  if (!slot) return null;

  const handleCustomSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = customText.trim();
    if (!cleaned) return;
    onSetCustomLabel(slot, cleaned);
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4">
      <div className="bg-white border border-warmborder rounded-2xl w-full max-w-2xl max-h-[90vh] flex flex-col shadow-xl overflow-hidden">
        {/* Header */}
        <div className="px-5 py-4 border-b border-warmborder flex items-center justify-between bg-linen/60">
          <div>
            <h2 className="font-semibold text-base text-charcoal capitalize">
              {formatFrenchDateFull(slot.date)} —{' '}
              {slot.meal_type === 'midi' ? 'Midi' : 'Soir'}
            </h2>
            <p className="text-xs text-stone-500">
              Plats classés par meilleur équilibre pour votre semaine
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

        {/* Free text custom label bar */}
        <form
          onSubmit={handleCustomSubmit}
          className="px-5 py-3 border-b border-warmborder bg-sage-soft/40 flex flex-wrap sm:flex-nowrap items-center gap-2"
        >
          <input
            type="text"
            value={customText}
            onChange={(e) => setCustomText(e.target.value)}
            placeholder="Ou saisir un repas libre (ex : Raclette avec amis, Pizza, Cantine...)"
            className="flex-1 text-sm px-3 py-2 rounded-xl border border-warmborder bg-white focus:outline-none focus:ring-2 focus:ring-sage/40"
          />
          <button
            type="submit"
            disabled={!customText.trim()}
            className="px-3.5 py-2 rounded-xl text-xs font-semibold bg-sage text-white hover:bg-sage/90 disabled:opacity-40 transition"
          >
            Mettre en libre
          </button>
        </form>

        {/* Search & Filters */}
        <div className="px-5 py-3 border-b border-warmborder space-y-2.5">
          <div className="relative">
            <Search className="w-4 h-4 text-stone-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Rechercher un plat ou un légume..."
              className="w-full pl-9 pr-3 py-2 text-sm rounded-xl border border-warmborder bg-linen/50 focus:outline-none focus:ring-2 focus:ring-terracotta/30"
            />
          </div>

          <div className="flex flex-wrap gap-1.5">
            {(
              [
                ['all', 'Tous'],
                ['volaille', 'Volaille'],
                ['viande_rouge', 'Viande rouge'],
                ['porc', 'Porc'],
                ['poisson', 'Poisson'],
                ['oeufs_vege', 'Végétarien'],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setProteinFilter(key)}
                className={`px-2.5 py-1 rounded-full text-xs font-medium border transition ${
                  proteinFilter === key
                    ? 'bg-charcoal text-white border-charcoal'
                    : 'bg-white text-stone-600 border-warmborder hover:bg-stone-50'
                }`}
              >
                {label}
              </button>
            ))}

            <button
              type="button"
              onClick={() => setOnlyMaison((v) => !v)}
              className={`px-2.5 py-1 rounded-full text-xs font-medium border transition ${
                onlyMaison
                  ? 'bg-terracotta text-white border-terracotta'
                  : 'bg-white text-stone-600 border-warmborder hover:bg-stone-50'
              }`}
            >
              Mes plats
            </button>
            <button
              type="button"
              onClick={() => setOnlyQuick((v) => !v)}
              className={`px-2.5 py-1 rounded-full text-xs font-medium border transition ${
                onlyQuick
                  ? 'bg-sage text-white border-sage'
                  : 'bg-white text-stone-600 border-warmborder hover:bg-stone-50'
              }`}
            >
              Rapides
            </button>
          </div>
        </div>

        {/* List */}
        <div className="flex-1 overflow-y-auto p-4 space-y-2">
          {loading ? (
            <div className="text-center py-10 text-sm text-stone-500">
              Calcul des meilleures suggestions...
            </div>
          ) : filtered.length === 0 ? (
            <div className="text-center py-10 text-sm text-stone-500">
              Aucun plat ne correspond à ces filtres.
            </div>
          ) : (
            filtered.map(({ dish, reasons }) => (
              <button
                key={dish.id}
                type="button"
                onClick={() => onSelectDish(slot, dish)}
                className="w-full text-left p-3 rounded-xl border border-warmborder hover:border-terracotta hover:bg-terracotta-soft/30 transition flex items-start justify-between gap-3"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-semibold text-sm text-charcoal">
                      {dish.name}
                    </span>
                    {dish.source === 'maison' && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-terracotta-soft text-terracotta font-medium">
                        Maison
                      </span>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span
                      className={`text-[11px] px-2 py-0.5 rounded-full border ${
                        PROTEIN_COLORS[dish.protein_type].bg
                      } ${PROTEIN_COLORS[dish.protein_type].text}`}
                    >
                      {PROTEIN_LABELS[dish.protein_type]}
                    </span>
                    <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-sage-soft text-sage">
                      <Leaf className="w-3 h-3" />
                      {dish.main_veggie}
                    </span>
                    {dish.is_quick && (
                      <span className="inline-flex items-center gap-1 text-[11px] text-stone-500">
                        <Clock className="w-3 h-3" />
                        Rapide
                      </span>
                    )}
                  </div>
                </div>

                {reasons.length > 0 && (
                  <div className="flex flex-col items-end gap-1 shrink-0">
                    {reasons.map((r, i) => (
                      <span
                        key={i}
                        className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-stone-100 text-stone-700"
                      >
                        <Sparkles className="w-2.5 h-2.5 text-terracotta" />
                        {r}
                      </span>
                    ))}
                  </div>
                )}
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
};

import React, { useEffect, useState } from 'react';
import { ChevronDown, ChevronUp, Link2, Search, Unlink, X } from 'lucide-react';
import { api } from '../api';
import {
  FREQUENCY_LABELS,
  PROTEIN_LABELS,
  RICHNESS_LABELS,
  SEASON_LABELS,
  STARCH_LABELS,
} from '../labels';
import type {
  Dish,
  DishFrequency,
  DishPayload,
  DishSource,
  MealieRecipeSummary,
  ProteinType,
  RichnessLevel,
  SeasonType,
  StarchType,
} from '../types';

interface Props {
  open: boolean;
  editingDish: Dish | null;
  mealieEnabled?: boolean;
  onClose: () => void;
  onSave: (payload: DishPayload, existingId?: number) => Promise<void>;
}

const DEFAULT_FORM: DishPayload = {
  name: '',
  protein_type: 'volaille',
  main_veggie: 'courgettes',
  veggie_level: 2,
  starch_type: 'riz',
  richness: 'equilibre',
  calories_est: null,
  is_quick: true,
  leftover_friendly: true,
  kid_friendly: true,
  season: 'toute_saison',
  source: 'maison',
  frequency: 'normal',
  notes: '',
  mealie_recipe_id: null,
  mealie_slug: null,
};

export const DishFormModal: React.FC<Props> = ({
  open,
  editingDish,
  mealieEnabled = false,
  onClose,
  onSave,
}) => {
  const [form, setForm] = useState<DishPayload>(DEFAULT_FORM);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mealieQuery, setMealieQuery] = useState('');
  const [mealieSearching, setMealieSearching] = useState(false);
  const [mealieResults, setMealieResults] = useState<MealieRecipeSummary[] | null>(
    null
  );
  const [mealieErr, setMealieErr] = useState<string | null>(null);

  useEffect(() => {
    if (editingDish) {
      setForm({
        name: editingDish.name,
        protein_type: editingDish.protein_type,
        main_veggie: editingDish.main_veggie,
        veggie_level: editingDish.veggie_level,
        starch_type: editingDish.starch_type,
        richness: editingDish.richness,
        calories_est: editingDish.calories_est,
        is_quick: editingDish.is_quick,
        leftover_friendly: editingDish.leftover_friendly,
        kid_friendly: editingDish.kid_friendly,
        season: editingDish.season,
        source: editingDish.source,
        frequency: editingDish.frequency,
        notes: editingDish.notes,
        mealie_recipe_id: editingDish.mealie_recipe_id ?? null,
        mealie_slug: editingDish.mealie_slug ?? null,
      });
    } else {
      setForm(DEFAULT_FORM);
    }
    setShowAdvanced(false);
    setError(null);
    setMealieQuery(editingDish?.name || '');
    setMealieResults(null);
    setMealieErr(null);
  }, [editingDish, open]);

  const handleSearchMealie = async () => {
    setMealieSearching(true);
    setMealieErr(null);
    try {
      const list = await api.listMealieRecipes(mealieQuery || form.name);
      setMealieResults(list);
    } catch (err) {
      setMealieErr(
        err instanceof Error ? err.message : 'Mealie est indisponible.'
      );
      setMealieResults(null);
    } finally {
      setMealieSearching(false);
    }
  };

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) {
      setError('Merci d’indiquer un nom de plat.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await onSave(form, editingDish?.id);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erreur lors de la sauvegarde');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4">
      <div className="bg-white border border-warmborder rounded-2xl w-full max-w-xl max-h-[92vh] flex flex-col shadow-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-warmborder flex items-center justify-between bg-linen/60">
          <h2 className="font-semibold text-base text-charcoal">
            {editingDish ? 'Modifier le plat' : 'Ajouter un nouveau plat'}
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-stone-500 hover:bg-stone-200/70"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 overflow-y-auto space-y-4">
          {error && (
            <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">
              {error}
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              Nom du plat *
            </label>
            <input
              type="text"
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="Ex : Poulet rôti & haricots verts"
              className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder focus:outline-none focus:ring-2 focus:ring-terracotta/30"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-charcoal mb-1">
                Protéine principale (sans poisson)
              </label>
              <select
                value={form.protein_type}
                onChange={(e) =>
                  setForm({ ...form, protein_type: e.target.value as ProteinType })
                }
                className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder bg-white"
              >
                {Object.entries(PROTEIN_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-charcoal mb-1">
                Origine
              </label>
              <select
                value={form.source}
                onChange={(e) =>
                  setForm({ ...form, source: e.target.value as DishSource })
                }
                className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder bg-white"
              >
                <option value="maison">Mon plat (habituel)</option>
                <option value="idee">Idée à découvrir</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-charcoal mb-1">
                Légume principal
              </label>
              <input
                type="text"
                value={form.main_veggie}
                onChange={(e) => setForm({ ...form, main_veggie: e.target.value })}
                placeholder="Ex : courgettes, carottes, salade verte"
                className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-charcoal mb-1">
                Féculent
              </label>
              <select
                value={form.starch_type}
                onChange={(e) =>
                  setForm({ ...form, starch_type: e.target.value as StarchType })
                }
                className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder bg-white"
              >
                {Object.entries(STARCH_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-charcoal mb-1">
                Richesse du plat
              </label>
              <select
                value={form.richness}
                onChange={(e) =>
                  setForm({ ...form, richness: e.target.value as RichnessLevel })
                }
                className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder bg-white"
              >
                {Object.entries(RICHNESS_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-charcoal mb-1">
                Part de légumes
              </label>
              <select
                value={form.veggie_level}
                onChange={(e) =>
                  setForm({ ...form, veggie_level: Number(e.target.value) })
                }
                className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder bg-white"
              >
                <option value={1}>1 - Légume léger</option>
                <option value={2}>2 - Bonne portion</option>
                <option value={3}>3 - Très riche en légumes</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-charcoal mb-1">
                Saison
              </label>
              <select
                value={form.season}
                onChange={(e) =>
                  setForm({ ...form, season: e.target.value as SeasonType })
                }
                className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder bg-white"
              >
                {Object.entries(SEASON_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-center">
            <div>
              <label className="block text-xs font-semibold text-charcoal mb-1">
                Fréquence de retour
              </label>
              <select
                value={form.frequency}
                onChange={(e) =>
                  setForm({ ...form, frequency: e.target.value as DishFrequency })
                }
                className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder bg-white"
              >
                {Object.entries(FREQUENCY_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-wrap gap-3 pt-4">
              <label className="inline-flex items-center gap-1.5 text-xs font-medium text-charcoal cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.is_quick}
                  onChange={(e) => setForm({ ...form, is_quick: e.target.checked })}
                  className="rounded text-terracotta focus:ring-terracotta"
                />
                Rapide (&le; 25 min)
              </label>
              <label className="inline-flex items-center gap-1.5 text-xs font-medium text-charcoal cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.leftover_friendly}
                  onChange={(e) =>
                    setForm({ ...form, leftover_friendly: e.target.checked })
                  }
                  className="rounded text-terracotta focus:ring-terracotta"
                />
                Bon en restes
              </label>
              <label className="inline-flex items-center gap-1.5 text-xs font-medium text-charcoal cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.kid_friendly}
                  onChange={(e) => setForm({ ...form, kid_friendly: e.target.checked })}
                  className="rounded text-terracotta focus:ring-terracotta"
                />
                Validé enfants
              </label>
            </div>
          </div>

          {/* Mealie Link (optional) */}
          {mealieEnabled && (
            <div className="border-t border-warmborder pt-3 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-charcoal">
                  <Link2 className="w-3.5 h-3.5 text-sage" />
                  Recette Mealie liée
                </span>
                {form.mealie_recipe_id && (
                  <button
                    type="button"
                    onClick={() =>
                      setForm({
                        ...form,
                        mealie_recipe_id: null,
                        mealie_slug: null,
                      })
                    }
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-rose-600 hover:underline"
                  >
                    <Unlink className="w-3 h-3" />
                    Délier ({form.mealie_slug || form.mealie_recipe_id})
                  </button>
                )}
              </div>

              <div className="flex gap-2">
                <input
                  type="text"
                  value={mealieQuery}
                  onChange={(e) => setMealieQuery(e.target.value)}
                  placeholder="Rechercher une recette dans Mealie..."
                  className="flex-1 px-3 py-1.5 text-xs rounded-xl border border-warmborder"
                />
                <button
                  type="button"
                  onClick={handleSearchMealie}
                  disabled={mealieSearching}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl text-xs font-semibold border border-warmborder bg-linen hover:bg-stone-100 disabled:opacity-50"
                >
                  <Search className="w-3.5 h-3.5" />
                  {mealieSearching ? '...' : 'Chercher'}
                </button>
              </div>

              {mealieErr && (
                <p className="text-[11px] text-rose-600">{mealieErr}</p>
              )}

              {mealieResults && (
                <div className="max-h-32 overflow-y-auto border border-warmborder rounded-xl divide-y divide-stone-100 bg-linen/40">
                  {mealieResults.length === 0 ? (
                    <div className="p-2.5 text-[11px] text-stone-500">
                      Aucune recette trouvée dans Mealie.
                    </div>
                  ) : (
                    mealieResults.map((r) => {
                      const isSelected = form.mealie_recipe_id === r.id;
                      return (
                        <button
                          key={r.id}
                          type="button"
                          onClick={() => {
                            setForm({
                              ...form,
                              mealie_recipe_id: r.id,
                              mealie_slug: r.slug,
                            });
                            setMealieResults(null);
                          }}
                          className={`w-full text-left px-3 py-1.5 text-xs flex items-center justify-between hover:bg-terracotta-soft/60 ${
                            isSelected ? 'bg-sage-soft font-semibold' : ''
                          }`}
                        >
                          <span className="truncate">{r.name}</span>
                          <span className="text-[10px] text-stone-400 shrink-0 ml-2">
                            {isSelected ? 'Lié' : 'Lier'}
                          </span>
                        </button>
                      );
                    })
                  )}
                </div>
              )}
            </div>
          )}

          {/* Advanced collapsed calories */}
          <div className="border-t border-warmborder pt-2">
            <button
              type="button"
              onClick={() => setShowAdvanced((v) => !v)}
              className="inline-flex items-center gap-1 text-xs text-stone-500 hover:text-charcoal"
            >
              {showAdvanced ? (
                <ChevronUp className="w-3.5 h-3.5" />
              ) : (
                <ChevronDown className="w-3.5 h-3.5" />
              )}
              Avancé (estimation calorique optionnelle)
            </button>
            {showAdvanced && (
              <div className="mt-2">
                <label className="block text-xs text-stone-600 mb-1">
                  Calories estimées par part adulte (laissé vide = calculé depuis la richesse)
                </label>
                <input
                  type="number"
                  min={150}
                  max={1800}
                  value={form.calories_est ?? ''}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      calories_est: e.target.value ? Number(e.target.value) : null,
                    })
                  }
                  placeholder="Ex : 560"
                  className="w-40 px-3 py-1.5 text-sm rounded-xl border border-warmborder"
                />
              </div>
            )}
          </div>

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-sm font-medium text-stone-600 hover:bg-stone-100"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-5 py-2 rounded-xl text-sm font-semibold bg-terracotta text-white hover:bg-terracotta-hover disabled:opacity-50"
            >
              {saving ? 'Enregistrement...' : 'Enregistrer'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

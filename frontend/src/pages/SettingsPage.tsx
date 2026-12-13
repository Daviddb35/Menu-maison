import React, { useState } from 'react';
import { Check, Save, Users } from 'lucide-react';
import { WEEKDAY_NAMES_FULL } from '../labels';
import type { SeasonalityMode, SettingsModel, SlotMode } from '../types';

interface Props {
  settings: SettingsModel;
  onSaveSettings: (updated: SettingsModel) => Promise<void>;
}

const TEMPLATE_CYCLE: SlotMode[] = ['auto', 'restes', 'vide'];

export const SettingsPage: React.FC<Props> = ({ settings, onSaveSettings }) => {
  const [draft, setDraft] = useState<SettingsModel>(settings);
  const [saving, setSaving] = useState(false);
  const [savedToast, setSavedToast] = useState(false);

  const seasonalityMode: SeasonalityMode =
    draft.rules.seasonality_mode || 'souple';

  const seasonalityOptions: {
    value: SeasonalityMode;
    label: string;
    desc: string;
  }[] = [
    {
      value: 'strict',
      label: 'Strict',
      desc: 'Uniquement les légumes et plats de la période (2 mois), avec repli automatique si le carnet manque de choix.',
    },
    {
      value: 'souple',
      label: 'Souple',
      desc: 'Privilégie nettement les légumes de la période (2 mois) tout en gardant de la flexibilité.',
    },
    {
      value: 'off',
      label: 'Libre',
      desc: 'Ignore la saisonnalité (utile si vous cuisinez souvent avec des surgelés ou conserves).',
    },
  ];

  const cycleCell = (dayIdx: string, meal: 'midi' | 'soir') => {
    const current = draft.default_template[dayIdx]?.[meal] || 'vide';
    const available: SlotMode[] =
      meal === 'soir' ? ['auto', 'vide'] : TEMPLATE_CYCLE;
    const next = available[(available.indexOf(current) + 1) % available.length];

    setDraft({
      ...draft,
      default_template: {
        ...draft.default_template,
        [dayIdx]: {
          ...draft.default_template[dayIdx],
          [meal]: next,
        },
      },
    });
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedToast(false);
    try {
      await onSaveSettings(draft);
      setSavedToast(true);
      setTimeout(() => setSavedToast(false), 2500);
    } finally {
      setSaving(false);
    }
  };

  const modeBadge = (mode: SlotMode) => {
    if (mode === 'auto') {
      return 'bg-terracotta text-white border-terracotta';
    }
    if (mode === 'restes') {
      return 'bg-amberwarm text-white border-amberwarm';
    }
    return 'bg-stone-100 text-stone-500 border-stone-200';
  };

  const modeLabel = (mode: SlotMode) => {
    if (mode === 'auto') return 'Auto';
    if (mode === 'restes') return 'Restes';
    return 'Vide';
  };

  return (
    <form onSubmit={handleSave} className="space-y-6 max-w-5xl mx-auto">
      {/* Default Weekly Template */}
      <section className="bg-white border border-warmborder rounded-2xl p-5 shadow-sm space-y-4">
        <div>
          <h2 className="font-semibold text-base text-charcoal">
            Semaine type par défaut
          </h2>
          <p className="text-xs text-stone-500">
            Cliquez sur une case pour changer son mode par défaut lors de l’ouverture
            d’une nouvelle semaine.
          </p>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-7 gap-2.5">
          {WEEKDAY_NAMES_FULL.map((dayName, idx) => {
            const key = String(idx);
            const tpl = draft.default_template[key] || {
              midi: 'vide',
              soir: 'auto',
            };
            return (
              <div
                key={key}
                className="border border-warmborder rounded-xl p-2.5 bg-linen/50 space-y-2 min-w-0"
              >
                <div className="text-xs font-semibold text-charcoal text-center">
                  {dayName}
                </div>
                <button
                  type="button"
                  onClick={() => cycleCell(key, 'midi')}
                  className={`w-full py-1.5 px-2 rounded-lg text-[11px] font-medium border transition ${modeBadge(
                    tpl.midi
                  )}`}
                >
                  Midi : {modeLabel(tpl.midi)}
                </button>
                <button
                  type="button"
                  onClick={() => cycleCell(key, 'soir')}
                  className={`w-full py-1.5 px-2 rounded-lg text-[11px] font-medium border transition ${modeBadge(
                    tpl.soir
                  )}`}
                >
                  Soir : {modeLabel(tpl.soir)}
                </button>
              </div>
            );
          })}
        </div>
      </section>

      {/* Diversity Rules */}
      <section className="bg-white border border-warmborder rounded-2xl p-5 shadow-sm space-y-4">
        <div>
          <h2 className="font-semibold text-base text-charcoal">
            Règles d’équilibre & rotation
          </h2>
          <p className="text-xs text-stone-500">
            Le générateur privilégie la variété des viandes, des légumes et des
            féculents sans poisson.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              Délai avant qu’un plat revienne (jours)
            </label>
            <input
              type="number"
              min={0}
              max={60}
              value={draft.rules.cooldown_days}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  rules: { ...draft.rules, cooldown_days: Number(e.target.value) },
                })
              }
              className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              Part max de nouvelles « Idées » quand « Mes plats » est rempli (%)
            </label>
            <input
              type="number"
              min={0}
              max={100}
              step={5}
              value={draft.rules.idea_ratio_percent}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  rules: {
                    ...draft.rules,
                    idea_ratio_percent: Number(e.target.value),
                  },
                })
              }
              className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              Maximum de viande rouge par semaine
            </label>
            <input
              type="number"
              min={0}
              max={7}
              value={draft.rules.max_red_meat_per_week}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  rules: {
                    ...draft.rules,
                    max_red_meat_per_week: Number(e.target.value),
                  },
                })
              }
              className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              Maximum de porc par semaine
            </label>
            <input
              type="number"
              min={0}
              max={7}
              value={draft.rules.max_pork_per_week}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  rules: {
                    ...draft.rules,
                    max_pork_per_week: Number(e.target.value),
                  },
                })
              }
              className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              Minimum de repas végétariens par semaine
            </label>
            <input
              type="number"
              min={0}
              max={7}
              value={draft.rules.min_vege_per_week}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  rules: {
                    ...draft.rules,
                    min_vege_per_week: Number(e.target.value),
                  },
                })
              }
              className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder"
            />
          </div>
        </div>

        <div className="space-y-2.5 pt-2">
          <label className="flex items-center gap-2.5 text-sm text-charcoal cursor-pointer">
            <input
              type="checkbox"
              checked={draft.rules.prefer_quick_weekdays}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  rules: {
                    ...draft.rules,
                    prefer_quick_weekdays: e.target.checked,
                  },
                })
              }
              className="rounded text-terracotta focus:ring-terracotta"
            />
            Privilégier les plats rapides (&le; 25 min) les soirs de semaine
          </label>

          <label className="flex items-center gap-2.5 text-sm text-charcoal cursor-pointer">
            <input
              type="checkbox"
              checked={draft.rules.balance_richness}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  rules: {
                    ...draft.rules,
                    balance_richness: e.target.checked,
                  },
                })
              }
              className="rounded text-terracotta focus:ring-terracotta"
            />
            Éviter d’enchaîner plusieurs plats gourmands/copieux de suite
          </label>

          <label className="flex items-center gap-2.5 text-sm text-charcoal cursor-pointer">
            <input
              type="checkbox"
              checked={draft.rules.show_calories}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  rules: {
                    ...draft.rules,
                    show_calories: e.target.checked,
                  },
                })
              }
              className="rounded text-terracotta focus:ring-terracotta"
            />
            Afficher les estimations caloriques sur les cartes et le bilan
          </label>
        </div>

        <div className="pt-3 border-t border-warmborder/70 space-y-2.5">
          <div>
            <div className="text-xs font-semibold text-charcoal">
              Saisonnalité des légumes (par tranches de 2 mois)
            </div>
            <p className="text-[11px] text-stone-500">
              Détecte automatiquement les légumes du plat selon la période (Jan–Fév, Mar–Avr, Mai–Juin, Juil–Août, Sep–Oct, Nov–Déc).
            </p>
          </div>
          <div className="grid grid-cols-3 gap-2 max-w-md">
            {seasonalityOptions.map((opt) => {
              const active = seasonalityMode === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() =>
                    setDraft({
                      ...draft,
                      rules: {
                        ...draft.rules,
                        seasonality_mode: opt.value,
                      },
                    })
                  }
                  className={`py-2 px-3 rounded-xl text-xs font-semibold border transition ${
                    active
                      ? 'bg-terracotta text-white border-terracotta shadow-sm'
                      : 'bg-linen/60 text-stone-600 border-warmborder hover:bg-linen'
                  }`}
                >
                  {opt.label}
                  {opt.value === 'souple' ? ' (recommandé)' : ''}
                </button>
              );
            })}
          </div>
          <p className="text-xs text-stone-500">
            {seasonalityOptions.find((o) => o.value === seasonalityMode)?.desc}
          </p>
        </div>
      </section>

      {/* Household */}
      <section className="bg-white border border-warmborder rounded-2xl p-5 shadow-sm space-y-3">
        <div className="flex items-center gap-2">
          <Users className="w-4 h-4 text-terracotta" />
          <h2 className="font-semibold text-base text-charcoal">Foyer</h2>
        </div>
        <div className="grid grid-cols-2 gap-4 max-w-sm">
          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              Adultes
            </label>
            <input
              type="number"
              min={1}
              max={10}
              value={draft.household.adults}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  household: {
                    ...draft.household,
                    adults: Number(e.target.value),
                  },
                })
              }
              className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              Enfants
            </label>
            <input
              type="number"
              min={0}
              max={10}
              value={draft.household.children}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  household: {
                    ...draft.household,
                    children: Number(e.target.value),
                  },
                })
              }
              className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder"
            />
          </div>
        </div>
      </section>

      <div className="flex items-center justify-end gap-3">
        {savedToast && (
          <span className="inline-flex items-center gap-1 text-xs font-medium text-sage">
            <Check className="w-4 h-4" />
            Réglages enregistrés
          </span>
        )}
        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold bg-terracotta text-white hover:bg-terracotta-hover shadow-sm disabled:opacity-50"
        >
          <Save className="w-4 h-4" />
          {saving ? 'Enregistrement...' : 'Enregistrer les réglages'}
        </button>
      </div>
    </form>
  );
};

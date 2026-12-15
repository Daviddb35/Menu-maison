import React, { useState } from 'react';
import {
  Check,
  ChefHat,
  Download,
  Link2,
  PlugZap,
  Save,
  Upload,
  Users,
} from 'lucide-react';
import { api } from '../api';
import {
  ALL_PROTEINS,
  PROTEIN_COLORS,
  PROTEIN_LABELS,
  WEEKDAY_NAMES_FULL,
} from '../labels';
import type {
  DishSource,
  MealieRecipeSummary,
  MealieSettings,
  MealieShoppingListSummary,
  ProteinType,
  SeasonalityMode,
  SettingsModel,
  SlotMode,
} from '../types';

const DEFAULT_MEALIE: MealieSettings = {
  enabled: false,
  internal_url: 'http://mealie:9000',
  public_url: 'http://localhost:9925',
  api_token: '',
  shopping_list_id: null,
  use_mealie_shopping: true,
};

interface Props {
  settings: SettingsModel;
  onSaveSettings: (updated: SettingsModel) => Promise<void>;
}

const TEMPLATE_CYCLE: SlotMode[] = ['auto', 'restes', 'vide'];

export const SettingsPage: React.FC<Props> = ({ settings, onSaveSettings }) => {
  const [draft, setDraft] = useState<SettingsModel>(settings);
  const [saving, setSaving] = useState(false);
  const [savedToast, setSavedToast] = useState(false);

  const [mealieTesting, setMealieTesting] = useState(false);
  const [mealieBusy, setMealieBusy] = useState(false);
  const [mealieStatus, setMealieStatus] = useState<{
    ok: boolean;
    text: string;
  } | null>(null);
  const [shoppingLists, setShoppingLists] = useState<MealieShoppingListSummary[]>([]);
  const [mealieRecipes, setMealieRecipes] = useState<MealieRecipeSummary[] | null>(null);
  const [selectedSlugs, setSelectedSlugs] = useState<Set<string>>(new Set());
  const [importSource, setImportSource] = useState<DishSource>('maison');

  const allowedProteins: ProteinType[] =
    draft.rules.allowed_proteins && draft.rules.allowed_proteins.length > 0
      ? draft.rules.allowed_proteins
      : ALL_PROTEINS;
  const allowedProteinSet = new Set<ProteinType>(allowedProteins);

  const setAllowedProteins = (nextList: ProteinType[]) => {
    const ordered = ALL_PROTEINS.filter((p) => nextList.includes(p));
    if (ordered.length === 0) return;
    setDraft({
      ...draft,
      rules: {
        ...draft.rules,
        allowed_proteins: ordered,
      },
    });
  };

  const toggleProtein = (protein: ProteinType) => {
    if (allowedProteinSet.has(protein)) {
      if (allowedProteins.length <= 1) return;
      setAllowedProteins(allowedProteins.filter((p) => p !== protein));
    } else {
      setAllowedProteins([...allowedProteins, protein]);
    }
  };

  const dietPresets: Array<{ label: string; list: ProteinType[] }> = [
    { label: 'Tout', list: ALL_PROTEINS },
    {
      label: 'Sans poisson',
      list: ['volaille', 'viande_rouge', 'porc', 'oeufs_vege'],
    },
    {
      label: 'Sans porc',
      list: ['volaille', 'viande_rouge', 'poisson', 'oeufs_vege'],
    },
    { label: 'Pescétarien', list: ['poisson', 'oeufs_vege'] },
    { label: 'Végétarien', list: ['oeufs_vege'] },
  ];

  const mealieCfg: MealieSettings = {
    ...DEFAULT_MEALIE,
    ...(draft.mealie || {}),
  };

  const updateMealie = (patch: Partial<MealieSettings>) => {
    setDraft({
      ...draft,
      mealie: {
        ...mealieCfg,
        ...patch,
      },
    });
  };

  const handleTestMealie = async () => {
    setMealieTesting(true);
    setMealieStatus(null);
    try {
      const res = await api.testMealie({
        internal_url: mealieCfg.internal_url,
        api_token: mealieCfg.api_token,
      });
      setMealieStatus({ ok: res.ok, text: res.message });
      if (res.ok) {
        setShoppingLists(res.shopping_lists);
        if (!mealieCfg.shopping_list_id && res.shopping_lists.length > 0) {
          updateMealie({ shopping_list_id: res.shopping_lists[0].id });
        }
      }
    } catch (err) {
      setMealieStatus({
        ok: false,
        text: err instanceof Error ? err.message : 'Erreur de connexion à Mealie.',
      });
    } finally {
      setMealieTesting(false);
    }
  };

  const ensureMealieSaved = async (): Promise<boolean> => {
    const nextSettings: SettingsModel = {
      ...draft,
      mealie: mealieCfg,
    };
    await onSaveSettings(nextSettings);
    return Boolean(mealieCfg.enabled && mealieCfg.internal_url.trim() && mealieCfg.api_token.trim());
  };

  const handleAutoLink = async () => {
    setMealieBusy(true);
    setMealieStatus(null);
    try {
      const ready = await ensureMealieSaved();
      if (!ready) {
        setMealieStatus({
          ok: false,
          text: 'Activez Mealie et renseignez l’URL + le token API.',
        });
        return;
      }
      const res = await api.autoLinkMealie();
      setMealieStatus({
        ok: true,
        text: `${res.linked_count} plat(s) lié(s) automatiquement (sur ${res.total_unlinked_before} non lié(s)).`,
      });
    } catch (err) {
      setMealieStatus({
        ok: false,
        text: err instanceof Error ? err.message : 'Erreur lors de la liaison.',
      });
    } finally {
      setMealieBusy(false);
    }
  };

  const handleExportToMealie = async () => {
    setMealieBusy(true);
    setMealieStatus(null);
    try {
      const ready = await ensureMealieSaved();
      if (!ready) {
        setMealieStatus({
          ok: false,
          text: 'Activez Mealie et renseignez l’URL + le token API.',
        });
        return;
      }
      const res = await api.exportDishesToMealie();
      setMealieStatus({
        ok: res.failed_count === 0,
        text: `${res.created_count} créé(s) dans Mealie, ${res.linked_existing_count} existant(s) lié(s)${
          res.failed_count > 0 ? `, ${res.failed_count} échec(s)` : '.'
        }`,
      });
    } catch (err) {
      setMealieStatus({
        ok: false,
        text: err instanceof Error ? err.message : 'Erreur lors de l’export vers Mealie.',
      });
    } finally {
      setMealieBusy(false);
    }
  };

  const handleLoadMealieRecipes = async () => {
    setMealieBusy(true);
    setMealieStatus(null);
    try {
      const ready = await ensureMealieSaved();
      if (!ready) {
        setMealieStatus({
          ok: false,
          text: 'Activez Mealie et renseignez l’URL + le token API.',
        });
        return;
      }
      const list = await api.listMealieRecipes();
      setMealieRecipes(list);
      setSelectedSlugs(new Set());
    } catch (err) {
      setMealieStatus({
        ok: false,
        text: err instanceof Error ? err.message : 'Impossible de charger les recettes Mealie.',
      });
    } finally {
      setMealieBusy(false);
    }
  };

  const handleImportSelected = async () => {
    if (selectedSlugs.size === 0) return;
    setMealieBusy(true);
    setMealieStatus(null);
    try {
      const res = await api.importMealieRecipes(
        Array.from(selectedSlugs),
        importSource
      );
      setMealieStatus({
        ok: true,
        text: `Import Mealie : ${res.created_count} créé(s), ${res.linked_existing_count} lié(s), ${res.skipped_count} déjà présent(s).`,
      });
      setSelectedSlugs(new Set());
    } catch (err) {
      setMealieStatus({
        ok: false,
        text: err instanceof Error ? err.message : 'Erreur lors de l’import.',
      });
    } finally {
      setMealieBusy(false);
    }
  };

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
            Le générateur privilégie la variété des protéines, des légumes et des
            féculents selon vos préférences alimentaires.
          </p>
        </div>

        {/* Protein / Diet preferences */}
        <div className="p-3.5 rounded-xl bg-linen/50 border border-warmborder space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-xs font-semibold text-charcoal">
                Régime &amp; protéines autorisées dans le générateur
              </div>
              <p className="text-[11px] text-stone-500">
                Décochez les catégories à exclure (au moins une catégorie requise).
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {dietPresets.map((preset) => {
                const isMatch =
                  preset.list.length === allowedProteins.length &&
                  preset.list.every((p) => allowedProteinSet.has(p));
                return (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => setAllowedProteins(preset.list)}
                    className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition ${
                      isMatch
                        ? 'bg-terracotta text-white border-terracotta'
                        : 'bg-white text-stone-600 border-warmborder hover:bg-linen'
                    }`}
                  >
                    {preset.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            {ALL_PROTEINS.map((prot) => {
              const checked = allowedProteinSet.has(prot);
              const onlyOneLeft = checked && allowedProteins.length <= 1;
              return (
                <button
                  key={prot}
                  type="button"
                  disabled={onlyOneLeft}
                  onClick={() => toggleProtein(prot)}
                  title={
                    onlyOneLeft
                      ? 'Au moins une catégorie doit rester active'
                      : undefined
                  }
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border transition ${
                    checked
                      ? `${PROTEIN_COLORS[prot].bg} ${PROTEIN_COLORS[prot].text} shadow-sm`
                      : 'bg-white text-stone-400 border-stone-200 line-through hover:text-stone-600'
                  } disabled:opacity-80`}
                >
                  <span
                    className={`w-2 h-2 rounded-full ${
                      checked ? PROTEIN_COLORS[prot].bar : 'bg-stone-300'
                    }`}
                  />
                  {PROTEIN_LABELS[prot]}
                </button>
              );
            })}
          </div>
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

          {allowedProteinSet.has('viande_rouge') && (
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
          )}

          {allowedProteinSet.has('porc') && (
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
          )}

          {allowedProteinSet.has('oeufs_vege') && (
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
          )}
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

      {/* Mealie Integration (Optional) */}
      <section className="bg-white border border-warmborder rounded-2xl p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <ChefHat className="w-5 h-5 text-terracotta shrink-0 mt-0.5" />
            <div>
              <h2 className="font-semibold text-base text-charcoal">
                Intégration Mealie (optionnel)
              </h2>
              <p className="text-xs text-stone-500">
                Reliez votre instance Mealie pour ses photos, recettes et listes de
                courses. Menu Maison reste 100 % autonome si Mealie est éteint ou
                indisponible.
              </p>
            </div>
          </div>

          <label className="inline-flex items-center gap-2 text-xs font-semibold text-charcoal cursor-pointer bg-linen px-3 py-1.5 rounded-xl border border-warmborder">
            <input
              type="checkbox"
              checked={mealieCfg.enabled}
              onChange={(e) => updateMealie({ enabled: e.target.checked })}
              className="rounded text-terracotta focus:ring-terracotta"
            />
            Activer Mealie
          </label>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              URL interne (backend Docker)
            </label>
            <input
              type="text"
              value={mealieCfg.internal_url}
              onChange={(e) => updateMealie({ internal_url: e.target.value })}
              placeholder="http://mealie:9000"
              className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              URL publique (liens navigateur / téléphone)
            </label>
            <input
              type="text"
              value={mealieCfg.public_url}
              onChange={(e) => updateMealie({ public_url: e.target.value })}
              placeholder="http://192.168.1.x:9925"
              className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              API Token Mealie (longue durée)
            </label>
            <input
              type="password"
              value={mealieCfg.api_token}
              onChange={(e) => updateMealie({ api_token: e.target.value })}
              placeholder="Collez le token généré dans votre profil Mealie"
              className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              Liste de courses cible dans Mealie
            </label>
            {shoppingLists.length > 0 ? (
              <select
                value={mealieCfg.shopping_list_id || ''}
                onChange={(e) =>
                  updateMealie({ shopping_list_id: e.target.value || null })
                }
                className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder bg-white"
              >
                <option value="">Première liste disponible</option>
                {shoppingLists.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="text"
                value={mealieCfg.shopping_list_id || ''}
                onChange={(e) =>
                  updateMealie({ shopping_list_id: e.target.value || null })
                }
                placeholder="Testez la connexion pour charger vos listes"
                className="w-full px-3 py-2 text-sm rounded-xl border border-warmborder"
              />
            )}
          </div>
        </div>

        <label className="flex items-center gap-2.5 text-sm text-charcoal cursor-pointer">
          <input
            type="checkbox"
            checked={mealieCfg.use_mealie_shopping}
            onChange={(e) =>
              updateMealie({ use_mealie_shopping: e.target.checked })
            }
            className="rounded text-terracotta focus:ring-terracotta"
          />
          Utiliser les vrais ingrédients Mealie dans l’export de courses (repli
          automatique sur Menu Maison si absent ou hors ligne)
        </label>

        <div className="flex flex-wrap items-center gap-2 pt-1">
          <button
            type="button"
            onClick={handleTestMealie}
            disabled={mealieTesting || mealieBusy}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border border-warmborder bg-linen/70 text-charcoal hover:bg-linen transition disabled:opacity-50"
          >
            <PlugZap className="w-3.5 h-3.5 text-terracotta" />
            {mealieTesting ? 'Test en cours...' : 'Tester la connexion'}
          </button>

          <button
            type="button"
            onClick={handleAutoLink}
            disabled={mealieBusy || !mealieCfg.enabled || !mealieCfg.api_token.trim()}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border border-warmborder text-charcoal hover:bg-linen transition disabled:opacity-40"
          >
            <Link2 className="w-3.5 h-3.5 text-sage" />
            Auto-lier mes plats
          </button>

          <button
            type="button"
            onClick={handleExportToMealie}
            disabled={mealieBusy || !mealieCfg.enabled || !mealieCfg.api_token.trim()}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border border-warmborder text-charcoal hover:bg-linen transition disabled:opacity-40"
          >
            <Upload className="w-3.5 h-3.5 text-terracotta" />
            Exporter mes plats vers Mealie
          </button>

          <button
            type="button"
            onClick={handleLoadMealieRecipes}
            disabled={mealieBusy || !mealieCfg.enabled || !mealieCfg.api_token.trim()}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border border-terracotta/40 bg-terracotta-soft text-terracotta hover:bg-terracotta/15 transition disabled:opacity-40"
          >
            <Download className="w-3.5 h-3.5" />
            Importer depuis Mealie
          </button>
        </div>

        {mealieStatus && (
          <div
            className={`text-xs rounded-xl px-3.5 py-2.5 border ${
              mealieStatus.ok
                ? 'bg-sage-soft/50 border-sage/30 text-charcoal'
                : 'bg-rose-50 border-rose-200 text-rose-700'
            }`}
          >
            {mealieStatus.text}
          </div>
        )}

        {mealieRecipes && (
          <div className="border border-warmborder rounded-xl p-3.5 bg-linen/40 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs font-semibold text-charcoal">
                Recettes trouvées dans Mealie ({mealieRecipes.length})
              </div>
              <div className="flex items-center gap-2">
                <select
                  value={importSource}
                  onChange={(e) => setImportSource(e.target.value as DishSource)}
                  className="px-2.5 py-1 text-xs rounded-lg border border-warmborder bg-white"
                >
                  <option value="maison">Dans « Mes plats »</option>
                  <option value="idee">Dans « Idées »</option>
                </select>
                <button
                  type="button"
                  onClick={() =>
                    setSelectedSlugs(
                      selectedSlugs.size === mealieRecipes.length
                        ? new Set()
                        : new Set(mealieRecipes.map((r) => r.slug))
                    )
                  }
                  className="text-xs font-medium text-terracotta hover:underline"
                >
                  {selectedSlugs.size === mealieRecipes.length
                    ? 'Tout désélectionner'
                    : 'Tout sélectionner'}
                </button>
              </div>
            </div>

            {mealieRecipes.length === 0 ? (
              <p className="text-xs text-stone-500">
                Aucune recette disponible dans Mealie pour le moment.
              </p>
            ) : (
              <div className="max-h-48 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 gap-1.5 pr-1">
                {mealieRecipes.map((r) => {
                  const checked = selectedSlugs.has(r.slug);
                  return (
                    <label
                      key={r.id}
                      className="flex items-center gap-2 text-xs bg-white border border-warmborder rounded-lg px-2.5 py-1.5 cursor-pointer hover:border-terracotta/50"
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => {
                          const next = new Set(selectedSlugs);
                          if (checked) next.delete(r.slug);
                          else next.add(r.slug);
                          setSelectedSlugs(next);
                        }}
                        className="rounded text-terracotta focus:ring-terracotta"
                      />
                      <span className="truncate">{r.name}</span>
                    </label>
                  );
                })}
              </div>
            )}

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setMealieRecipes(null)}
                className="px-3 py-1.5 rounded-lg text-xs text-stone-600 hover:bg-stone-200/60"
              >
                Fermer
              </button>
              <button
                type="button"
                onClick={handleImportSelected}
                disabled={mealieBusy || selectedSlugs.size === 0}
                className="px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-terracotta text-white hover:bg-terracotta-hover disabled:opacity-40"
              >
                Importer ({selectedSlugs.size})
              </button>
            </div>
          </div>
        )}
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

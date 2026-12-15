import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowUpRight,
  Clock,
  Download,
  ExternalLink,
  Image as ImageIcon,
  Leaf,
  Link2,
  Pencil,
  Plus,
  Repeat,
  Search,
  Trash2,
  Upload,
} from 'lucide-react';
import { api } from '../api';
import { BulkImportModal } from '../components/BulkImportModal';
import { DishFormModal } from '../components/DishFormModal';
import { DishPhotoModal } from '../components/DishPhotoModal';
import {
  PROTEIN_COLORS,
  PROTEIN_LABELS,
  SEASON_LABELS,
  STARCH_LABELS,
} from '../labels';
import type { Dish, DishPayload, ProteinType, SettingsModel } from '../types';

interface Props {
  settings?: SettingsModel;
}

export const DishesPage: React.FC<Props> = ({ settings }) => {
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [sourceTab, setSourceTab] = useState<'all' | 'maison' | 'idee'>('all');
  const [proteinFilter, setProteinFilter] = useState<ProteinType | 'all'>('all');
  const [onlyQuick, setOnlyQuick] = useState(false);

  const [formOpen, setFormOpen] = useState(false);
  const [editingDish, setEditingDish] = useState<Dish | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [photoTarget, setPhotoTarget] = useState<{
    id?: number;
    name: string;
  } | null>(null);

  const mealieEnabled = Boolean(settings?.mealie?.enabled);
  const mealiePublicUrl = (settings?.mealie?.public_url || '').replace(/\/+$/, '');

  const loadDishes = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.listDishes();
      setDishes(list);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDishes();
  }, [loadDishes]);

  const counts = useMemo(() => {
    return {
      all: dishes.length,
      maison: dishes.filter((d) => d.source === 'maison').length,
      idee: dishes.filter((d) => d.source === 'idee').length,
    };
  }, [dishes]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return dishes.filter((d) => {
      if (sourceTab !== 'all' && d.source !== sourceTab) return false;
      if (proteinFilter !== 'all' && d.protein_type !== proteinFilter) return false;
      if (onlyQuick && !d.is_quick) return false;
      if (
        q &&
        !d.name.toLowerCase().includes(q) &&
        !d.main_veggie.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [dishes, search, sourceTab, proteinFilter, onlyQuick]);

  const handleSaveDish = async (payload: DishPayload, existingId?: number) => {
    if (existingId) {
      await api.updateDish(existingId, payload);
    } else {
      await api.createDish(payload);
    }
    await loadDishes();
  };

  const handleDelete = async (dish: Dish) => {
    if (!window.confirm(`Supprimer « ${dish.name} » du carnet ?`)) return;
    await api.deleteDish(dish.id);
    await loadDishes();
  };

  const handlePromoteToMaison = async (dish: Dish) => {
    await api.updateDish(dish.id, { source: 'maison' });
    await loadDishes();
  };

  const handleExportJson = () => {
    const blob = new Blob([JSON.stringify(dishes, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'menu-maison-plats.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      {/* Header & actions */}
      <div className="bg-white border border-warmborder rounded-2xl p-4 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="font-semibold text-base text-charcoal">
            Carnet de plats ({dishes.length})
          </h2>
          <p className="text-xs text-stone-500">
            Vos plats habituels + des idées familiales (viandes, poisson et
            végétarien).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleExportJson}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-medium border border-warmborder text-stone-700 hover:bg-linen transition"
          >
            <Download className="w-3.5 h-3.5" />
            Exporter
          </button>
          <button
            type="button"
            onClick={() => setImportOpen(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border border-terracotta/40 bg-terracotta-soft text-terracotta hover:bg-terracotta/15 transition"
          >
            <Upload className="w-3.5 h-3.5" />
            Importer une liste
          </button>
          <button
            type="button"
            onClick={() => {
              setEditingDish(null);
              setFormOpen(true);
            }}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold bg-terracotta text-white hover:bg-terracotta-hover shadow-sm transition"
          >
            <Plus className="w-4 h-4" />
            Ajouter un plat
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white border border-warmborder rounded-2xl p-4 shadow-sm space-y-3">
        <div className="flex flex-col md:flex-row gap-3 md:items-center md:justify-between">
          {/* Source tabs */}
          <div className="flex items-center bg-linen p-1 rounded-xl border border-warmborder self-start">
            {(
              [
                ['all', `Tous (${counts.all})`],
                ['maison', `Mes plats (${counts.maison})`],
                ['idee', `Idées (${counts.idee})`],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setSourceTab(key)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
                  sourceTab === key
                    ? 'bg-white text-charcoal shadow-sm'
                    : 'text-stone-500 hover:text-charcoal'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="relative flex-1 max-w-md">
            <Search className="w-4 h-4 text-stone-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Rechercher un plat ou un légume..."
              className="w-full pl-9 pr-3 py-2 text-sm rounded-xl border border-warmborder bg-linen/40 focus:outline-none focus:ring-2 focus:ring-terracotta/30"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {(
            [
              ['all', 'Toutes protéines'],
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
            onClick={() => setOnlyQuick((v) => !v)}
            className={`px-2.5 py-1 rounded-full text-xs font-medium border transition ${
              onlyQuick
                ? 'bg-sage text-white border-sage'
                : 'bg-white text-stone-600 border-warmborder hover:bg-stone-50'
            }`}
          >
            Rapides uniquement
          </button>
        </div>
      </div>

      {/* Dish cards grid */}
      {loading ? (
        <div className="text-center py-12 text-sm text-stone-500">
          Chargement du carnet...
        </div>
      ) : filtered.length === 0 ? (
        <div className="text-center py-12 bg-white border border-warmborder rounded-2xl text-sm text-stone-500">
          Aucun plat trouvé avec ces critères.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {filtered.map((dish) => (
            <div
              key={dish.id}
              className="bg-white border border-warmborder rounded-2xl p-4 shadow-sm flex flex-col justify-between gap-3 hover:border-stone-300 transition"
            >
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-semibold text-sm text-charcoal leading-snug">
                    {dish.name}
                  </h3>
                  <div className="flex items-center gap-1 shrink-0">
                    {dish.mealie_recipe_id && (
                      mealiePublicUrl && dish.mealie_slug ? (
                        <a
                          href={`${mealiePublicUrl}/g/home/r/${dish.mealie_slug}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          title="Ouvrir la recette dans Mealie"
                          className="inline-flex items-center gap-0.5 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-sage-soft text-sage border border-sage/30 hover:bg-sage hover:text-white transition"
                        >
                          <Link2 className="w-2.5 h-2.5" />
                          Mealie
                          <ExternalLink className="w-2.5 h-2.5" />
                        </a>
                      ) : (
                        <span
                          title="Plat lié à une recette Mealie"
                          className="inline-flex items-center gap-0.5 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-sage-soft text-sage border border-sage/30"
                        >
                          <Link2 className="w-2.5 h-2.5" />
                          Mealie
                        </span>
                      )
                    )}
                    <span
                      className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                        dish.source === 'maison'
                          ? 'bg-terracotta-soft text-terracotta'
                          : 'bg-stone-100 text-stone-600'
                      }`}
                    >
                      {dish.source === 'maison' ? 'Maison' : 'Idée'}
                    </span>
                  </div>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  <span
                    className={`text-[11px] font-medium px-2 py-0.5 rounded-full border ${
                      PROTEIN_COLORS[dish.protein_type].bg
                    } ${PROTEIN_COLORS[dish.protein_type].text}`}
                  >
                    {PROTEIN_LABELS[dish.protein_type]}
                  </span>
                  <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-sage-soft text-sage">
                    <Leaf className="w-3 h-3" />
                    {dish.main_veggie}
                  </span>
                  {dish.starch_type !== 'aucun' && (
                    <span className="text-[11px] px-2 py-0.5 rounded-full bg-stone-100 text-stone-600">
                      {STARCH_LABELS[dish.starch_type]}
                    </span>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-3 text-[11px] text-stone-500">
                  {dish.is_quick && (
                    <span className="inline-flex items-center gap-1">
                      <Clock className="w-3 h-3 text-sage" />
                      Rapide
                    </span>
                  )}
                  {dish.leftover_friendly && (
                    <span className="inline-flex items-center gap-1">
                      <Repeat className="w-3 h-3 text-amberwarm" />
                      Bon en restes
                    </span>
                  )}
                  <span>{SEASON_LABELS[dish.season]}</span>
                </div>
              </div>

              <div className="flex items-center justify-between pt-2.5 border-t border-stone-100 text-xs">
                <span className="text-[11px] text-stone-400">
                  {dish.last_cooked_date
                    ? `Dernier : ${dish.last_cooked_date}`
                    : 'Pas encore planifié'}
                </span>

                <div className="flex items-center gap-1">
                  {dish.source === 'idee' && (
                    <button
                      type="button"
                      onClick={() => handlePromoteToMaison(dish)}
                      title="Adopter dans « Mes plats »"
                      className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-medium text-terracotta hover:bg-terracotta-soft transition"
                    >
                      <ArrowUpRight className="w-3 h-3" />
                      Adopter
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() =>
                      setPhotoTarget({ id: dish.id, name: dish.name })
                    }
                    title="Aperçu photo du plat"
                    className="p-1.5 rounded-lg text-stone-400 hover:text-terracotta hover:bg-terracotta-soft transition"
                  >
                    <ImageIcon className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setEditingDish(dish);
                      setFormOpen(true);
                    }}
                    title="Modifier"
                    className="p-1.5 rounded-lg text-stone-400 hover:text-charcoal hover:bg-stone-100"
                  >
                    <Pencil className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(dish)}
                    title="Supprimer"
                    className="p-1.5 rounded-lg text-stone-400 hover:text-rose-600 hover:bg-rose-50"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <DishFormModal
        open={formOpen}
        editingDish={editingDish}
        mealieEnabled={mealieEnabled}
        onClose={() => setFormOpen(false)}
        onSave={handleSaveDish}
      />

      <BulkImportModal
        open={importOpen}
        onClose={() => setImportOpen(false)}
        onImported={loadDishes}
      />

      <DishPhotoModal
        dishId={photoTarget?.id ?? null}
        dishName={photoTarget?.name ?? null}
        onClose={() => setPhotoTarget(null)}
      />
    </div>
  );
};

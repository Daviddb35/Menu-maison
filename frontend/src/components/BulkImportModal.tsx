import React, { useState } from 'react';
import { Upload, X } from 'lucide-react';
import { api } from '../api';
import type { DishPayload, DishSource } from '../types';

interface Props {
  open: boolean;
  onClose: () => void;
  onImported: () => void;
}

export const BulkImportModal: React.FC<Props> = ({ open, onClose, onImported }) => {
  const [text, setText] = useState('');
  const [source, setSource] = useState<DishSource>('maison');
  const [loading, setLoading] = useState(false);
  const [resultMsg, setResultMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = text.trim();
    if (!trimmed) return;

    setLoading(true);
    setError(null);
    setResultMsg(null);

    try {
      let items: Partial<DishPayload>[];
      if (trimmed.startsWith('[')) {
        const parsed = JSON.parse(trimmed);
        if (!Array.isArray(parsed)) {
          throw new Error('Le JSON doit être une liste [...] de plats.');
        }
        items = parsed;
      } else {
        items = trimmed
          .split(/\r?\n/)
          .map((line) => line.replace(/^[-*•\d.)\s]+/, '').trim())
          .filter(Boolean)
          .map((name) => ({ name }));
      }

      const res = await api.bulkImportDishes(items, source);
      setResultMsg(
        `${res.created_count} plat(s) importé(s)${
          res.skipped_names.length > 0
            ? ` (${res.skipped_names.length} doublon(s) ignoré(s))`
            : ''
        }.`
      );
      setText('');
      onImported();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Format invalide');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4">
      <div className="bg-white border border-warmborder rounded-2xl w-full max-w-xl flex flex-col shadow-xl overflow-hidden">
        <div className="px-5 py-4 border-b border-warmborder flex items-center justify-between bg-linen/60">
          <div className="flex items-center gap-2">
            <Upload className="w-4 h-4 text-terracotta" />
            <h2 className="font-semibold text-base text-charcoal">
              Importer une liste de plats
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-stone-500 hover:bg-stone-200/70"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleImport} className="p-5 space-y-4">
          <p className="text-xs text-stone-600 leading-relaxed">
            Collez simplement une liste de plats (<strong>un par ligne</strong>) ou un tableau{' '}
            <strong>JSON</strong> (pratique pour importer vos menus après analyse OCR).
          </p>

          <div>
            <label className="block text-xs font-semibold text-charcoal mb-1">
              Classer ces plats dans :
            </label>
            <select
              value={source}
              onChange={(e) => setSource(e.target.value as DishSource)}
              className="px-3 py-1.5 text-sm rounded-xl border border-warmborder bg-white"
            >
              <option value="maison">Mes plats (faits maison)</option>
              <option value="idee">Idées</option>
            </select>
          </div>

          <textarea
            rows={8}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={
              'Exemple :\nPoulet rôti & haricots verts\nSpaghettis bolognaise\nQuiche lorraine & salade\n\nOu format JSON : [{"name": "...", "protein_type": "volaille", ...}]'
            }
            className="w-full p-3 text-sm rounded-xl border border-warmborder font-mono bg-linen/40 focus:outline-none focus:ring-2 focus:ring-terracotta/30"
          />

          {error && (
            <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3">
              {error}
            </div>
          )}
          {resultMsg && (
            <div className="text-xs text-sage bg-sage-soft border border-sage/30 rounded-xl p-3">
              {resultMsg}
            </div>
          )}

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-sm font-medium text-stone-600 hover:bg-stone-100"
            >
              Fermer
            </button>
            <button
              type="submit"
              disabled={loading || !text.trim()}
              className="px-5 py-2 rounded-xl text-sm font-semibold bg-terracotta text-white hover:bg-terracotta-hover disabled:opacity-50"
            >
              {loading ? 'Import en cours...' : 'Importer'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

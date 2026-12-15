import React from 'react';
import { AlertCircle, Leaf, Sparkles, Utensils } from 'lucide-react';
import {
  ALL_PROTEINS,
  PROTEIN_COLORS,
  PROTEIN_LABELS,
  STARCH_LABELS,
} from '../labels';
import type { DiversitySummary, ProteinType, StarchType } from '../types';

interface Props {
  title: string;
  summary: DiversitySummary;
  showCalories: boolean;
  allowedProteins?: ProteinType[];
}

export const DiversitySummaryCard: React.FC<Props> = ({
  title,
  summary,
  showCalories,
  allowedProteins,
}) => {
  if (summary.total_planned === 0) {
    return (
      <div className="bg-white/80 border border-warmborder rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs text-stone-500">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-stone-400" />
          <span className="font-semibold text-sm text-charcoal">{title}</span>
        </div>
        <span>
          Aucun repas planifié pour le moment — cliquez sur « Générer le menu ».
        </span>
      </div>
    );
  }

  const allowedSet = new Set<ProteinType>(
    allowedProteins && allowedProteins.length > 0 ? allowedProteins : ALL_PROTEINS
  );
  const visibleProteins = ALL_PROTEINS.filter(
    (p) => allowedSet.has(p) || (summary.protein_counts[p] || 0) > 0
  );

  const totalProt = ALL_PROTEINS.reduce(
    (acc, p) => acc + (summary.protein_counts[p] || 0),
    0
  );

  const scoreColor =
    summary.diversity_score >= 80
      ? 'bg-sage-soft text-sage border-sage/30'
      : summary.diversity_score >= 60
      ? 'bg-amberwarm-soft text-amber-800 border-amber-300'
      : 'bg-rose-50 text-rose-700 border-rose-200';

  return (
    <div className="bg-white border border-warmborder rounded-2xl p-4 shadow-sm space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-terracotta" />
          <h3 className="font-semibold text-sm text-charcoal">{title}</h3>
          <span className="text-xs text-stone-500">
            ({summary.total_planned} repas cuisinés)
          </span>
        </div>
        <div className="flex items-center gap-2">
          {showCalories && summary.avg_calories_est > 0 && (
            <span className="text-xs px-2.5 py-1 rounded-full bg-stone-100 text-stone-700 border border-stone-200">
              ~{summary.avg_calories_est} kcal / repas
            </span>
          )}
          <span
            className={`text-xs font-semibold px-2.5 py-1 rounded-full border ${scoreColor}`}
          >
            Équilibre {summary.diversity_score}/100
          </span>
        </div>
      </div>

      {/* Stacked protein bar */}
      {totalProt > 0 && (
        <div className="space-y-1.5">
          <div className="h-2.5 w-full rounded-full overflow-hidden flex bg-stone-100">
            {ALL_PROTEINS.map((prot) => {
              const count = summary.protein_counts[prot] || 0;
              if (count === 0) return null;
              const pct = (count / totalProt) * 100;
              return (
                <div
                  key={prot}
                  style={{ width: `${pct}%` }}
                  className={`${PROTEIN_COLORS[prot].bar} transition-all`}
                  title={`${PROTEIN_LABELS[prot]}: ${count}`}
                />
              );
            })}
          </div>
          <div className="flex flex-wrap gap-2">
            {visibleProteins.map((prot) => {
              const count = summary.protein_counts[prot] || 0;
              return (
                <span
                  key={prot}
                  className={`inline-flex items-center gap-1.5 text-xs px-2 py-0.5 rounded-full border ${PROTEIN_COLORS[prot].bg} ${PROTEIN_COLORS[prot].text}`}
                >
                  <span className={`w-2 h-2 rounded-full ${PROTEIN_COLORS[prot].bar}`} />
                  {PROTEIN_LABELS[prot]} : <strong>{count}</strong>
                </span>
              );
            })}
          </div>
        </div>
      )}

      {/* Veggies & Starches */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs text-stone-600 pt-1">
        <div className="flex items-start gap-1.5">
          <Leaf className="w-3.5 h-3.5 text-sage mt-0.5 shrink-0" />
          <div>
            <span className="font-medium text-charcoal">
              {summary.unique_veggies} légume{summary.unique_veggies > 1 ? 's' : ''} varié
              {summary.unique_veggies > 1 ? 's' : ''} :{' '}
            </span>
            <span>
              {summary.veggies_list.length > 0
                ? summary.veggies_list.join(', ')
                : '—'}
            </span>
          </div>
        </div>
        <div className="flex items-start gap-1.5">
          <Utensils className="w-3.5 h-3.5 text-terracotta mt-0.5 shrink-0" />
          <div>
            <span className="font-medium text-charcoal">Féculents : </span>
            <span>
              {Object.keys(summary.starch_counts).length > 0
                ? Object.entries(summary.starch_counts)
                    .map(
                      ([k, v]) =>
                        `${STARCH_LABELS[k as StarchType] || k} (${v})`
                    )
                    .join(', ')
                : '—'}
            </span>
          </div>
        </div>
      </div>

      {/* Gentle warnings */}
      {summary.warnings.length > 0 && (
        <div className="flex flex-wrap gap-2 pt-1">
          {summary.warnings.map((w, idx) => (
            <div
              key={idx}
              className="inline-flex items-center gap-1.5 text-xs text-amber-800 bg-amberwarm-soft border border-amber-200 rounded-lg px-2.5 py-1"
            >
              <AlertCircle className="w-3.5 h-3.5 shrink-0" />
              <span>{w}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

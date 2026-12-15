import React, { useEffect, useMemo, useState } from 'react';
import {
  CalendarPlus,
  Check,
  Copy,
  Download,
  Minus,
  Plus,
  Printer,
  Repeat,
  Send,
  ShoppingBasket,
  UtensilsCrossed,
  X,
} from 'lucide-react';
import { api } from '../api';
import {
  formatFrenchDateFull,
  formatFrenchDayShort,
  formatFrenchWeekRange,
} from '../labels';
import type { ExportMealEntry, PlanExportResponse } from '../types';

interface Props {
  startDate: string | null;
  weeks: number;
  mealieEnabled?: boolean;
  onClose: () => void;
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function formatMealLineText(entry: ExportMealEntry): string {
  if (entry.is_leftover) {
    const src =
      entry.leftover_source_date && entry.leftover_source_meal_type
        ? `restes de ${formatFrenchDayShort(entry.leftover_source_date)} ${
            entry.leftover_source_meal_type === 'midi' ? 'midi' : 'soir'
          }`
        : 'restes';
    return `${entry.title} (${src})`;
  }
  if (entry.cook_multiplier > 1) {
    return `${entry.title} (×${entry.cook_multiplier} · ${entry.portions} portions pour restes)`;
  }
  if (entry.custom_label && entry.portions > 0) {
    return `${entry.title} (libre)`;
  }
  if (entry.portions > 0) {
    return `${entry.title} (${entry.portions} port.)`;
  }
  return entry.title;
}

export const MenuExportModal: React.FC<Props> = ({
  startDate,
  weeks,
  mealieEnabled = false,
  onClose,
}) => {
  const [data, setData] = useState<PlanExportResponse | null>(null);
  const [portionsOverride, setPortionsOverride] = useState<number | undefined>(
    undefined
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [checkedIds, setCheckedIds] = useState<Set<string>>(new Set());
  const [copiedToast, setCopiedToast] = useState(false);
  const [mealieSyncing, setMealieSyncing] = useState<'plan' | 'shopping' | null>(
    null
  );
  const [mealieFeedback, setMealieFeedback] = useState<{
    ok: boolean;
    text: string;
  } | null>(null);

  useEffect(() => {
    setPortionsOverride(undefined);
    setCheckedIds(new Set());
    setCopiedToast(false);
    setMealieFeedback(null);
  }, [startDate, weeks]);

  const handleSyncPlanToMealie = async () => {
    if (!startDate) return;
    setMealieSyncing('plan');
    setMealieFeedback(null);
    try {
      const res = await api.syncPlanToMealie(startDate, weeks);
      setMealieFeedback({ ok: true, text: res.message });
    } catch (err) {
      setMealieFeedback({
        ok: false,
        text:
          err instanceof Error
            ? err.message
            : 'Impossible de synchroniser le planning vers Mealie.',
      });
    } finally {
      setMealieSyncing(null);
    }
  };

  const handleSyncShoppingToMealie = async () => {
    if (!startDate) return;
    setMealieSyncing('shopping');
    setMealieFeedback(null);
    try {
      const res = await api.syncShoppingToMealie({
        start_date: startDate,
        weeks,
        portions: portionsOverride,
      });
      setMealieFeedback({ ok: true, text: res.message });
    } catch (err) {
      setMealieFeedback({
        ok: false,
        text:
          err instanceof Error
            ? err.message
            : 'Impossible d’envoyer les courses vers Mealie.',
      });
    } finally {
      setMealieSyncing(null);
    }
  };

  useEffect(() => {
    if (!startDate) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .exportPlan(startDate, weeks, portionsOverride)
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : 'Impossible de générer l’export.'
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [startDate, weeks, portionsOverride]);

  const totalItems = useMemo(() => {
    if (!data) return 0;
    return data.shopping_categories.reduce(
      (acc, cat) => acc + cat.items.length,
      0
    );
  }, [data]);

  const remainingItemsCount = useMemo(() => {
    if (!data) return 0;
    return data.shopping_categories.reduce(
      (acc, cat) =>
        acc + cat.items.filter((it) => !checkedIds.has(it.id)).length,
      0
    );
  }, [data, checkedIds]);

  const toggleChecked = (id: string) => {
    setCheckedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  const buildPlainText = (): string => {
    if (!data) return '';
    const lines: string[] = [];
    const rangeLabel = formatFrenchWeekRange(data.start_date, data.weeks);
    lines.push(`MENU & LISTE DE COURSES — ${rangeLabel}`);
    lines.push(
      `Portions de base : ${data.base_portions} pers. (${data.adults} adultes, ${data.children} enfants)`
    );
    lines.push(
      `Repas cuisinés : ${data.total_cooked_meals} · Repas de restes : ${data.total_leftover_meals}`
    );
    lines.push('');
    lines.push('=== MENU VERTICAL ===');
    for (const day of data.days) {
      const dayLabel = formatFrenchDateFull(day.date);
      lines.push(dayLabel.charAt(0).toUpperCase() + dayLabel.slice(1));
      lines.push(`  • Midi : ${formatMealLineText(day.midi)}`);
      lines.push(`  • Soir : ${formatMealLineText(day.soir)}`);
    }

    lines.push('');
    lines.push('=== LISTE DE COURSES ===');
    let hasShopping = false;
    for (const cat of data.shopping_categories) {
      const activeItems = cat.items.filter((it) => !checkedIds.has(it.id));
      if (activeItems.length === 0) continue;
      hasShopping = true;
      lines.push('');
      lines.push(`[${cat.label}]`);
      for (const it of activeItems) {
        lines.push(`  [ ] ${it.name} — ${it.quantity_display}`);
      }
    }
    if (!hasShopping) {
      lines.push('  (Tous les ingrédients sont déjà cochés ou aucun plat sélectionné)');
    }

    if (data.custom_notes.length > 0) {
      lines.push('');
      lines.push('=== REPAS LIBRES ===');
      for (const note of data.custom_notes) {
        lines.push(`  • ${note}`);
      }
    }

    return lines.join('\n');
  };

  const handleCopy = async () => {
    const txt = buildPlainText();
    if (!txt) return;
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(txt);
      } else {
        throw new Error('Fallback clipboard');
      }
    } catch {
      const ta = document.createElement('textarea');
      ta.value = txt;
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
    }
    setCopiedToast(true);
    setTimeout(() => setCopiedToast(false), 2500);
  };

  const handleDownloadTxt = () => {
    if (!data) return;
    const txt = buildPlainText();
    const blob = new Blob([txt], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `menu-courses-${data.start_date}.txt`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handlePrint = () => {
    if (!data) return;
    const rangeLabel = formatFrenchWeekRange(data.start_date, data.weeks);

    const renderMealHtml = (label: string, entry: ExportMealEntry) => {
      if (entry.mode === 'vide' && entry.portions === 0 && !entry.custom_label) {
        return `<div class="meal muted"><span class="meal-type">${label}</span> <span class="meal-title">Non planifié</span></div>`;
      }
      let badge = '';
      if (entry.is_leftover) {
        const src =
          entry.leftover_source_date && entry.leftover_source_meal_type
            ? `Restes de ${formatFrenchDayShort(entry.leftover_source_date)} ${
                entry.leftover_source_meal_type === 'midi' ? 'Midi' : 'Soir'
              }`
            : 'Restes';
        badge = `<span class="badge restes">${escapeHtml(src)}</span>`;
      } else if (entry.cook_multiplier > 1) {
        badge = `<span class="badge multi">×${entry.cook_multiplier} (${entry.portions} port. · restes)</span>`;
      } else if (entry.custom_label) {
        badge = `<span class="badge libre">Libre</span>`;
      } else if (entry.portions > 0) {
        badge = `<span class="badge port">${entry.portions} port.</span>`;
      }
      return `<div class="meal"><span class="meal-type">${label}</span> <span class="meal-title">${escapeHtml(
        entry.title
      )}</span> ${badge}</div>`;
    };

    const daysHtml = data.days
      .map((day) => {
        const dTitle = formatFrenchDateFull(day.date);
        const cap = dTitle.charAt(0).toUpperCase() + dTitle.slice(1);
        return `
          <div class="day-row">
            <div class="day-name">${escapeHtml(cap)}</div>
            <div class="day-meals">
              ${renderMealHtml('Midi', day.midi)}
              ${renderMealHtml('Soir', day.soir)}
            </div>
          </div>
        `;
      })
      .join('');

    const catsHtml = data.shopping_categories
      .map((cat) => {
        const active = cat.items.filter((it) => !checkedIds.has(it.id));
        if (active.length === 0) return '';
        const itemsHtml = active
          .map(
            (it) => `
            <div class="shop-item">
              <span class="checkbox"></span>
              <span class="item-name">${escapeHtml(it.name)}</span>
              <span class="item-qty">${escapeHtml(it.quantity_display)}</span>
            </div>
          `
          )
          .join('');
        return `
          <div class="shop-cat">
            <h3>${escapeHtml(cat.label)}</h3>
            ${itemsHtml}
          </div>
        `;
      })
      .join('');

    const html = `<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8" />
<title>Menu &amp; Courses — ${escapeHtml(rangeLabel)}</title>
<style>
  @page { size: A4 portrait; margin: 14mm; }
  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: #2b2623; margin: 0; font-size: 12px; line-height: 1.4; }
  h1 { font-size: 18px; margin: 0 0 4px; color: #b85335; }
  .meta { color: #6b625c; font-size: 11px; margin-bottom: 14px; padding-bottom: 8px; border-bottom: 1px solid #e7dfd7; }
  h2 { font-size: 14px; margin: 16px 0 8px; text-transform: uppercase; letter-spacing: 0.04em; color: #4e4640; border-bottom: 1.5px solid #e7dfd7; padding-bottom: 3px; }
  .day-row { display: flex; gap: 12px; padding: 6px 0; border-bottom: 1px solid #f0eae4; page-break-inside: avoid; }
  .day-name { width: 155px; flex-shrink: 0; font-weight: 700; color: #2b2623; }
  .day-meals { flex: 1; display: flex; flex-direction: column; gap: 3px; }
  .meal { display: flex; align-items: baseline; gap: 6px; flex-wrap: wrap; }
  .meal.muted .meal-title { color: #9c938c; font-style: italic; }
  .meal-type { font-size: 10px; text-transform: uppercase; font-weight: 700; color: #7a7069; width: 32px; display: inline-block; }
  .meal-title { font-weight: 600; }
  .badge { font-size: 10px; padding: 1px 6px; border-radius: 99px; font-weight: 600; }
  .badge.multi { background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; }
  .badge.restes { background: #fffbeb; color: #92400e; }
  .badge.libre { background: #eef4ed; color: #4d6b4a; }
  .badge.port { background: #f5f2ee; color: #6b625c; }
  .shop-cat { margin-bottom: 12px; page-break-inside: avoid; }
  .shop-cat h3 { font-size: 12px; margin: 0 0 5px; color: #b85335; }
  .shop-item { display: flex; align-items: center; gap: 8px; padding: 3px 0; border-bottom: 1px dotted #ebe5de; }
  .checkbox { width: 12px; height: 12px; border: 1.5px solid #7a7069; border-radius: 3px; display: inline-block; flex-shrink: 0; }
  .item-name { flex: 1; }
  .item-qty { font-weight: 700; color: #2b2623; }
</style>
</head>
<body>
  <h1>Menu &amp; Liste de courses — ${escapeHtml(rangeLabel)}</h1>
  <div class="meta">
    ${data.base_portions} portions de base (${data.adults} adultes, ${data.children} enfants) ·
    ${data.total_cooked_meals} repas cuisinés · ${data.total_leftover_meals} repas de restes
  </div>
  <h2>Menu de la semaine</h2>
  ${daysHtml}
  <h2>Liste de courses</h2>
  ${catsHtml || '<p>Aucun ingrédient à acheter.</p>'}
</body>
</html>`;

    const iframe = document.createElement('iframe');
    iframe.style.position = 'fixed';
    iframe.style.width = '0';
    iframe.style.height = '0';
    iframe.style.border = '0';
    document.body.appendChild(iframe);
    const doc = iframe.contentWindow?.document;
    if (doc) {
      doc.open();
      doc.write(html);
      doc.close();
      iframe.contentWindow?.focus();
      setTimeout(() => {
        iframe.contentWindow?.print();
        setTimeout(() => {
          document.body.removeChild(iframe);
        }, 1000);
      }, 150);
    } else {
      document.body.removeChild(iframe);
    }
  };

  if (!startDate) return null;

  const currentPortions = portionsOverride ?? data?.base_portions ?? 4;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/45 backdrop-blur-sm flex items-center justify-center p-3 sm:p-5"
      onClick={onClose}
    >
      <div
        className="bg-white border border-warmborder rounded-2xl w-full max-w-3xl max-h-[92vh] flex flex-col shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-5 py-4 border-b border-warmborder bg-linen/70 space-y-3">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-9 h-9 rounded-xl bg-terracotta text-white flex items-center justify-center shrink-0">
                <ShoppingBasket className="w-4 h-4" />
              </div>
              <div className="min-w-0">
                <h2 className="font-bold text-base text-charcoal truncate">
                  Menu &amp; Liste de courses —{' '}
                  {formatFrenchWeekRange(startDate, weeks)}
                </h2>
                <p className="text-xs text-stone-500">
                  {data
                    ? `${data.total_cooked_meals} repas cuisinés · ${data.total_leftover_meals} repas de restes intégrés dans les quantités`
                    : 'Calcul des ingrédients et portions...'}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg text-stone-500 hover:bg-stone-200/70 shrink-0"
              title="Fermer"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Portions selector & export actions */}
          <div className="flex flex-wrap items-center justify-between gap-2.5">
            <div className="flex items-center gap-2 bg-white border border-warmborder rounded-xl px-3 py-1.5">
              <span className="text-xs font-medium text-stone-600">
                Portions / repas :
              </span>
              <button
                type="button"
                onClick={() =>
                  setPortionsOverride(Math.max(1, currentPortions - 1))
                }
                disabled={currentPortions <= 1}
                className="p-1 rounded-md hover:bg-stone-100 text-charcoal disabled:opacity-40"
                title="Réduire"
              >
                <Minus className="w-3.5 h-3.5" />
              </button>
              <span className="text-sm font-bold text-terracotta min-w-[24px] text-center">
                {currentPortions}
              </span>
              <button
                type="button"
                onClick={() =>
                  setPortionsOverride(Math.min(20, currentPortions + 1))
                }
                disabled={currentPortions >= 20}
                className="p-1 rounded-md hover:bg-stone-100 text-charcoal disabled:opacity-40"
                title="Augmenter"
              >
                <Plus className="w-3.5 h-3.5" />
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={handleCopy}
                disabled={!data}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border border-warmborder bg-white hover:bg-linen text-charcoal transition disabled:opacity-40"
              >
                {copiedToast ? (
                  <>
                    <Check className="w-3.5 h-3.5 text-sage" />
                    Copié !
                  </>
                ) : (
                  <>
                    <Copy className="w-3.5 h-3.5" />
                    Copier
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={handleDownloadTxt}
                disabled={!data}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border border-warmborder bg-white hover:bg-linen text-charcoal transition disabled:opacity-40"
              >
                <Download className="w-3.5 h-3.5" />
                Télécharger (.txt)
              </button>
              <button
                type="button"
                onClick={handlePrint}
                disabled={!data}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-semibold bg-terracotta text-white hover:bg-terracotta-hover shadow-sm transition disabled:opacity-40"
              >
                <Printer className="w-3.5 h-3.5" />
                Imprimer / PDF
              </button>
              {mealieEnabled && (
                <>
                  <button
                    type="button"
                    onClick={handleSyncPlanToMealie}
                    disabled={!data || mealieSyncing !== null}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border border-sage/40 bg-sage-soft text-sage hover:bg-sage hover:text-white transition disabled:opacity-40"
                  >
                    <CalendarPlus className="w-3.5 h-3.5" />
                    {mealieSyncing === 'plan'
                      ? 'Envoi...'
                      : 'Planning → Mealie'}
                  </button>
                  <button
                    type="button"
                    onClick={handleSyncShoppingToMealie}
                    disabled={!data || mealieSyncing !== null}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-sage text-white hover:bg-sage/90 shadow-sm transition disabled:opacity-40"
                  >
                    <Send className="w-3.5 h-3.5" />
                    {mealieSyncing === 'shopping'
                      ? 'Envoi...'
                      : 'Courses → Mealie'}
                  </button>
                </>
              )}
            </div>
          </div>

          {mealieFeedback && (
            <div
              className={`text-xs rounded-xl px-3 py-2 border ${
                mealieFeedback.ok
                  ? 'bg-sage-soft/60 border-sage/30 text-charcoal'
                  : 'bg-rose-50 border-rose-200 text-rose-700'
              }`}
            >
              {mealieFeedback.text}
            </div>
          )}
        </div>

        {/* Scrollable vertical body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-6">
          {loading && !data ? (
            <div className="py-14 text-center text-sm text-stone-500">
              Préparation du menu vertical et de la liste de courses...
            </div>
          ) : error ? (
            <div className="bg-rose-50 border border-rose-200 text-rose-700 text-sm rounded-xl p-4">
              {error}
            </div>
          ) : data ? (
            <>
              {/* 1. Vertical Menu */}
              <section className="space-y-3">
                <div className="flex items-center gap-2">
                  <UtensilsCrossed className="w-4 h-4 text-terracotta" />
                  <h3 className="font-bold text-sm text-charcoal">
                    1. Menu vertical de la période
                  </h3>
                </div>

                <div className="border border-warmborder rounded-2xl divide-y divide-warmborder/70 bg-white overflow-hidden">
                  {data.days.map((day) => {
                    const dayTitle = formatFrenchDateFull(day.date);
                    const capTitle =
                      dayTitle.charAt(0).toUpperCase() + dayTitle.slice(1);
                    return (
                      <div
                        key={day.date}
                        className="p-3 sm:px-4 flex flex-col sm:flex-row sm:items-start gap-2 sm:gap-4"
                      >
                        <div className="sm:w-44 shrink-0 text-xs font-bold text-charcoal pt-0.5">
                          {capTitle}
                        </div>
                        <div className="flex-1 space-y-1.5 min-w-0">
                          {[
                            { label: 'Midi', entry: day.midi },
                            { label: 'Soir', entry: day.soir },
                          ].map(({ label, entry }) => {
                            const isEmpty =
                              entry.mode === 'vide' &&
                              entry.portions === 0 &&
                              !entry.custom_label;
                            return (
                              <div
                                key={label}
                                className="flex flex-wrap items-baseline gap-2 text-xs"
                              >
                                <span className="w-8 shrink-0 text-[10px] font-bold uppercase tracking-wide text-stone-500">
                                  {label}
                                </span>
                                <span
                                  className={
                                    isEmpty
                                      ? 'text-stone-400 italic'
                                      : 'font-medium text-charcoal'
                                  }
                                >
                                  {entry.title}
                                </span>
                                {entry.is_leftover && (
                                  <span className="inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full bg-amberwarm-soft text-amber-800 border border-amber-200">
                                    <Repeat className="w-2.5 h-2.5" />
                                    {entry.leftover_source_date &&
                                    entry.leftover_source_meal_type
                                      ? `Restes de ${formatFrenchDayShort(
                                          entry.leftover_source_date
                                        )} · ${
                                          entry.leftover_source_meal_type ===
                                          'midi'
                                            ? 'Midi'
                                            : 'Soir'
                                        }`
                                      : 'Restes'}
                                  </span>
                                )}
                                {!entry.is_leftover &&
                                  entry.cook_multiplier > 1 && (
                                    <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amberwarm-soft text-amber-800 border border-amber-300">
                                      ×{entry.cook_multiplier} ({entry.portions}{' '}
                                      port. · restes)
                                    </span>
                                  )}
                                {!entry.is_leftover &&
                                  entry.cook_multiplier === 1 &&
                                  entry.portions > 0 &&
                                  !entry.custom_label && (
                                    <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-stone-100 text-stone-500">
                                      {entry.portions} port.
                                    </span>
                                  )}
                                {!entry.is_leftover && entry.custom_label && (
                                  <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-sage-soft text-sage">
                                    Libre
                                  </span>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>

              {/* 2. Shopping List */}
              <section className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <ShoppingBasket className="w-4 h-4 text-sage" />
                    <h3 className="font-bold text-sm text-charcoal">
                      2. Liste de courses par rayon
                    </h3>
                  </div>
                  <div className="flex items-center gap-2 text-xs text-stone-500">
                    <span>
                      {remainingItemsCount} / {totalItems} à acheter
                    </span>
                    {checkedIds.size > 0 && (
                      <button
                        type="button"
                        onClick={() => setCheckedIds(new Set())}
                        className="text-terracotta hover:underline font-medium"
                      >
                        Tout décocher
                      </button>
                    )}
                  </div>
                </div>

                {data.mealie_fallback_notice && (
                  <div className="text-xs rounded-xl px-3 py-2 bg-amberwarm-soft/70 border border-amber-300 text-amber-900">
                    {data.mealie_fallback_notice}
                  </div>
                )}

                {!data.mealie_fallback_notice &&
                  (data.mealie_ingredients_used ?? 0) > 0 && (
                    <div className="text-[11px] rounded-xl px-3 py-2 bg-sage-soft/50 border border-sage/30 text-charcoal">
                      Ingrédients détaillés récupérés depuis Mealie pour{' '}
                      <strong>{data.mealie_ingredients_used}</strong> plat(s) lié(s)
                      (complétés par l’estimation Menu Maison pour les autres).
                    </div>
                  )}

                {data.shopping_categories.length === 0 ? (
                  <div className="border border-warmborder rounded-2xl p-6 text-center text-xs text-stone-500">
                    Aucun ingrédient issu du carnet de plats pour cette période.
                  </div>
                ) : (
                  <div className="space-y-3">
                    <p className="text-[11px] text-stone-500">
                      Cochez ce que vous avez déjà à la maison : les articles cochés
                      sont automatiquement exclus lors de la copie, du téléchargement
                      et de l’impression.
                    </p>
                    {data.shopping_categories.map((cat) => (
                      <div
                        key={cat.key}
                        className="border border-warmborder rounded-2xl bg-white overflow-hidden"
                      >
                        <div className="px-4 py-2 bg-linen/70 border-b border-warmborder/70 flex items-center justify-between">
                          <h4 className="font-semibold text-xs text-charcoal">
                            {cat.label}
                          </h4>
                          <span className="text-[11px] text-stone-500">
                            {cat.items.length} article
                            {cat.items.length > 1 ? 's' : ''}
                          </span>
                        </div>
                        <div className="divide-y divide-stone-100">
                          {cat.items.map((it) => {
                            const isChecked = checkedIds.has(it.id);
                            return (
                              <label
                                key={it.id}
                                className="px-4 py-2.5 flex items-start justify-between gap-3 cursor-pointer hover:bg-linen/40 transition"
                              >
                                <div className="flex items-start gap-2.5 min-w-0">
                                  <input
                                    type="checkbox"
                                    checked={isChecked}
                                    onChange={() => toggleChecked(it.id)}
                                    className="mt-0.5 rounded text-sage focus:ring-sage"
                                  />
                                  <div className="min-w-0">
                                    <div
                                      className={`text-xs font-medium ${
                                        isChecked
                                          ? 'line-through text-stone-400'
                                          : 'text-charcoal'
                                      }`}
                                    >
                                      {it.name}
                                    </div>
                                    <div className="text-[11px] text-stone-400 truncate">
                                      {it.dishes.join(' · ')}
                                    </div>
                                  </div>
                                </div>
                                <span
                                  className={`text-xs font-bold shrink-0 ${
                                    isChecked
                                      ? 'line-through text-stone-400'
                                      : 'text-terracotta'
                                  }`}
                                >
                                  {it.quantity_display}
                                </span>
                              </label>
                            );
                          })}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* 3. Custom notes */}
              {data.custom_notes.length > 0 && (
                <section className="space-y-2">
                  <h3 className="font-bold text-xs uppercase tracking-wide text-stone-500">
                    Repas libres notés au planning
                  </h3>
                  <div className="border border-warmborder rounded-xl bg-sage-soft/40 p-3 flex flex-wrap gap-1.5">
                    {data.custom_notes.map((n) => (
                      <span
                        key={n}
                        className="text-xs px-2.5 py-1 rounded-full bg-white border border-sage/30 text-charcoal font-medium"
                      >
                        {n}
                      </span>
                    ))}
                  </div>
                </section>
              )}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
};

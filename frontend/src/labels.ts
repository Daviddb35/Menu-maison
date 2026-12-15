import type {
  DishFrequency,
  ProteinType,
  RichnessLevel,
  SeasonType,
  SlotMode,
  StarchType,
} from './types';

export const ALL_PROTEINS: ProteinType[] = [
  'volaille',
  'viande_rouge',
  'porc',
  'poisson',
  'oeufs_vege',
];

export const PROTEIN_LABELS: Record<ProteinType, string> = {
  volaille: 'Volaille',
  viande_rouge: 'Viande rouge',
  porc: 'Porc',
  poisson: 'Poisson',
  oeufs_vege: 'Végétarien',
};

export const PROTEIN_COLORS: Record<
  ProteinType,
  { bg: string; text: string; bar: string }
> = {
  volaille: {
    bg: 'bg-amber-100/80 border-amber-200',
    text: 'text-amber-900',
    bar: 'bg-amber-400',
  },
  viande_rouge: {
    bg: 'bg-rose-100/80 border-rose-200',
    text: 'text-rose-900',
    bar: 'bg-rose-500',
  },
  porc: {
    bg: 'bg-orange-100/80 border-orange-200',
    text: 'text-orange-900',
    bar: 'bg-orange-400',
  },
  poisson: {
    bg: 'bg-sky-100/80 border-sky-200',
    text: 'text-sky-900',
    bar: 'bg-sky-500',
  },
  oeufs_vege: {
    bg: 'bg-emerald-100/80 border-emerald-200',
    text: 'text-emerald-900',
    bar: 'bg-emerald-500',
  },
};

export function describeDietSummary(allowed?: ProteinType[]): string {
  const list = allowed && allowed.length > 0 ? allowed : ALL_PROTEINS;
  const set = new Set<ProteinType>(list);
  if (set.size === ALL_PROTEINS.length) return 'Tout inclus';
  if (set.size === 1 && set.has('oeufs_vege')) return 'Végétarien';
  if (set.size === 2 && set.has('poisson') && set.has('oeufs_vege')) {
    return 'Pescétarien';
  }
  const excluded = ALL_PROTEINS.filter((p) => !set.has(p));
  if (excluded.length <= 2) {
    return `Sans ${excluded.map((p) => PROTEIN_LABELS[p].toLowerCase()).join(' ni ')}`;
  }
  return list.map((p) => PROTEIN_LABELS[p]).join(', ');
}

export const STARCH_LABELS: Record<StarchType, string> = {
  pates: 'Pâtes',
  riz: 'Riz',
  pommes_de_terre: 'Pommes de terre',
  legumineuses: 'Légumineuses',
  pain_pate: 'Pain / Pâte',
  semoule_cereales: 'Semoule / Céréales',
  aucun: 'Sans féculent',
};

export const RICHNESS_LABELS: Record<RichnessLevel, string> = {
  leger: 'Léger',
  equilibre: 'Équilibré',
  gourmand: 'Gourmand',
};

export const SEASON_LABELS: Record<SeasonType, string> = {
  toute_saison: 'Toute saison',
  printemps_ete: 'Printemps / Été',
  automne_hiver: 'Automne / Hiver',
};

export const FREQUENCY_LABELS: Record<DishFrequency, string> = {
  favori: 'Coup de cœur',
  normal: 'Habituel',
  occasionnel: 'Occasionnel',
};

export const SLOT_MODE_LABELS: Record<SlotMode, string> = {
  auto: 'Auto',
  restes: 'Restes',
  manuel: 'Manuel',
  vide: 'Non prévu',
};

export const WEEKDAY_NAMES_SHORT = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
export const WEEKDAY_NAMES_FULL = [
  'Lundi',
  'Mardi',
  'Mercredi',
  'Jeudi',
  'Vendredi',
  'Samedi',
  'Dimanche',
];

export function getMondayOfWeek(d: Date): Date {
  const copy = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const day = copy.getDay(); // 0 = Sun, 1 = Mon
  const diff = day === 0 ? -6 : 1 - day;
  copy.setDate(copy.getDate() + diff);
  return copy;
}

export function formatIsoDate(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export function addDaysIso(isoDate: string, days: number): string {
  const [y, m, d] = isoDate.split('-').map(Number);
  const dt = new Date(y, m - 1, d);
  dt.setDate(dt.getDate() + days);
  return formatIsoDate(dt);
}

export function formatFrenchDayShort(isoDate: string): string {
  const [y, m, d] = isoDate.split('-').map(Number);
  const dt = new Date(y, m - 1, d);
  const wd = dt.getDay() === 0 ? 6 : dt.getDay() - 1;
  return `${WEEKDAY_NAMES_SHORT[wd]} ${dt.getDate()}`;
}

export function formatFrenchWeekRange(startIso: string, weeks = 1): string {
  const [y1, m1, d1] = startIso.split('-').map(Number);
  const dt1 = new Date(y1, m1 - 1, d1);
  const dt2 = new Date(y1, m1 - 1, d1 + weeks * 7 - 1);
  const fmtMonth = new Intl.DateTimeFormat('fr-FR', { month: 'short' });
  if (dt1.getFullYear() === dt2.getFullYear() && dt1.getMonth() === dt2.getMonth()) {
    return `${dt1.getDate()} – ${dt2.getDate()} ${fmtMonth.format(dt2)} ${dt2.getFullYear()}`;
  }
  if (dt1.getFullYear() === dt2.getFullYear()) {
    return `${dt1.getDate()} ${fmtMonth.format(dt1)} – ${dt2.getDate()} ${fmtMonth.format(dt2)} ${dt2.getFullYear()}`;
  }
  return `${dt1.getDate()} ${fmtMonth.format(dt1)} ${dt1.getFullYear()} – ${dt2.getDate()} ${fmtMonth.format(dt2)} ${dt2.getFullYear()}`;
}

export function formatFrenchDateFull(isoDate: string): string {
  const [y, m, d] = isoDate.split('-').map(Number);
  const dt = new Date(y, m - 1, d);
  return new Intl.DateTimeFormat('fr-FR', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
  }).format(dt);
}

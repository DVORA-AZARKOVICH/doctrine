import type { Echelon } from "@/api/types";

/** Display metadata per echelon, highest first (config.ECHELON_ORDER). */
export const ECHELONS: { id: Echelon; he: string; en: string }[] = [
  { id: "battalion", he: "גדוד", en: "Battalion" },
  { id: "company", he: "פלוגה", en: "Company" },
  { id: "platoon", he: "מחלקה", en: "Platoon" },
  { id: "tank", he: "טנק", en: "Tank" },
];

export function echelonRank(id: Echelon): number {
  const i = ECHELONS.findIndex((e) => e.id === id);
  return i === -1 ? ECHELONS.length : i;
}

export function echelonLabel(id: Echelon): string {
  return ECHELONS.find((e) => e.id === id)?.he ?? id;
}

export function echelonEnglish(id: Echelon): string {
  return ECHELONS.find((e) => e.id === id)?.en ?? id;
}

/** CSS custom property holding the echelon's colour (tokens.css). */
export function echelonColorVar(id: Echelon): string {
  return ECHELONS.some((e) => e.id === id) ? `var(--ech-${id})` : "var(--ink-3)";
}

export function byEchelon<T>(get: (item: T) => Echelon) {
  return (a: T, b: T) => echelonRank(get(a)) - echelonRank(get(b));
}

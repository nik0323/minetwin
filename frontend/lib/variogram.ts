import type { T } from "./i18n.ts";
import type { SceneInfo } from "./scene.ts";

export interface Model { nugget: number; structures: Structure[] }
export interface Structure { sill: number; range_major_m: number; range_minor_m: number; range_vertical_m: number }
/** Distancia media (m), diferencia γ (sin unidad) y pares. */
export type Class = [number, number, number];
/** Dos coordenadas de la separación (m), γ y pares. */
export type Cell = [number, number, number, number];
export type Plane = "horizontal" | "mayor" | "menor";
/** Variografía de una roca (`GET /variography`), sobre leyes en escala normal. */
export interface Vario {
  domain: string; n: number; variance: number; azimuth_deg: number; nugget: number; structures: Structure[];
  /** Modelo de la ley, el que usa el kriging: mismos alcances, otra pepita y otras mesetas. */
  grade: Model;
  center: [number, number, number]; min_pairs: number; directions: Record<string, Class[]>; vertical: Class[];
  scores: Record<string, number>; maps: Record<Plane, Cell[]>;
}
/** `covered_m`: separación máxima de los pares; más allá el modelo extrapola. `range_limit_m`: tope del ajuste. */
export interface Limits { covered_m: number; cell_m: number; range_limit_m: number }
export interface VariographyData extends Limits { scene: SceneInfo; items: Vario[] }

const spherical = (r: number): number => (r >= 1 ? 1 : 1.5 * r - 0.5 * r ** 3);

/** γ del modelo para una separación según sus tres ejes (m). */
export function gamma(v: Model, major: number, minor: number, vertical: number): number {
  if (major === 0 && minor === 0 && vertical === 0) return 0;
  return v.structures.reduce((sum, s) => sum + s.sill * spherical(Math.hypot(major / s.range_major_m, minor / s.range_minor_m, vertical / s.range_vertical_m)), v.nugget);
}
export const totalSill = (v: Model): number => v.structures.reduce((sum, s) => sum + s.sill, v.nugget);

/** Alcances del modelo (m): hasta dónde se parecen dos muestras en cada eje. */
export function ranges(v: Vario): { major: number; minor: number; vertical: number } {
  const most = (key: "range_major_m" | "range_minor_m" | "range_vertical_m") => Math.max(...v.structures.map((s) => s[key]));
  return { major: most("range_major_m"), minor: most("range_minor_m"), vertical: most("range_vertical_m") };
}

/**
 * Contorno del modelo en un plano, donde γ recorre el 80 % de lo que sube: puntos (m) cada 2°.
 * En el horizontal, `azimuth` es hacia dónde apunta el eje mayor; los verticales van a lo largo de su eje.
 */
export function contour(v: Vario, plane: Plane, azimuth: number): [number, number][] {
  const level = v.nugget + 0.8 * (totalSill(v) - v.nugget);
  const at = (u: number, w: number): number => {
    if (plane === "mayor") return gamma(v, u, 0, w);
    if (plane === "menor") return gamma(v, 0, u, w);
    const a = (azimuth * Math.PI) / 180;
    return gamma(v, u * Math.sin(a) + w * Math.cos(a), u * Math.cos(a) - w * Math.sin(a), 0);
  };
  return Array.from({ length: 181 }, (_, i) => {
    const a = (i * 2 * Math.PI) / 180, u = Math.sin(a), w = Math.cos(a);
    let near = 0, far = 600;
    for (let k = 0; k < 30; k++) { const r = (near + far) / 2; if (at(u * r, w * r) < level) near = r; else far = r; }
    return [u * near, w * near];
  });
}

/** γ del modelo a `h` metros hacia un azimut (°), con el elipsoide en su orientación. */
export function towards(v: Vario, h: number, azimuth: number): number {
  const off = ((azimuth - v.azimuth_deg) * Math.PI) / 180;
  return gamma(v, h * Math.cos(off), h * Math.sin(off), 0);
}

/** Parte del parecido (fracción) que ya se perdió a `h` metros en la mejor dirección, según el modelo de la ley. */
export const lost = (v: Vario, h: number): number => gamma(v.grade, h, 0, 0) / totalSill(v.grade);

/** El ajuste llegó a su tope: el alcance real podría ser mayor. */
export const capped = (range: number, limits: Limits): boolean => range >= limits.range_limit_m * 0.999;

/** Alcance en palabras, con su unidad. Uno en el tope no es un resultado: solo se sabe que supera lo que cubren los datos. */
export const reach = (t: T, range: number, limits: Limits): string => (capped(range, limits) ? t("más de {0} m", limits.covered_m) : `${Math.round(range)} m`);

/** Cuánto más se diferencian dos muestras típicas en un azimut que en el elegido (fracción). γ es un cuadrado. */
export const penalty = (v: Vario, azimuth: number): number => Math.sqrt((v.scores[azimuth] ?? NaN) / (v.scores[v.azimuth_deg] ?? NaN)) - 1;

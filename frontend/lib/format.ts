import { msg, type Msg, type T } from "./i18n.ts";
import type { Origin, Unit } from "./types.ts";

/** Nombre a la vista de cada tipo de origen. */
export const KINDS: Record<Origin, Msg> = { dato: msg("Dato"), calculo: msg("Calculado"), ley: msg("Ley"), referencia: msg("Con referencia"), supuesto: msg("Sin fuente") };

const NBSP = "\u00a0";

/** Número con miles separados por espacio y punto decimal, como en el resto del proyecto. */
export function num(value: number, digits = 0): string {
  const [whole = "0", part] = Math.abs(value).toFixed(digits).split(".");
  const zero = Number(Math.abs(value).toFixed(digits)) === 0;
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, NBSP);
  return (value < 0 && !zero ? "−" : "") + grouped + (part ? `.${part}` : "");
}

/** Igual que `num`, con el signo siempre a la vista. */
export const signed = (value: number, digits = 0): string => {
  const text = num(value, digits);
  return value > 0 && Number(value.toFixed(digits)) !== 0 ? `+${text}` : text;
};

/** Dos valores con la unidad una sola vez: "4.5 a 5.5 %". */
export function range(t: T, from: number, to: number, unit: Unit): string {
  const low = withUnit(t, from, unit), cut = low.lastIndexOf(NBSP);
  return t("{0} a {1}", cut > 0 && !/\d$/.test(low) ? low.slice(0, cut) : low, withUnit(t, to, unit));
}

/** Monto en palabras, sin signo: "287 millones de dólares". */
export const amount = (t: T, usd: number): string => {
  const whole = Math.round(Math.abs(usd) / 1e6);
  return whole === 0 ? t("menos de un millón de dólares") : whole === 1 ? t("1 millón de dólares") : t("{0} millones de dólares", num(whole));
};

/** "2026-11" a "noviembre de 2026", en el idioma de la página. */
export const month = (t: T, text: string): string => {
  const at = Date.parse(`${text}-01T00:00:00Z`);
  return Number.isNaN(at) ? text : new Intl.DateTimeFormat(t.lang, { month: "long", year: "numeric", timeZone: "UTC" }).format(at);
};

/** USD a millones de USD. */
export const millions = (usd: number): string => num(usd / 1e6);

const trimmed = (value: number, most: number): string => {
  for (let digits = 0; digits < most; digits++) {
    if (Math.abs(Number(value.toFixed(digits)) - value) < 1e-9) return num(value, digits);
  }
  return num(value, most);
};

/** Enumeración: "a, b y c". */
export const listed = (t: T, names: string[]): string => new Intl.ListFormat(t.lang, { type: "conjunction" }).format(names);

/** Valor de un supuesto con su unidad. */
export function withUnit(t: T, value: number, unit: Unit): string {
  switch (unit) {
    case "usd_oz": return `${trimmed(value, 0)}${NBSP}USD/oz`;
    case "usd_t": return `${trimmed(value, 4)}${NBSP}USD/t`;
    case "musd": return `${num(value / 1e6)}${NBSP}${t("millones USD")}`;
    case "percent": return `${trimmed(value * 100, 1)}${NBSP}%`;
    case "change": {
      const change = Math.round((value - 1) * 100);
      return change === 0 ? t("sin cambio") : `${signed(change)}${NBSP}%`;
    }
    case "mt_y": return `${trimmed(value, 1)}${NBSP}${t("Mt/año")}`;
    case "years": return `${trimmed(value, 1)}${NBSP}${t("años")}`;
    case "degrees": return `${trimmed(value, 0)}°`;
    case "count": return trimmed(value, 1);
  }
}

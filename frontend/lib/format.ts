import type { Origin, Unit } from "./types.ts";

/** Nombre a la vista de cada tipo de origen. */
export const KINDS: Record<Origin, string> = { dato: "Dato", calculo: "Calculado", ley: "Ley", referencia: "Con referencia", supuesto: "Sin fuente" };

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
export function range(from: number, to: number, unit: Unit): string {
  const low = withUnit(from, unit), cut = low.lastIndexOf(NBSP);
  return `${cut > 0 && !/\d$/.test(low) ? low.slice(0, cut) : low} a ${withUnit(to, unit)}`;
}

/** Monto en palabras, sin signo: "287 millones de dólares". */
export const amount = (usd: number): string => {
  const whole = Math.round(Math.abs(usd) / 1e6);
  return whole === 0 ? "menos de un millón de dólares" : `${num(whole)} ${whole === 1 ? "millón" : "millones"} de dólares`;
};

const MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
/** "2026-11" a "noviembre de 2026". */
export const month = (text: string): string => {
  const [year, number] = text.split("-");
  return `${MONTHS[Number(number) - 1] ?? text} de ${year}`;
};

/** USD a millones de USD. */
export const millions = (usd: number): string => num(usd / 1e6);

const trimmed = (value: number, most: number): string => {
  for (let digits = 0; digits < most; digits++) {
    if (Math.abs(Number(value.toFixed(digits)) - value) < 1e-9) return num(value, digits);
  }
  return num(value, most);
};

/** Valor de un supuesto con su unidad. */
/** Enumeración: "a, b y c". */
export const listed = (names: string[]): string => names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} y ${names[names.length - 1]}`;

export function withUnit(value: number, unit: Unit): string {
  switch (unit) {
    case "usd_oz": return `${trimmed(value, 0)}${NBSP}USD/oz`;
    case "usd_t": return `${trimmed(value, 4)}${NBSP}USD/t`;
    case "musd": return `${num(value / 1e6)}${NBSP}millones USD`;
    case "percent": return `${trimmed(value * 100, 1)}${NBSP}%`;
    case "change": {
      const change = Math.round((value - 1) * 100);
      return change === 0 ? "sin cambio" : `${signed(change)}${NBSP}%`;
    }
    case "mt_y": return `${trimmed(value, 1)}${NBSP}Mt/año`;
    case "years": return `${trimmed(value, 1)}${NBSP}años`;
    case "degrees": return `${trimmed(value, 0)}°`;
    case "count": return trimmed(value, 1);
  }
}

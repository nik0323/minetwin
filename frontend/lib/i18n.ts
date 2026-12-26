import type { ReactNode } from "react";

/** Idiomas de la web, con su nombre en el propio idioma. El español es el original. */
export const LANGS = { es: "Español", en: "English", pt: "Português", fr: "Français", zh: "中文", ja: "日本語" } as const;
export type Lang = keyof typeof LANGS;
export const COOKIE = "lang";
export const isLang = (text: string | undefined): text is Lang => text !== undefined && Object.hasOwn(LANGS, text);

/** Texto en español que todavía hay que pasar por `t`. No es un `string`, para que mostrarlo sin traducir no compile. */
export type Msg = { readonly __msg: true };
export const msg = (text: string): Msg => text as unknown as Msg;

export type Messages = Record<string, string>;
type Plain = string | number | boolean | null | undefined;
export interface T {
  /** Traduce; `{0}`, `{1}`… son los valores. Sin traducción queda el español. */
  (text: string | Msg, ...values: Plain[]): string;
  /** Lo mismo cuando algún valor es un elemento, como un enlace. */
  rich(text: string | Msg, ...values: ReactNode[]): ReactNode;
  lang: Lang;
}

const PLACE = /\{(\d+)\}/;
const shown = (value: Plain): string => (value === null || value === undefined || typeof value === "boolean" ? "" : String(value));

export function translator(lang: Lang, messages: Messages): T {
  const find = (text: string | Msg): string => { const key = text as string; return messages[key] || key; };
  const t = ((text: string | Msg, ...values: Plain[]) => find(text).split(PLACE).map((part, i) => (i % 2 ? shown(values[Number(part)]) : part)).join("")) as T;
  // Los elementos van sueltos en un arreglo fijo: su posición sirve de clave.
  t.rich = (text, ...values) => createParts(find(text).split(PLACE).map((part, i) => (i % 2 ? values[Number(part)] : part)));
  t.lang = lang;
  return t;
}
/** Un fragmento con hijos fijos, sin pedir claves. */
let createParts: (parts: ReactNode[]) => ReactNode = (parts) => parts;
export const useFragments = (make: typeof createParts): void => { createParts = make; };

/** El idioma que pide el navegador (`Accept-Language`), si la web lo tiene. */
export function preferred(header: string | null): Lang | null {
  const asked = (header ?? "").split(",").map((part) => { const [tag = "", q] = part.trim().split(";q="); return { tag: tag.slice(0, 2).toLowerCase(), q: q === undefined ? 1 : Number(q) }; });
  return asked.sort((a, b) => b.q - a.q).map((a) => a.tag).find(isLang) ?? null;
}

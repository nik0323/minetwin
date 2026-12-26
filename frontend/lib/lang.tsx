"use client";
import { createContext, createElement, Fragment, useContext, useMemo } from "react";
import { type Lang, type Messages, type T, translator, useFragments } from "./i18n.ts";

useFragments((parts) => createElement(Fragment, null, ...parts));
const Current = createContext<T>(translator("es", {}));

/** El idioma de la página y sus textos, que llegan del servidor. */
export function LangProvider({ lang, messages, children }: { lang: Lang; messages: Messages; children: React.ReactNode }) {
  const t = useMemo(() => translator(lang, messages), [lang, messages]);
  return <Current value={t}>{children}</Current>;
}
export const useT = (): T => useContext(Current);

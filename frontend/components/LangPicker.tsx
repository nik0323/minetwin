"use client";
import { useRouter } from "next/navigation";
import { COOKIE, LANGS, type Lang } from "@/lib/i18n";
import { useT } from "@/lib/lang";

/** Selector de idioma: guarda la elección un año y vuelve a pedir la página, sin perder lo que la persona movió. */
export default function LangPicker() {
  const t = useT(), router = useRouter();
  const choose = (lang: Lang) => { document.cookie = `${COOKIE}=${lang}; path=/; max-age=31536000; samesite=lax`; router.refresh(); };
  return (
    <label className="lang">
      <svg viewBox="0 0 24 24" aria-hidden><circle cx="12" cy="12" r="9" /><path d="M3 12 H21 M12 3 C6.5 8.5 6.5 15.5 12 21 C17.5 15.5 17.5 8.5 12 3" /></svg>
      <span aria-hidden>{LANGS[t.lang]}</span>
      <select value={t.lang} onChange={(e) => choose(e.target.value as Lang)} aria-label={t("Idioma")}>{Object.entries(LANGS).map(([lang, name]) => <option key={lang} value={lang} lang={lang}>{name}</option>)}</select>
    </label>
  );
}

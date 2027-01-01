"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import LangPicker from "./LangPicker";
import Logo from "./Logo";
import MenuArt from "./MenuArt";
import { useT } from "@/lib/lang";
import { msg, type Msg } from "@/lib/i18n";

/** Dirección, nombre y la pregunta que responde la página. */
type Item = readonly [string, Msg, Msg];
/** Una página, o un grupo con su nombre. */
const MENU: readonly (Item | { name: Msg; pages: readonly Item[] })[] = [
  ["/en-un-minuto", msg("En un minuto"), msg("Qué se hizo, qué salió y qué enseñó")],
  ["/recorrido", msg("Recorrido"), msg("Del sondaje al negocio en cinco pasos")],
  { name: msg("Yacimiento"), pages: [["/rocas", msg("Rocas"), msg("¿Por qué estimar cada una por separado?")], ["/variografia", msg("Variografía"), msg("¿Hasta dónde se parecen dos muestras?")], ["/estimacion", msg("Estimación"), msg("¿Qué ley tiene lo que nadie perforó?")], ["/recursos", msg("Recursos"), msg("¿Cuánto oro hay?")]] },
  { name: msg("Mina y negocio"), pages: [["/rajo", msg("Rajo y plan"), msg("¿Hasta dónde conviene cavar?")], ["/economia", msg("Economía"), msg("¿Se gana dinero? Prueba otros supuestos")], ["/precio-del-oro", msg("Precio del oro"), msg("¿Con qué precio evaluar?")]] },
  { name: msg("ML y planta"), pages: [["/machine-learning", msg("Sondajes"), msg("¿Se puede predecir el oro de una muestra?")], ["/planta", msg("Planta"), msg("¿Se puede adelantar al laboratorio?")], ["/molienda", msg("Molienda"), msg("¿Conviene moler más fino?")]] },
  ["/como-esta-hecho", msg("Cómo está hecho"), msg("Del archivo crudo a la pantalla")],
];

export default function Nav() {
  const t = useT();
  const path = usePathname(), [open, set] = useState<string | null>(null), bar = useRef<HTMLElement>(null);
  useEffect(() => set(null), [path]);
  useEffect(() => {
    if (open === null) return;
    const away = (e: PointerEvent) => { if (!bar.current?.contains(e.target as Node)) set(null); };
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape") { set(null); bar.current?.querySelector<HTMLElement>("[aria-expanded=true]")?.focus(); } };
    document.addEventListener("pointerdown", away); document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", away); document.removeEventListener("keydown", escape); };
  }, [open]);
  // En el celular, el menú siempre parte desde arriba.
  useEffect(() => { if (open === "menu") bar.current?.querySelector("nav")?.scrollTo(0, 0); }, [open]);
  const link = ([href, name, about]: Item) => <Link key={href} href={href} aria-current={path === href ? "page" : undefined}><MenuArt of={href} /><b>{t(name)}</b><small>{t(about)}</small></Link>;
  return (
    <header className={path === "/" ? "nav nav-over" : "nav"} data-open={open !== null || undefined} ref={bar}>
      <Link href="/" className="mark" aria-label={t("minetwin, inicio")}><Logo />minetwin</Link>
      <LangPicker />
      <button type="button" className="menu-button" aria-expanded={open !== null} aria-controls="menu" onClick={() => set(open === null ? "menu" : null)}>{open === null ? t("Menú") : t("Cerrar")}</button>
      <nav aria-label={t("Páginas")} id="menu" data-open={open !== null || undefined}>
        {MENU.map((item, i) => "pages" in item ? (
          <div key={i} className="nav-group" data-open={open === `${i}` || undefined}>
            <button type="button" aria-expanded={open === `${i}`} data-here={item.pages.some(([href]) => href === path) || undefined} onClick={() => set(open === `${i}` ? null : `${i}`)}>{t(item.name)}</button>
            <h2>{t(item.name)}</h2><div>{item.pages.map(link)}</div>
          </div>
        ) : link(item))}
      </nav>
    </header>
  );
}

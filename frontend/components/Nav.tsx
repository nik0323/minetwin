"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import Logo from "./Logo";
import MenuArt from "./MenuArt";

/** Dirección, nombre y la pregunta que responde la página. */
type Item = readonly [string, string, string];
/** Una página, o un grupo con su nombre. */
const MENU: readonly (Item | { name: string; pages: readonly Item[] })[] = [
  ["/recorrido", "Recorrido", "Del sondaje al negocio en cinco pasos"],
  { name: "Yacimiento", pages: [["/rocas", "Rocas", "¿Por qué estimar cada una por separado?"], ["/variografia", "Variografía", "¿Hasta dónde se parecen dos muestras?"], ["/estimacion", "Estimación", "¿Qué ley tiene lo que nadie perforó?"], ["/recursos", "Recursos", "¿Cuánto oro hay?"]] },
  { name: "Mina y negocio", pages: [["/rajo", "Rajo y plan", "¿Hasta dónde conviene cavar?"], ["/economia", "Economía", "¿Se gana dinero? Prueba otros supuestos"], ["/precio-del-oro", "Precio del oro", "¿Con qué precio evaluar?"]] },
  { name: "Machine learning", pages: [["/machine-learning", "Sondajes", "¿Se puede predecir el oro de una muestra?"], ["/planta", "Planta", "¿Se puede adelantar al laboratorio?"]] },
  ["/como-esta-hecho", "Cómo está hecho", "Del archivo crudo a la pantalla"],
];

export default function Nav() {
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
  const link = ([href, name, about]: Item) => <Link key={href} href={href} aria-current={path === href ? "page" : undefined}><MenuArt of={href} /><b>{name}</b><small>{about}</small></Link>;
  return (
    <header className={path === "/" ? "nav nav-over" : "nav"} data-open={open !== null || undefined} ref={bar}>
      <Link href="/" className="mark" aria-label="minetwin, inicio"><Logo />minetwin</Link>
      <button type="button" className="menu-button" aria-expanded={open !== null} aria-controls="menu" onClick={() => set(open === null ? "menu" : null)}>{open === null ? "Menú" : "Cerrar"}</button>
      <nav aria-label="Páginas" id="menu" data-open={open !== null || undefined}>
        {MENU.map((item) => "pages" in item ? (
          <div key={item.name} className="nav-group" data-open={open === item.name || undefined}>
            <button type="button" aria-expanded={open === item.name} data-here={item.pages.some(([href]) => href === path) || undefined} onClick={() => set(open === item.name ? null : item.name)}>{item.name}</button>
            <h2>{item.name}</h2><div>{item.pages.map(link)}</div>
          </div>
        ) : link(item))}
      </nav>
    </header>
  );
}

"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import Logo from "./Logo";

type Item = readonly [string, string];
/** Una página, o un grupo con su nombre. */
const MENU: readonly (Item | { name: string; pages: readonly Item[] })[] = [
  ["/recorrido", "Recorrido"],
  { name: "Yacimiento", pages: [["/rocas", "Rocas"], ["/variografia", "Variografía"], ["/estimacion", "Estimación"], ["/recursos", "Recursos"]] },
  { name: "Mina y negocio", pages: [["/rajo", "Rajo y plan"], ["/economia", "Economía"], ["/precio-del-oro", "Precio del oro"]] },
  { name: "Machine learning", pages: [["/machine-learning", "Sondajes"], ["/planta", "Planta"]] },
  ["/como-esta-hecho", "Cómo está hecho"],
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
  const link = ([href, name]: Item) => <Link key={href} href={href} aria-current={path === href ? "page" : undefined}>{name}</Link>;
  return (
    <header className={path === "/" ? "nav nav-over" : "nav"} ref={bar}>
      <Link href="/" className="mark" aria-label="minetwin, inicio"><Logo />minetwin</Link>
      <button type="button" className="menu-button" aria-expanded={open !== null} aria-controls="menu" onClick={() => set(open === null ? "menu" : null)}>{open === null ? "Menú" : "Cerrar"}</button>
      <nav aria-label="Páginas" id="menu" data-open={open !== null || undefined}>
        {MENU.map((item) => "pages" in item ? (
          <div key={item.name} className="nav-group" data-open={open === item.name || undefined}>
            <button type="button" aria-expanded={open === item.name} data-here={item.pages.some(([href]) => href === path) || undefined} onClick={() => set(open === item.name ? null : item.name)}>{item.name}</button>
            <div>{item.pages.map(link)}</div>
          </div>
        ) : link(item))}
      </nav>
    </header>
  );
}

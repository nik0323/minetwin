"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import Logo from "./Logo";

const LINKS = [["/recorrido", "Recorrido"], ["/variografia", "Variografía"], ["/economia", "Economía"], ["/como-esta-hecho", "Cómo está hecho"]] as const;

export default function Nav() {
  const path = usePathname();
  return (
    <header className={path === "/" ? "nav nav-over" : "nav"}>
      <Link href="/" className="mark" aria-label="minetwin, inicio"><Logo />minetwin</Link>
      <nav aria-label="Páginas">
        {LINKS.map(([href, name]) => <Link key={href} href={href} aria-current={path === href ? "page" : undefined}>{name}</Link>)}
      </nav>
    </header>
  );
}

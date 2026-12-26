"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

// Cada etapa de la Fase 9 agrega aquí su página.
const LINKS = [["/", "Recorrido"], ["/variografia", "Variografía"], ["/economia", "Economía"]] as const;

export default function Nav() {
  const path = usePathname();
  return (
    <header className="nav">
      <Link href="/" className="mark">minetwin</Link>
      <nav aria-label="Páginas">
        {LINKS.map(([href, name]) => (
          <Link key={href} href={href} aria-current={path === href ? "page" : undefined}>{name}</Link>
        ))}
      </nav>
    </header>
  );
}

"use client";
import { useT } from "@/lib/lang";
/** Página sin datos: qué falta y cómo resolverlo. */
export default function NoData({ what }: { what: string }) {
  const t = useT();
  return (
    <main className="page empty"><h1>{t("No hay datos para mostrar")}</h1>
      <p>{t("La página está bien, pero la API de datos no responde o todavía no tiene {0}.", what)}</p>
      <p>{t.rich("Levanta el proyecto con {0}, carga los datos con {1} y vuelve a abrir esta página.", <code>make up</code>, <code>make load-postgis</code>)}</p>
    </main>
  );
}

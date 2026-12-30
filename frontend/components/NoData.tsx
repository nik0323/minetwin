"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useT } from "@/lib/lang";
/** Página sin datos: qué falta y cómo resolverlo. */
export default function NoData({ what }: { what: string }) {
  const t = useT(), router = useRouter(), [tries, count] = useState(0);
  useEffect(() => {
    // La API puede estar todavía arrancando: se vuelve a pedir un par de veces sin que la persona haga nada.
    if (tries >= 3) return;
    const timer = setTimeout(() => { count(tries + 1); router.refresh(); }, 5000);
    return () => clearTimeout(timer);
  }, [tries, router]);
  return (
    <main className="page empty"><h1>{t("No hay datos para mostrar")}</h1>
      <p>{t("La página está bien, pero la API de datos no responde o todavía no tiene {0}.", what)}</p>
      <p><button type="button" className="go" onClick={() => window.location.reload()}>{t("Volver a intentar")}</button></p>
      <p>{t.rich("Si lo corres en tu equipo, levanta el proyecto con {0}, carga los datos con {1} y vuelve a abrir esta página.", <code>make up</code>, <code>make load-postgis</code>)}</p>
    </main>
  );
}

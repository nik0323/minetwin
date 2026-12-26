import type { Metadata } from "next";
import { connection } from "next/server";
import Simulator from "@/components/Simulator";
import Sources from "@/components/Sources";
import { economics } from "@/lib/server";

export const metadata: Metadata = { title: "Economía" };

export default async function Page({ searchParams }: PageProps<"/economia">) {
  await connection();
  const given = Object.entries(await searchParams).filter((e): e is [string, string] => typeof e[1] === "string");
  const found = await economics();
  if (!found) {
    return (
      <main className="page empty"><h1>No hay datos para mostrar</h1>
        <p>La página está bien, pero la API de datos no responde o todavía no tiene un plan minero cargado.</p>
        <p>Levanta el proyecto con <code>make up</code>, carga los datos con <code>make load-postgis</code> y vuelve a abrir esta página.</p>
      </main>
    );
  }
  return (
    <main className="page">
      <header className="lead"><h1>¿Conviene abrir esta mina?</h1>
        <p>Un yacimiento puede tener mucho oro y aun así no ser negocio. Cambia el precio, los costos o la inversión: el plan de la mina se vuelve a calcular entero y te dice cuánto queda.</p></header>
      <Simulator info={found.info} risk={found.risk} query={new URLSearchParams(given).toString()} />
      <Sources rows={found.info.assumptions} />
    </main>
  );
}

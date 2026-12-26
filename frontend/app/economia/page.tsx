import type { Metadata } from "next";
import { connection } from "next/server";
import NoData from "@/components/NoData";
import Simulator from "@/components/Simulator";
import Sources from "@/components/Sources";
import { economics } from "@/lib/server";
import { getT } from "@/lib/server-lang";

export const generateMetadata = async (): Promise<Metadata> => ({ title: (await getT())("Economía") });

export default async function Page() {
  const t = await getT();
  await connection();
  const found = await economics();
  if (!found) return <NoData what={t("un plan minero cargado")} />;
  return (
    <main className="page">
      <header className="lead"><h1>{t("¿Conviene abrir esta mina?")}</h1>
        <p>{t("Un yacimiento puede tener mucho oro y aun así no ser negocio. Este se calcula con los sondajes de un curso universitario y costos tomados de proyectos reales. Cambia el precio, los costos o la inversión: el plan de la mina se vuelve a calcular entero y te dice cuánto queda.")}</p></header>
      <Simulator info={found.info} risk={found.risk} unsold={found.unsold} />
      <Sources rows={found.info.assumptions} />
    </main>
  );
}

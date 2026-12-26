import type { Metadata } from "next";
import { connection } from "next/server";
import Explorer from "@/components/Explorer";
import NoData from "@/components/NoData";
import { variography } from "@/lib/server";
import { getT } from "@/lib/server-lang";

export const generateMetadata = async (): Promise<Metadata> => ({ title: (await getT())("Variografía") });

export default async function Page() {
  const t = await getT();
  await connection();
  const data = await variography();
  if (!data?.items.length) return <NoData what={t("la variografía cargada")} />;
  return (
    <main className="page">
      <header className="lead"><h1>{t("¿Hasta dónde se parece la roca?")}</h1>
        <p>{t("Dos muestras cercanas suelen tener una cantidad de oro parecida; dos lejanas, no. El elipsoide marca hasta qué distancia vale ese parecido en cada dirección. De ahí sale cuánto pesa cada muestra al estimar.")}</p></header>
      <Explorer data={data} />
    </main>
  );
}

import type { Metadata } from "next";
import { connection } from "next/server";
import Explorer from "@/components/Explorer";
import NoData from "@/components/NoData";
import { variography } from "@/lib/server";

export const metadata: Metadata = { title: "Variografía" };

export default async function Page() {
  await connection();
  const data = await variography();
  if (!data?.items.length) return <NoData what="la variografía cargada" />;
  return (
    <main className="page">
      <header className="lead"><h1>¿Hasta dónde se parece la roca?</h1>
        <p>Dos muestras cercanas suelen tener una cantidad de oro parecida; dos lejanas, no. El elipsoide marca hasta qué distancia vale ese parecido en cada dirección, y con él se decide cuánto pesa cada muestra al estimar.</p></header>
      <Explorer data={data} />
    </main>
  );
}

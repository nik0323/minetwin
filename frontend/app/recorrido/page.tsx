import type { Metadata } from "next";
import { connection } from "next/server";
import Journey from "@/components/Journey";
import NoData from "@/components/NoData";
import { journey } from "@/lib/server";
import { getT } from "@/lib/server-lang";

export const generateMetadata = async (): Promise<Metadata> => ({ title: (await getT())("Recorrido") });

export default async function Page() {
  const t = await getT();
  await connection();
  const data = await journey();
  return data ? <Journey data={data} /> : <NoData what={t("el modelo del yacimiento cargado")} />;
}

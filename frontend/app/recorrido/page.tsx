import type { Metadata } from "next";
import { connection } from "next/server";
import Journey from "@/components/Journey";
import NoData from "@/components/NoData";
import { journey } from "@/lib/server";

export const metadata: Metadata = { title: "Recorrido" };

export default async function Page() {
  await connection();
  const data = await journey();
  return data ? <Journey data={data} /> : <NoData what="el modelo del yacimiento cargado" />;
}

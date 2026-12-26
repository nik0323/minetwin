import { connection } from "next/server";
import Journey from "@/components/Journey";
import NoData from "@/components/NoData";
import { journey } from "@/lib/server";

export default async function Home() {
  await connection();
  const data = await journey();
  return data ? <Journey data={data} /> : <NoData what="el modelo del yacimiento cargado" />;
}

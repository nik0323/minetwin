import type { Metadata } from "next";
import { connection } from "next/server";
import Link from "next/link";
import Method from "@/components/Method";
import NoData from "@/components/NoData";
import PriceHistory from "@/components/PriceHistory";
import { month, num } from "@/lib/format";
import { prices } from "@/lib/server";

export const metadata: Metadata = { title: "Precio del oro" };

const MEANS = [["mean_1y", "Último año"], ["mean_3y", "Últimos 3 años"], ["mean_5y", "Últimos 5 años"], ["mean_10y", "Últimos 10 años"]] as const;
const WHO: Record<string, string> = { worldbank_pink_sheet: "Banco Mundial", cochilco_gold: "Cochilco" };
export default async function Page() {
  await connection();
  const data = await prices();
  if (!data) return <NoData what="los precios" />;
  const last = data.months[data.months.length - 1];
  return (
    <main className="page lab">
      <header className="lead"><h1>¿Qué precio del oro usar?</h1><p>Es lo que más mueve el resultado, y nadie sabe cuánto valdrá en cinco años. El proyecto usa un valor prudente, bajo el actual.</p></header>
      <section className="reach"><p>El proyecto se evalúa con <b>{num(data.base_usd_oz)} USD por onza</b>, cerca del promedio de cinco años. {last && <>En {month(last[0])} estaba en <b>{num(last[1])}</b>.</>}</p></section>
      <section className="panel-wide"><h2>Cómo se ha movido</h2><PriceHistory data={data} />
        <dl className="facts">{MEANS.map(([key, name]) => <div key={key}><dt>{name}</dt><dd>{num(data.means[key] ?? 0)} <small>USD/oz</small></dd></div>)}</dl>
        <p className="read">Promedios de cada período. <Link href="/economia">Prueba otro precio en el simulador</Link>.</p></section>
      <section className="panel-wide"><h2>¿Se puede confiar en la serie?</h2><p className="intro">Se comparó con una segunda fuente, mes a mes, en {num(data.check.months)} meses. La diferencia típica es de {num(data.check.median * 100, 1)}{"\u00a0"}%; la mayor, de {num(data.check.worst * 100, 1)}{"\u00a0"}%.</p>
        <ul className="docs">{data.sources.map((s) => <li key={s.name}><a href={s.url}>{WHO[s.name] ?? s.name}</a><span>{s.citation}. Se usa como {s.role === "principal" ? "serie principal" : "contraste"}.</span></li>)}</ul><Method of="precio" /></section>
    </main>
  );
}

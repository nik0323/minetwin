import type { Metadata } from "next";
import { connection } from "next/server";
import Link from "next/link";
import Method from "@/components/Method";
import NoData from "@/components/NoData";
import PriceHistory from "@/components/PriceHistory";
import { month, num } from "@/lib/format";
import { prices } from "@/lib/server";
import { getT } from "@/lib/server-lang";
import { msg, type Msg } from "@/lib/i18n";

export const generateMetadata = async (): Promise<Metadata> => ({ title: (await getT())("Precio del oro") });

const MEANS = [["mean_1y", msg("Último año")], ["mean_3y", msg("Últimos 3 años")], ["mean_5y", msg("Últimos 5 años")], ["mean_10y", msg("Últimos 10 años")]] as const;
const WHO: Record<string, Msg> = { worldbank_pink_sheet: msg("Banco Mundial"), cochilco_gold: msg("Cochilco") };
export default async function Page() {
  const t = await getT();
  await connection();
  const data = await prices();
  if (!data) return <NoData what={t("los precios")} />;
  const last = data.months[data.months.length - 1], five = data.means.mean_5y, near = five !== undefined && Math.abs(data.base_usd_oz / five - 1) < 0.05, below = last !== undefined && data.base_usd_oz < last[1], { check } = data;
  return (
    <main className="page lab">
      <header className="lead"><h1>{t("¿Qué precio del oro usar?")}</h1><p>{t("Es lo que más mueve el resultado, y nadie sabe cuánto valdrá en cinco años. El proyecto usa un valor fijo{0} y prueba qué pasa si cambia.", below && t(", más bajo que el actual,"))}</p></header>
      <section className="reach"><p>{t.rich("El proyecto se evalúa con {0}{1}. {2}", <b>{t("{0} USD por onza", num(data.base_usd_oz))}</b>, near && t(", cerca del promedio de cinco años"), last && <>{t.rich("En {0} estaba en {1}.", month(t, last[0]), <b>{num(last[1])}</b>)}</>)}</p></section>
      <section className="panel-wide"><h2>{t("Cómo se ha movido")}</h2><PriceHistory data={data} />
        <dl className="facts">{MEANS.map(([key, name]) => <div key={key}><dt>{t(name)}</dt><dd>{num(data.means[key] ?? 0)} <small>{t("USD/oz")}</small></dd></div>)}</dl>
        <p className="read">{t.rich("Promedios de cada período. {0}.", <Link href="/economia">{t("Prueba otro precio en el simulador")}</Link>)}</p></section>
      <section className="panel-wide"><h2>{t("¿Se puede confiar en la serie?")}</h2><p className="intro">{t("Se comparó con otra publicación, mes a mes, entre {0} y {1}. La diferencia típica es de {2} %; la mayor, de {3} %, en {4}. {5}", month(t, check.first), month(t, check.last), num(check.median * 100, 1), num(check.worst * 100, 1), month(t, check.worst_month), last && last[0] > check.last && t("Los meses posteriores no tienen con qué compararse."))}</p>
        <ul className="docs">{data.sources.map((s) => <li key={s.name}><a href={s.url}>{t(WHO[s.name] ?? s.name)}</a><span>{t("{0}. Se usa como {1}.", t(s.citation), s.role === "principal" ? t("serie principal") : t("contraste"))}</span></li>)}</ul><Method of="precio" /></section>
    </main>
  );
}

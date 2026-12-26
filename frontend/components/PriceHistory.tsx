"use client";
import { useState } from "react";
import { month, num } from "@/lib/format";
import { lastYears, type PricesData } from "@/lib/pages";
import Curve from "./Curve";

const SPANS = [[5, "5 años"], [20, "20 años"], [0, "Desde 1960"]] as const;
/** Precio mensual del oro, con el que usa el proyecto. */
export default function PriceHistory({ data }: { data: PricesData }) {
  const [span, setSpan] = useState<number>(20), shown = lastYears(data.months, span), every = span === 5 ? 12 : span === 20 ? 48 : 120, year = (text: string) => Number(text.slice(0, 4));
  const marks = shown.flatMap(([m], at) => (m.endsWith("-01") && (year(m) - 1960) % (every / 12) === 0 ? [{ at, text: m.slice(0, 4) }] : []));
  return (
    <>
      <fieldset className="pick"><legend>Período</legend>{SPANS.map(([years, text]) => <label key={years}><input type="radio" name="span" checked={span === years} onChange={() => setSpan(years)} />{text}</label>)}</fieldset>
      <Curve xs={shown.map((_, i) => i)} series={[{ name: "Oro", tone: "main", ys: shown.map(([, p]) => p) }]} lines={[{ y: data.base_usd_oz, text: `El proyecto usa ${num(data.base_usd_oz)}` }]} xTicks={marks} label="Precio mensual del oro" xName="Año" xText={(i) => month(shown[i]?.[0] ?? "")} digits={0} unit=" USD/oz" height={330} hint="Dólares por onza de cada época, sin corregir la inflación." />
    </>
  );
}

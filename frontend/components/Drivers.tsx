"use client";
import type { Driver } from "@/lib/cases";
import { millions, range } from "@/lib/format";
import { useT } from "@/lib/lang";

/** Efecto en el caso base de mover cada palanca un 10 %. */
export default function Drivers({ drivers: found, base }: { drivers: Driver[] | null; base: number }) {
  const t = useT();
  const drivers = found ?? [];
  const low = Math.min(base, ...drivers.map((d) => d.worse)), high = Math.max(base, ...drivers.map((d) => d.better));
  const at = (usd: number) => ((usd - low) / (high - low || 1)) * 100;
  return (
    <figure className="card drivers">
      <figcaption>
        <h2>{t("Qué pesa más")}</h2>
        <p>{drivers[0] ? <>{t.rich("Si cada valor sube o baja una décima parte, lo que más mueve el resultado es {0}. Parte del caso base, que gana {1} millones.", <b>{t(drivers[0].label).toLowerCase()}</b>, millions(base))}</> : found === null ? t("No se pudo calcular. Prueba de nuevo en un momento.") : t("Calculando el efecto de cada palanca…")}</p>
      </figcaption>
      {drivers.length === 0 ? <div className="blank" style={{ height: 250 }} /> : (
        <dl>
          {drivers.map((d) => (
            <div key={d.name}>
              <dt>{t(d.label)}<small>{range(t, d.from, d.to, d.unit)}</small></dt>
              <dd className="end">{millions(d.worse)}</dd>
              <dd className="track">
                <i className="bar loss" style={{ left: `${at(d.worse)}%`, right: `${100 - at(Math.min(base, d.better))}%` }} />
                <i className="bar gain" style={{ left: `${at(Math.max(base, d.worse))}%`, right: `${100 - at(d.better)}%` }} />
                <i className="zero" style={{ left: `${at(base)}%` }} />
              </dd>
              <dd className="end">{millions(d.better)}</dd>
            </div>
          ))}
        </dl>
      )}
      <p className="read">{t("El peor y el mejor resultado de cada una, en millones de dólares.")}</p>
    </figure>
  );
}

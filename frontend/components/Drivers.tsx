import type { Driver } from "@/lib/cases";
import { millions, range } from "@/lib/format";

/** Efecto en el caso base de mover cada palanca un 10 %. */
export default function Drivers({ drivers: found, base }: { drivers: Driver[] | null; base: number }) {
  const drivers = found ?? [];
  const low = Math.min(base, ...drivers.map((d) => d.worse)), high = Math.max(base, ...drivers.map((d) => d.better));
  const at = (usd: number) => ((usd - low) / (high - low || 1)) * 100;
  return (
    <figure className="card drivers">
      <figcaption>
        <h2>Qué pesa más</h2>
        <p>{drivers[0] ? <>Si cada valor sube o baja una décima parte, lo que más mueve el resultado es <b>{drivers[0].label.toLowerCase()}</b>. Parte del caso base, que gana {millions(base)} millones.</> : found === null ? "No se pudo calcular. Prueba de nuevo en un momento." : "Calculando el efecto de cada palanca…"}</p>
      </figcaption>
      {drivers.length === 0 ? <div className="blank" style={{ height: 250 }} /> : (
        <dl>
          {drivers.map((d) => (
            <div key={d.name}>
              <dt>{d.label}<small>{range(d.from, d.to, d.unit)}</small></dt>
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
      <p className="read">El peor y el mejor resultado de cada una, en millones de dólares.</p>
    </figure>
  );
}

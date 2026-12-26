import type { Driver } from "@/lib/cases";
import { millions } from "@/lib/format";

/** Efecto en el caso base de mover cada palanca un 10 %. */
export default function Drivers({ drivers, base }: { drivers: Driver[]; base: number }) {
  const low = Math.min(base, ...drivers.map((d) => d.worse)), high = Math.max(base, ...drivers.map((d) => d.better));
  const at = (usd: number) => ((usd - low) / (high - low || 1)) * 100;
  return (
    <figure className="card drivers">
      <figcaption>
        <h2>Qué pesa más</h2>
        <p>{drivers[0] ? <>Si cada cosa cambia 10 %, lo que más mueve el resultado es <b>{drivers[0].label.toLowerCase()}</b>. Parte del caso base, que gana {millions(base)} millones.</> : "Calculando el efecto de cada palanca…"}</p>
      </figcaption>
      {drivers.length === 0 ? <div className="blank" style={{ height: 250 }} /> : (
        <dl>
          {drivers.map((d) => (
            <div key={d.name}>
              <dt>{d.label}</dt>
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
      <p className="read">Resultado en millones de dólares, 10 % en contra y 10 % a favor.</p>
    </figure>
  );
}

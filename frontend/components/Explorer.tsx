"use client";
import dynamic from "next/dynamic";
import { useState } from "react";
import { num } from "@/lib/format";
import { DOMAINS } from "@/lib/scene";
import { capped, lost, penalty, ranges, reach, type Vario, type VariographyData } from "@/lib/variogram";
import { SceneGuard } from "./SceneGuard";
import { SourceTag } from "./Source";
import VarioMap, { RAMP } from "./VarioMap";
import VarioPlot from "./VarioPlot";

const Ellipsoid = dynamic(() => import("./Ellipsoid"), { ssr: false, loading: () => <div className="scene" /> });
/** A esta distancia (m) se mira si el parecido cayó de golpe, y desde qué fracción se avisa. [SUPUESTO] */
const NEAR = 20, SUDDEN = 0.6;
const name = (v: Vario) => DOMAINS[v.domain]?.name ?? v.domain;

function Turn({ v, azimuth, onTurn }: { v: Vario; azimuth: number; onTurn: (to: number | null) => void }) {
  const all = Object.keys(v.scores).map(Number).sort((a, b) => a - b), scores = all.map((a) => v.scores[a]!), high = Math.max(...scores);
  const step = (all[1] ?? 15) - (all[0] ?? 0), more = Math.round(penalty(v, azimuth) * 100), own = azimuth === v.azimuth_deg, r = ranges(v);
  return (
    <div className="turn">
      <label htmlFor="az">Gira el elipsoide <output htmlFor="az">{azimuth}°</output></label>
      <div className="turn-bars" style={{ gridTemplateColumns: `repeat(${all.length}, 1fr)` }} aria-hidden>
        {all.map((a, i) => <i key={a} className={a === azimuth ? "on" : ""} style={{ height: `${(100 * scores[i]!) / high}%` }} />)}
      </div>
      <input id="az" type="range" min={all[0] ?? 0} max={all[all.length - 1] ?? 165} step={step} value={azimuth} onChange={(e) => onTurn(Number(e.target.value))} aria-valuetext={`${azimuth} grados desde el norte`} />
      <p>{r.major / r.minor < 1.05 ? "Visto desde arriba, el modelo de esta roca es un círculo: girarlo no cambia nada."
        : own ? "Es la dirección elegida: a lo largo de ella las muestras cercanas se diferencian menos (la barra más baja)."
        : more < 3 ? "Casi igual que en la dirección elegida: los datos no distinguen bien entre las dos."
        : `Hacia acá, dos muestras cercanas se diferencian un ${more} % más que en la dirección elegida.`}
        {!own && <button type="button" onClick={() => onTurn(null)}>Volver a {v.azimuth_deg}°</button>}</p>
    </div>
  );
}

export default function Explorer({ data }: { data: VariographyData }) {
  const [domain, setDomain] = useState(data.items[0]!.domain), [turned, setTurned] = useState<number | null>(null);
  const v = data.items.find((i) => i.domain === domain) ?? data.items[0]!, azimuth = turned ?? v.azimuth_deg, r = ranges(v);
  const round = r.major / r.minor < 1.05, rock = name(v).toLowerCase(), codes = Object.keys(DOMAINS), across = (v.azimuth_deg + 90) % 360;
  const limit = [r.major, r.minor, r.vertical].some((x) => capped(x, data));
  const items = [...data.items].sort((a, b) => codes.indexOf(a.domain) - codes.indexOf(b.domain));
  return (
    <>
      <fieldset className="pick"><legend>Tipo de roca</legend>
        {items.map((i) => (
          <label key={i.domain}><input type="radio" name="domain" checked={i.domain === v.domain} onChange={() => { setDomain(i.domain); setTurned(null); }} /><i style={{ background: DOMAINS[i.domain]?.color }} />{name(i)}</label>
        ))}
      </fieldset>
      <section className="reach" aria-live="polite">
        <p>{round ? <>En {rock}, el parecido entre muestras llega a <b>{reach(r.major, data)} m</b> hacia los lados y a <b>{reach(r.vertical, data)} m</b> en vertical.</>
          : <>En {rock}, el parecido entre muestras llega a <b>{reach(r.major, data)} m</b> a lo largo, a <b>{reach(r.minor, data)} m</b> a lo ancho y a <b>{reach(r.vertical, data)} m</b> en vertical.</>}</p>
        <SourceTag kind="calculo" of="Alcances" title="Modelo ajustado a los variogramas">Modelo esférico de dos estructuras, ajustado a {num(v.n)} muestras de 2 metros con sus leyes llevadas a una escala normal y el elipsoide siempre horizontal. El kriging usa estos mismos alcances, con las diferencias llevadas a la ley.{limit && ` El ajuste llegó a su tope de ${data.range_limit_m} metros: los datos, que cubren hasta ${data.covered_m}, no alcanzan a mostrar dónde termina el parecido.`}</SourceTag>
        {limit ? <span className="caution">Los datos no muestran dónde termina</span> : r.major > data.covered_m && <span className="caution">Más allá de {data.covered_m} m es extrapolación</span>}
        {lost(v, NEAR) > SUDDEN && <p className="but">Pero no es parejo: a {NEAR} metros ya se perdió el {num(lost(v, NEAR) * 100)} % del parecido, incluso en la mejor dirección. Estimar esta roca es más incierto.</p>}
      </section>
      <div className="bench">
        <div className="bench-main">
          <div className="bench-3d"><SceneGuard step={v.domain}><Ellipsoid info={data.scene} v={v} azimuth={azimuth} limits={data} /></SceneGuard></div>
          <Turn v={v} azimuth={azimuth} onTurn={setTurned} />
        </div>
        <div className="bench-side">
          <VarioPlot v={v} rows={v.directions[azimuth] ?? []} covered={data.covered_m} azimuth={azimuth} height={236} title={`Hacia los ${azimuth}°`}>Cada punto compara pares de muestras a esa distancia. La línea es el elipsoide apuntado hacia acá{azimuth !== v.azimuth_deg && "; la gris, el modelo elegido visto en esta misma dirección"}. La que siga mejor a los puntos calza mejor.</VarioPlot>
          <VarioPlot v={v} rows={v.vertical} covered={data.covered_m} height={206} title="En vertical">Lo mismo, hacia abajo.</VarioPlot>
        </div>
      </div>
      <section className="maps" aria-labelledby="maps-title">
        <header><div><h2 id="maps-title">El mismo parecido, visto en tres cortes</h2>
          <p>El centro es una muestra y cada celda, otra a esa distancia y en ese sentido. El contorno blanco marca dónde el modelo ya perdió el 80 % del parecido; por eso es más chico que el elipsoide. Con pocos pares las celdas son ruidosas.</p></div>
          <div className="map-key"><span>se parecen</span><i style={{ background: RAMP }} /><span>no se parecen</span></div></header>
        <div className="map-row">
          <VarioMap v={v} plane="horizontal" limits={data} azimuth={azimuth} title="Desde arriba">La línea dorada es la dirección del elipsoide.</VarioMap>
          <VarioMap v={v} plane="mayor" limits={data} azimuth={azimuth} title="De lado, a lo largo">Corte vertical hacia los {v.azimuth_deg}°, el eje mayor del modelo.</VarioMap>
          <VarioMap v={v} plane="menor" limits={data} azimuth={azimuth} title="De lado, a lo ancho">Corte vertical hacia los {across}°, el eje menor del modelo.</VarioMap>
        </div>
        <p className="note"><SourceTag kind="supuesto" of="Direcciones" title="Ejes por confirmar">La base no deja claro cuál columna es el este y cuál el norte. Si estuvieran al revés, las direcciones cambian; las distancias, no.</SourceTag> Direcciones en grados desde el norte. Las celdas con menos de {v.min_pairs} pares quedan en blanco.</p>
      </section>
    </>
  );
}

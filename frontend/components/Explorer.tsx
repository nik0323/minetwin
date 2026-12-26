"use client";
import dynamic from "next/dynamic";
import { useState } from "react";
import { num } from "@/lib/format";
import { DOMAINS } from "@/lib/scene";
import { capped, lost, penalty, ranges, reach, type Vario, type VariographyData } from "@/lib/variogram";
import Method from "./Method";
import { SceneGuard } from "./SceneGuard";
import { SourceTag } from "./Source";
import VarioMap, { RAMP } from "./VarioMap";
import VarioPlot from "./VarioPlot";
import { useT } from "@/lib/lang";

const Ellipsoid = dynamic(() => import("./Ellipsoid"), { ssr: false, loading: () => <div className="scene" /> });
/** A esta distancia (m) se mira si el parecido cayó de golpe, y desde qué fracción se avisa. [SUPUESTO] */
const NEAR = 20, SUDDEN = 0.6;
const name = (v: Vario) => DOMAINS[v.domain]?.name ?? v.domain;

function Turn({ v, azimuth, onTurn }: { v: Vario; azimuth: number; onTurn: (to: number | null) => void }) {
  const t = useT();
  const all = Object.keys(v.scores).map(Number).sort((a, b) => a - b), scores = all.map((a) => v.scores[a]!), high = Math.max(...scores);
  const step = (all[1] ?? 15) - (all[0] ?? 0), more = Math.round(penalty(v, azimuth) * 100), own = azimuth === v.azimuth_deg, r = ranges(v);
  return (
    <div className="turn">
      <label htmlFor="az">{t.rich("Gira el elipsoide {0}", <output htmlFor="az">{azimuth}°</output>)}</label>
      <div className="turn-bars" style={{ gridTemplateColumns: `repeat(${all.length}, 1fr)` }} aria-hidden>
        {all.map((a, i) => <i key={a} className={a === azimuth ? "on" : ""} style={{ height: `${(100 * scores[i]!) / high}%` }} />)}
      </div>
      <input id="az" type="range" min={all[0] ?? 0} max={all[all.length - 1] ?? 165} step={step} value={azimuth} onChange={(e) => onTurn(Number(e.target.value))} aria-valuetext={t("{0} grados desde el norte", azimuth)} />
      <p>{r.major / r.minor < 1.05 ? t("Visto desde arriba, el modelo de esta roca es un círculo: girarlo no cambia nada.")
        : own ? t("Es la dirección elegida: a lo largo de ella las muestras cercanas se diferencian menos (la barra más baja).")
        : more < 3 ? t("Casi igual que en la dirección elegida: los datos no distinguen bien entre las dos.")
        : t("Hacia acá, dos muestras cercanas se diferencian un {0} % más que en la dirección elegida.", more)}
        {!own && <button type="button" onClick={() => onTurn(null)}>{t("Volver a {0}°", v.azimuth_deg)}</button>}</p>
    </div>
  );
}

export default function Explorer({ data }: { data: VariographyData }) {
  const t = useT();
  const [domain, setDomain] = useState(data.items[0]!.domain), [turned, setTurned] = useState<number | null>(null);
  const v = data.items.find((i) => i.domain === domain) ?? data.items[0]!, azimuth = turned ?? v.azimuth_deg, r = ranges(v);
  const round = r.major / r.minor < 1.05, rock = t(name(v)).toLowerCase(), codes = Object.keys(DOMAINS), across = (v.azimuth_deg + 90) % 360;
  const limit = [r.major, r.minor, r.vertical].some((x) => capped(x, data));
  const items = [...data.items].sort((a, b) => codes.indexOf(a.domain) - codes.indexOf(b.domain));
  return (
    <>
      <fieldset className="pick"><legend>{t("Tipo de roca")}</legend>
        {items.map((i) => (
          <label key={i.domain}><input type="radio" name="domain" checked={i.domain === v.domain} onChange={() => { setDomain(i.domain); setTurned(null); }} /><i style={{ background: DOMAINS[i.domain]?.color }} />{t(name(i))}</label>
        ))}
      </fieldset>
      <section className="reach" aria-live="polite">
        <p>{round ? <>{t.rich("En {0}, el parecido entre muestras llega a {1} hacia los lados y a {2} en vertical.", rock, <b>{reach(t, r.major, data)} m</b>, <b>{reach(t, r.vertical, data)} m</b>)}</>
          : <>{t.rich("En {0}, el parecido entre muestras llega a {1} a lo largo, a {2} a lo ancho y a {3} en vertical.", rock, <b>{reach(t, r.major, data)} m</b>, <b>{reach(t, r.minor, data)} m</b>, <b>{reach(t, r.vertical, data)} m</b>)}</>}</p>
        <SourceTag kind="calculo" of={t("Alcances")} title={t("Modelo ajustado a los variogramas")}>{t("Modelo esférico de dos estructuras, ajustado a {0} muestras de 2 metros con sus leyes llevadas a una escala normal y el elipsoide siempre horizontal. El kriging usa estos mismos alcances, con las diferencias llevadas a la ley.{1}", num(v.n), limit && " " + t("El ajuste llegó a su tope de {0} metros: los datos, que cubren hasta {1}, no alcanzan a mostrar dónde termina el parecido.", data.range_limit_m, data.covered_m))}</SourceTag>
        {limit ? <span className="caution">{t("Los datos no muestran dónde termina")}</span> : r.major > data.covered_m && <span className="caution">{t("Más allá de {0} m es extrapolación", data.covered_m)}</span>}
        {lost(v, NEAR) > SUDDEN && <p className="but">{t("Pero no es parejo: a {0} metros ya se perdió el {1} % del parecido, incluso en la mejor dirección. Estimar esta roca es más incierto.", NEAR, num(lost(v, NEAR) * 100))}</p>}
      </section>
      <div className="bench">
        <div className="bench-main">
          <div className="bench-3d"><SceneGuard step={v.domain}><Ellipsoid info={data.scene} v={v} azimuth={azimuth} limits={data} /></SceneGuard></div>
          <Turn v={v} azimuth={azimuth} onTurn={setTurned} />
        </div>
        <div className="bench-side">
          <VarioPlot v={v} rows={v.directions[azimuth] ?? []} covered={data.covered_m} azimuth={azimuth} height={236} title={t("Hacia los {0}°", azimuth)}>{t("Cada punto compara pares de muestras a esa distancia. La línea es el elipsoide apuntado hacia acá{0}. La que siga mejor a los puntos calza mejor.", azimuth !== v.azimuth_deg && t("; la gris, el modelo elegido visto en esta misma dirección"))}</VarioPlot>
          <VarioPlot v={v} rows={v.vertical} covered={data.covered_m} height={206} title={t("En vertical")}>{t("Lo mismo, hacia abajo.")}</VarioPlot>
        </div>
      </div>
      <section className="maps" aria-labelledby="maps-title">
        <header><div><h2 id="maps-title">{t("El mismo parecido, visto en tres cortes")}</h2>
          <p>{t("El centro es una muestra y cada celda, otra a esa distancia y en ese sentido. El contorno blanco marca dónde el modelo ya perdió el 80 % del parecido; por eso es más chico que el elipsoide. Con pocos pares las celdas son ruidosas.")}</p></div>
          <div className="map-key"><span>{t("se parecen")}</span><i style={{ background: RAMP }} /><span>{t("no se parecen")}</span></div></header>
        <div className="map-row">
          <VarioMap v={v} plane="horizontal" limits={data} azimuth={azimuth} title={t("Desde arriba")}>{t("La línea rosada es la dirección del elipsoide.")}</VarioMap>
          <VarioMap v={v} plane="mayor" limits={data} azimuth={azimuth} title={t("De lado, a lo largo")}>{t("Corte vertical hacia los {0}°, el eje mayor del modelo.", v.azimuth_deg)}</VarioMap>
          <VarioMap v={v} plane="menor" limits={data} azimuth={azimuth} title={t("De lado, a lo ancho")}>{t("Corte vertical hacia los {0}°, el eje menor del modelo.", across)}</VarioMap>
        </div>
        <p className="note">{t("Direcciones en grados desde el norte. Las celdas con menos de {0} pares quedan en blanco.", v.min_pairs)}</p>
        <Method of="variograma" />
      </section>
    </>
  );
}

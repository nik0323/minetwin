"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { num, signed } from "@/lib/format";
import { msg, type Msg } from "@/lib/i18n";
import { useT } from "@/lib/lang";
import { moment } from "@/lib/mine";
import type { MineData } from "@/lib/pages";
import type { SceneInfo } from "@/lib/scene";
import Curve from "./Curve";
import { PitYears, reduced, Scene, SurfaceSwitch, usePitBox, type Point } from "./Scene";
import { SceneGuard } from "./SceneGuard";

/** Años de la mina por segundo de animación. */
const PACE = 0.8;
// Desde el sur, para que el lado largo del yacimiento ocupe el ancho; la luz del fondo deja en sombra la pared que se ve.
const FROM: Point = [-11, -27, 20], LIGHT: Point = [22, 16, 15];
const DOING: Record<string, Msg> = {
  preproduccion: msg("Se construye la planta y se saca la roca de encima. Todavía no hay oro."),
  operacion: msg("La mina está en operación: entra mineral a la planta y sale oro."),
  cierre: msg("Terminó el plan y queda pagar el cierre. El oro que se ve abajo no paga lo que cuesta sacarlo."),
};

/** La escena espera a saber dónde está el rajo para encuadrarlo. */
function Close({ label, ...pit }: { label: string } & Omit<React.ComponentProps<typeof PitYears>, "box">) {
  const box = usePitBox(pit.info, 90);
  return box && <Scene info={pit.info} from={FROM} light={LIGHT} bounds={box} label={label}><PitYears {...pit} box={box} /></Scene>;
}

/** La vida de la mina en 3D: el rajo de cada año, el oro que sale y el dinero que va quedando. */
export default function MineYears({ info, years }: { info: SceneInfo; years: MineData["years"] }) {
  const t = useT(), end = years.length;
  const clock = useRef(0), box = useRef<HTMLDivElement>(null), started = useRef(false);
  const [at, setAt] = useState(0), [playing, play] = useState(false), [stamp, mark] = useState(0), [ground, setGround] = useState(true);
  const tick = useCallback((now: number) => { setAt(now); if (now >= end) play(false); }, [end]);
  const go = (to: number) => { clock.current = to; setAt(to); mark((n) => n + 1); };
  useEffect(() => {
    // Parte sola la primera vez que se ve, salvo que la persona pida menos movimiento.
    const watch = new IntersectionObserver(([entry]) => {
      if (!entry?.isIntersecting) play(false);
      else if (!started.current && !reduced()) { started.current = true; play(true); }
    }, { threshold: 0.35 });
    if (box.current) watch.observe(box.current);
    return () => watch.disconnect();
  }, []);
  const toggle = () => { started.current = true; if (!playing && clock.current >= end) go(0); play((p) => !p); };
  const now = moment(years, at), money = now.money_usd / 1e6;
  // La escena no se vuelve a armar en cada cuadro: solo cambia lo que dibuja.
  const scene = useMemo(() => (
    <SceneGuard step="mina"><Close label={t("El rajo de la mina en 3D, año a año")} info={info} clock={clock} playing={playing} pace={PACE} end={end} stamp={stamp} ground={ground} onTick={tick} /></SceneGuard>
  ), [info, playing, stamp, ground, end, tick, t]);
  return (
    <div className="mine" ref={box}>
      <div className="mine-3d">{scene}<SurfaceSwitch on={ground} onChange={setGround} />
        <p className="mine-year" aria-hidden><span>{now.year === 0 ? t("Hoy") : t("Año")}</span>{now.year > 0 && <b>{now.year}</b>}</p></div>
      <div className="mine-bar">
        <button type="button" className="go" onClick={toggle}>{playing ? t("Pausar") : at >= end ? t("Ver de nuevo") : t("Reproducir")}</button>
        <input type="range" min={0} max={end} step={0.05} value={at} aria-label={t("Año de la mina")} aria-valuetext={now.year === 0 ? t("Hoy") : t("Año {0}", now.year)} onChange={(e) => { started.current = true; play(false); go(Number(e.target.value)); }} />
      </div>
      <p className="mine-doing">{now.stage ? t(DOING[now.stage] ?? now.stage) : t("Así está el cerro hoy. Los cubos dorados que irán apareciendo son bloques con oro.")}</p>
      <dl className="facts mine-facts">
        <div><dt>{t("Roca movida")}</dt><dd>{num(now.rock_t / 1e6)} <small>{t("millones de t")}</small></dd></div>
        <div><dt>{t("Oro vendido")}</dt><dd>{num(now.ounces / 1000)} <small>{t("miles de oz")}</small></dd></div>
        <div className={money < 0 ? "minus" : "plus"}><dt>{t("Dinero acumulado")}</dt><dd>{signed(money)} <small>{t("millones USD")}</small></dd></div>
      </dl>
      <Curve xs={[0, ...years.map((y) => y.year)]} marker={at} height={210} digits={0} unit={" " + t("millones USD")} label={t("Dinero acumulado año a año")} xName={t("Año")} xText={(x) => (x === 0 ? t("Hoy") : t("Año {0}", x))}
        series={[{ name: t("Dinero acumulado"), tone: "main", ys: [0, ...years.map((y) => y.cumulative_npv_usd / 1e6)] }]}
        hint={t("Descontados los impuestos y lo que cuesta esperar. Cada banco a medio sacar se dibuja bajando parejo.")} />
    </div>
  );
}

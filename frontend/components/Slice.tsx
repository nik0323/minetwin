"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { num } from "@/lib/format";
import { useWidth } from "@/lib/hooks";
import { short } from "@/lib/lab";
import { useFloats } from "@/lib/layers";
import { COL, MODEL_WIDTH, onPlane, planes, type Axis } from "@/lib/pages";
import { DOMAINS, GRADE_CSS, gradeColor, type SceneInfo } from "@/lib/scene";
import { SceneGuard } from "./SceneGuard";
import { ticks } from "./scale";
import { useT } from "@/lib/lang";
import { msg, type Msg } from "@/lib/i18n";

type Field = "ok" | "p50" | "prob" | "domain";
/** `LEAST`: escala mínima (px por metro). */
const CELL = 20, NEAR = 10, SEGMENT = 7, LEAST = 0.22;
const VIEWS: Record<Axis, { name: Msg; across: Msg; up: Msg; where: Msg }> = {
  z: { name: msg("Desde arriba"), across: msg("Este (m)"), up: msg("Norte (m)"), where: msg("Cota") },
  y: { name: msg("Corte oeste a este"), across: msg("Este (m)"), up: msg("Cota (msnm)"), where: msg("Norte") },
  x: { name: msg("Corte sur a norte"), across: msg("Norte (m)"), up: msg("Cota (msnm)"), where: msg("Este") },
};
const FIELDS: Record<Field, Msg> = { ok: msg("Kriging"), p50: msg("Simulación"), prob: msg("Probabilidad de superar el corte"), domain: msg("Tipo de roca") };
const css = (rgb: readonly number[]) => `rgb(${rgb.map((c) => Math.round(c * 255)).join(" ")})`;
/** La probabilidad usa la misma rampa que la ley, estirada de 0 a 1. */
const probColor = (p: number) => css(gradeColor(0.1 * 100 ** Math.min(1, Math.max(0, p))));

type Floats = Float32Array<ArrayBuffer>;
/** Espera los datos: el dibujo mide su ancho al montarse, y para eso ya tiene que estar en la página. */
function Loader({ info, cutoff }: { info: SceneInfo; cutoff: number }) {
  const t = useT();
  const model = useFloats(info, "model"), surface = useFloats(info, "surface"), segments = useFloats(info, "segments");
  return model && surface && segments ? <Plane info={info} cutoff={cutoff} model={model} surface={surface} segments={segments} /> : <p className="read">{t("Bajando el modelo…")}</p>;
}

function Plane({ info, cutoff, model, surface, segments }: { info: SceneInfo; cutoff: number; model: Floats; surface: Floats; segments: Floats }) {
  const t = useT();
  const [axis, setAxis] = useState<Axis>("y"), [field, setField] = useState<Field>("ok"), [step, setStep] = useState<Partial<Record<Axis, number>>>({}), [holes, showHoles] = useState(true), [playing, play] = useState(false);
  const [ref, width] = useWidth<HTMLDivElement>(), canvas = useRef<HTMLCanvasElement>(null), [hover, setHover] = useState<number | null>(null);
  const stops = useMemo(() => ({ x: planes(model, "x"), y: planes(model, "y"), z: planes(model, "z") }), [model]);
  // Parte en el corte con más material rico.
  const best = useMemo(() => {
    const pick = (a: Axis) => { const total = new Map<number, number>(); for (let i = 0; i < model.length; i += MODEL_WIDTH) { const k = Math.round(model[i + COL[a]]! * 10) / 10, g = model[i + COL.ok]!; if (g >= cutoff) total.set(k, (total.get(k) ?? 0) + g); } let top = 0; stops[a].forEach((k, i) => { if ((total.get(k) ?? 0) > (total.get(stops[a][top]!) ?? 0)) top = i; }); return top; };
    return { x: pick("x"), y: pick("y"), z: pick("z") };
  }, [model, stops, cutoff]);
  const list = stops[axis], at = Math.min(step[axis] ?? best[axis], Math.max(0, list.length - 1)), plane = list[at] ?? 0;
  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => setStep((old) => ({ ...old, [axis]: ((old[axis] ?? best[axis]) + 1) % Math.max(1, list.length) })), 180);
    return () => clearInterval(timer);
  }, [playing, axis, best, list.length]);
  const rows = useMemo(() => onPlane(model, axis, plane), [model, axis, plane]);
  const across = axis === "x" ? 1 : 0, up = axis === "z" ? 1 : 2;
  const [u0, u1] = info.bounds[across]!, [v0, v1] = info.bounds[up]!, L = 56, B = 40, T = 10;
  // En una pantalla angosta el corte no se achica más allá de lo legible: se desliza hacia los lados.
  const scale = Math.max(LEAST, Math.min((width - L - 10) / (u1 - u0), 620 / (v1 - v0))), W = Math.round((u1 - u0) * scale) + L + 10, H = Math.round((v1 - v0) * scale) + T + B, X = (u: number) => L + (u - u0) * scale, Y = (v: number) => H - B - (v - v0) * scale;
  useEffect(() => {
    const el = canvas.current, g = el?.getContext("2d");
    if (!el || !g || width === 0) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    el.width = W * dpr; el.height = H * dpr; g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.fillStyle = "#22223B"; g.fillRect(0, 0, W, H);
    g.save(); g.beginPath(); g.rect(L, T, W - L - 10, H - T - B); g.clip();
    const size = CELL * scale + 0.35;
    for (const i of rows) {
      const code = info.domains[model[i + COL.domain]!]!;
      g.globalAlpha = model[i + COL.classified] ? 1 : 0.38;
      g.fillStyle = field === "domain" ? DOMAINS[code]?.color ?? "#ADA1B5" : field === "prob" ? probColor(model[i + COL.prob]!) : css(gradeColor(model[i + (field === "ok" ? COL.ok : COL.p50)]!));
      g.fillRect(X(model[i + across]!) - size / 2, Y(model[i + up]!) - size / 2, size, size);
    }
    g.globalAlpha = 1;
    const [nx, ny] = info.grid, node = (ix: number, iy: number) => (ix * ny + iy) * 4;
    if (axis === "z") {
      // Contorno de lo que el plan excava a esta cota.
      const dug = (ix: number, iy: number) => ix >= 0 && iy >= 0 && ix < nx && iy < ny && surface[node(ix, iy) + 3]! < plane && surface[node(ix, iy) + 2]! >= plane;
      const half = Math.abs(surface[node(1, 0)]! - surface[node(0, 0)]!) / 2;
      g.beginPath();
      for (let ix = 0; ix < nx; ix++) for (let iy = 0; iy < ny; iy++) if (dug(ix, iy)) {
        const u = surface[node(ix, iy)]!, v = surface[node(ix, iy) + 1]!;
        for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]] as const) if (!dug(ix + dx, iy + dy)) { g.moveTo(X(u + (dx || -1) * half), Y(v + (dy || -1) * half)); g.lineTo(X(u + (dx || 1) * half), Y(v + (dy || 1) * half)); }
      }
      g.strokeStyle = "#F2E9E4"; g.lineWidth = 1.8; g.stroke();
    } else {
      const n = axis === "y" ? nx : ny, across0 = axis === "y" ? 1 : 0, other = axis === "y" ? ny : nx;
      let near = 0; for (let k = 0; k < other; k++) { const c = (j: number) => Math.abs(surface[(axis === "y" ? node(0, j) : node(j, 0)) + across0]! - plane); if (c(k) < c(near)) near = k; }
      for (const [col, color, w] of [[2, "#C9ADA7", 1.6], [3, "#F2E9E4", 2.2]] as const) {
        g.beginPath();
        for (let k = 0; k < n; k++) { const p = axis === "y" ? node(k, near) : node(near, k); g[k ? "lineTo" : "moveTo"](X(surface[p + across]!), Y(surface[p + col]!)); }
        g.strokeStyle = color; g.lineWidth = w; g.setLineDash(col === 2 ? [5, 4] : []); g.stroke();
      }
      g.setLineDash([]);
    }
    // Primero todos los bordes y después los colores: si no, cada tramo taparía al anterior.
    if (holes) for (const edge of [true, false]) for (let i = 0; i < segments.length; i += SEGMENT) {
      const k = COL[axis], mid = (segments[i + k]! + segments[i + 3 + k]!) / 2;
      if (Math.abs(mid - plane) > NEAR) continue;
      const a = [X(segments[i + across]!), Y(segments[i + up]!)] as const, b = [X(segments[i + 3 + across]!), Y(segments[i + 3 + up]!)] as const, au = segments[i + 6]!;
      g.lineCap = "round"; g.beginPath(); g.moveTo(...a); g.lineTo(...b);
      g.strokeStyle = edge ? "#22223B" : au < 0 ? "#3E8688" : css(gradeColor(au)); g.lineWidth = edge ? 7 : 4; g.stroke();
    }
    if (hover !== null && rows.includes(hover)) { g.strokeStyle = "#FFFFFF"; g.lineWidth = 2; g.strokeRect(X(model[hover + across]!) - size / 2, Y(model[hover + up]!) - size / 2, size, size); }
    g.restore();
    g.fillStyle = "#C3B7C4"; g.font = "13px system-ui, sans-serif"; g.strokeStyle = "#4A4E69"; g.lineWidth = 1;
    g.textAlign = "center"; for (const t of ticks(u0 + info.origin[across]!, u1 + info.origin[across]!, W > 700 ? 7 : 4)) g.fillText(num(t), X(t - info.origin[across]!), H - B + 18);
    g.fillText(t(VIEWS[axis].across), (L + W) / 2, H - 5);
    g.textAlign = "right"; for (const t of ticks(v0 + info.origin[up]!, v1 + info.origin[up]!, 5)) g.fillText(num(t), L - 7, Y(t - info.origin[up]!) + 4);
    g.strokeRect(L, T, W - L - 10, H - T - B);
  });
  useEffect(() => {
    // Al abrir o cambiar de vista, lo más rico del corte queda a la vista.
    const box = ref.current;
    if (!box || width === 0 || box.scrollWidth <= box.clientWidth) return;
    let sum = 0, at = 0;
    for (const i of rows) { const g = model[i + COL.ok]!; sum += g; at += g * X(model[i + across]!); }
    box.scrollLeft = (sum ? at / sum : W / 2) - box.clientWidth / 2;
  }, [axis, width]);
  const find = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const box = e.currentTarget.getBoundingClientRect(), u = u0 + (((e.clientX - box.left) / box.width) * W - L) / scale, v = v0 + (H - B - ((e.clientY - box.top) / box.height) * H) / scale;
    setHover(rows.find((i) => Math.abs(model[i + across]! - u) <= CELL / 2 && Math.abs(model[i + up]! - v) <= CELL / 2) ?? null);
  };
  const keys = (e: React.KeyboardEvent) => {
    // Las flechas pasan a la celda más próxima en esa dirección; sin ninguna elegida, parten en la más rica.
    const move = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (!move || rows.length === 0) return;
    e.preventDefault();
    if (hover === null || !rows.includes(hover)) { setHover(rows.reduce((a, b) => (model[b + COL.ok]! > model[a + COL.ok]! ? b : a))); return; }
    let found = hover, least = Infinity;
    for (const i of rows) {
      const du = model[i + across]! - model[hover + across]!, dv = model[i + up]! - model[hover + up]!, ahead = du * move[0]! + dv * move[1]!, aside = Math.abs(du * move[1]!) + Math.abs(dv * move[0]!);
      if (ahead > 1 && aside <= ahead && ahead + 3 * aside < least) { least = ahead + 3 * aside; found = i; }
    }
    setHover(found);
  };
  const cell = hover !== null && rows.includes(hover) ? hover : null, where = `${VIEWS[axis].where} ${num(plane + info.origin[COL[axis]]!)}`;
  const c = (k: keyof typeof COL) => model[cell! + COL[k]]!;
  return (
    <div className="slice">
      <div className="slice-bar">
        <fieldset className="pick"><legend>{t("Vista")}</legend>{(Object.keys(VIEWS) as Axis[]).reverse().map((a) => <label key={a}><input type="radio" name="axis" checked={a === axis} onChange={() => { setAxis(a); setHover(null); }} />{t(VIEWS[a].name)}</label>)}</fieldset>
        <fieldset className="pick"><legend>{t("Color")}</legend>{(Object.keys(FIELDS) as Field[]).map((f) => <label key={f}><input type="radio" name="field" checked={f === field} onChange={() => setField(f)} />{t(FIELDS[f])}</label>)}</fieldset>
      </div>
      <div ref={ref} className="slice-view"><canvas ref={canvas} style={{ width: width ? W : undefined, height: width ? H : undefined }} role="img" aria-label={t("{0}, {1} metros, según {2}. Usa las flechas para leer cada celda.", t(VIEWS[axis].name), where, t(FIELDS[field]).toLowerCase())} tabIndex={0} onKeyDown={keys} onPointerMove={find} onPointerDown={find} onPointerLeave={(e) => { if (e.pointerType !== "touch") setHover(null); }} /></div>
      <div className="replay-bar"><button type="button" className="go go-dark" onClick={() => play((p) => !p)}>{playing ? t("Pausar") : t("Recorrer")}</button>
        <label className="slice-at"><span>{where} m</span><input type="range" min={0} max={list.length - 1} value={at} onChange={(e) => { play(false); setStep((old) => ({ ...old, [axis]: Number(e.target.value) })); }} /></label>
        <label className="check"><input type="checkbox" checked={holes} onChange={(e) => showHoles(e.target.checked)} />{t("Sondajes")}</label></div>
      <p className="read" aria-live="polite">{cell === null ? t("Pasa o toca una celda para leerla. Las apagadas están lejos de los sondajes y no cuentan como recurso.")
        : <>{t.rich("{0} Kriging {1} g/t. Simulación {2}; en 8 de cada 10 queda entre {3} y {4}. Supera {5} g/t en {6} de cada 100 simulaciones.", <b>{t(DOMAINS[info.domains[c("domain")]!]?.name ?? info.domains[c("domain")]!)}.</b>, short(c("ok")), short(c("p50")), short(c("p10")), short(c("p90")), num(cutoff, 1), num(c("prob") * 100))}</>}</p>
      <div className="slice-key">
        {field === "domain" ? <ul>{info.domains.map((d) => <li key={d}><i style={{ background: DOMAINS[d]?.color ?? "#ADA1B5" }} />{t(DOMAINS[d]?.name ?? d)}</li>)}</ul>
          : <div className="ramp"><span>{field === "prob" ? t("Probabilidad") : t("Oro (gramos por tonelada)")}</span><div style={{ background: GRADE_CSS }} /><ol>{(field === "prob" ? ["0", "50 %", "100 %"] : ["0.1", "1", "10"]).map((t) => <li key={t}>{t}</li>)}</ol></div>}
        <p>{axis === "z" ? t("Línea clara: lo que el plan excava a esa cota.") : t("Línea clara: rajo del plan. Punteada: terreno.")}{holes && " " + t("Los sondajes a {0} metros o menos del corte van con su propio color.", NEAR)}</p>
      </div>
    </div>
  );
}
/** Corte del modelo de bloques que se mueve por el yacimiento. */
export default function Slice({ info }: { info: SceneInfo }) { return <SceneGuard step="corte"><Loader info={info} cutoff={info.facts.cutoff_gpt} /></SceneGuard>; }

"use client";
import { useEffect, useRef, useState } from "react";
import { baseParams, changes, crossing, value, type Driver } from "./cases.ts";
import { solve } from "./solve.ts";
import type { CaseResult, Lever, Params } from "./types.ts";

const failure = (error: unknown): string => (error instanceof Error ? error.message : "respuesta inesperada");

/** Lectura con teclado de un gráfico de `n` valores: flechas, inicio y fin; Escape la cierra. */
export const stepKeys = (n: number, now: number | null, set: (at: number | null) => void) => (e: React.KeyboardEvent) => {
  const last = n - 1, to: Record<string, number | null> = { ArrowRight: now === null ? 0 : Math.min(last, now + 1), ArrowLeft: now === null ? last : Math.max(0, now - 1), Home: 0, End: last, Escape: null };
  if (n === 0 || !(e.key in to)) return;
  e.preventDefault(); set(to[e.key]!);
};

/** Ancho disponible de un elemento (px), para dibujar los gráficos sin achicar sus letras. */
export function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null), [width, setWidth] = useState(0);
  useEffect(() => {
    if (!ref.current) return;
    const watch = new ResizeObserver(([entry]) => entry && setWidth(Math.round(entry.contentRect.width)));
    watch.observe(ref.current);
    return () => watch.disconnect();
  }, []);
  return [ref, width];
}

/**
 * Resultado del caso, con los supuestos que lo produjeron. Mientras se mueve un control se resuelve de a un
 * caso, siempre el último pedido, y el anterior queda a la vista. `stale`: no es de los supuestos actuales.
 */
export function useCase(params: Params, levers: Lever[], attempt: number) {
  const [shown, setShown] = useState<{ key: string; params: Params; result: CaseResult } | null>(null);
  const [failed, setFailed] = useState<{ key: string; attempt: number; message: string } | null>(null);
  const key = JSON.stringify(changes(params, levers));
  const last = useRef({ key, attempt, params }), busy = useRef(false), stop = useRef<AbortController | null>(null);
  useEffect(() => {
    const control = new AbortController();
    stop.current = control;
    return () => { control.abort(); busy.current = false; };
  }, []);
  useEffect(() => {
    last.current = { key, attempt, params };
    if (busy.current || !stop.current) return;
    busy.current = true;
    const { signal } = stop.current;
    (async () => {
      for (;;) {
        const now = last.current;
        try {
          const result = await solve(JSON.parse(now.key), signal);
          if (signal.aborted) return;
          setShown({ key: now.key, params: now.params, result });
          setFailed(null);
        } catch (error) {
          if (signal.aborted) return;
          setFailed({ key: now.key, attempt: now.attempt, message: failure(error) });
        }
        if (last.current.key === now.key && last.current.attempt === now.attempt) break;
      }
      busy.current = false;
    })();
    // `params` cambia de identidad en cada movimiento; lo que importa es `key`.
  }, [key, attempt]);
  const stale = shown?.key !== key;
  return { shown, stale, error: stale && failed?.key === key && failed.attempt === attempt ? failed.message : null };
}

export interface PricePoint { price: number; npv: number }
export interface Curve { points: PricePoint[]; breakeven: number | null; state: "calculando" | "lista" | "fallida" }
const CURVE = [1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000];

/** Resultado del caso con otros precios del oro, y el precio en que deja de perder (USD/oz). */
export function usePriceCurve(params: Params | null, levers: Lever[], attempt: number): Curve {
  const { price_usd_oz: _, ...others } = params ? changes(params, levers) : {};
  const key = params ? JSON.stringify(others) : null, id = `${attempt}${key}`;
  const [found, set] = useState<Curve & { id: string }>({ id: "", points: [], breakeven: null, state: "calculando" });
  useEffect(() => {
    if (key === null) return;
    const stop = new AbortController();
    const at = async (price: number): Promise<PricePoint> => {
      const result = await solve({ ...JSON.parse(key), price_usd_oz: price }, stop.signal);
      return { price, npv: value(result) ?? NaN };
    };
    const timer = setTimeout(async () => {
      try {
        const points: PricePoint[] = [];
        for (const price of CURVE) points.push(await at(price));
        // Dos pasos más, ya cerca del cruce: entre 500 USD la curva no es recta.
        for (let i = 0; i < 2; i++) {
          const guess = crossing(points);
          if (guess === null) break;
          const price = Math.round(guess);
          if (points.some((p) => p.price === price)) break;
          points.push(await at(price));
          points.sort((a, b) => a.price - b.price);
        }
        // Sin mineral que pague la planta no hay resultado que dibujar.
        const valid = points.filter((p) => Number.isFinite(p.npv));
        set({ id, points: valid, breakeven: crossing(valid), state: "lista" });
      } catch {
        if (!stop.signal.aborted) set({ id, points: [], breakeven: null, state: "fallida" });
      }
    }, 350);
    return () => { clearTimeout(timer); stop.abort(); };
  }, [key, id]);
  return found.id === id ? found : { ...found, state: "calculando" };
}

/** Cuánto mueve el resultado base cada palanca, un 10 % arriba y abajo. `null` si no se pudo calcular. */
export function useDrivers(levers: Lever[], ready: boolean, attempt: number): Driver[] | null {
  const [drivers, set] = useState<Driver[] | null>([]);
  const missing = drivers === null || drivers.length === 0;
  useEffect(() => {
    if (!ready || !missing) return;
    const stop = new AbortController(), base = baseParams(levers);
    (async () => {
      const found: Driver[] = [];
      for (const lever of levers) {
        const ends: number[] = [], tried = [0.9, 1.1].map((f) => Number((base[lever.name] * f).toPrecision(6)));
        for (const moved of tried) ends.push(value(await solve({ [lever.name]: moved }, stop.signal)) ?? NaN);
        if (ends.every(Number.isFinite)) found.push({ name: lever.name, label: lever.label, unit: lever.unit, from: tried[0]!, to: tried[1]!, worse: Math.min(...ends), better: Math.max(...ends) });
      }
      set(found.sort((a, b) => b.better - b.worse - (a.better - a.worse)));
    })().catch(() => { if (!stop.signal.aborted) set(null); });
    return () => stop.abort();
    // `missing` no va: al fallar se reintenta solo cuando la persona lo pide.
  }, [levers, ready, attempt]);
  return drivers;
}

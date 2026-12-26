"use client";
import { useEffect, useRef, useState } from "react";
import { baseParams, changes, crossing, value, type Driver } from "./cases.ts";
import { solve } from "./solve.ts";
import type { CaseResult, Lever, Params } from "./types.ts";

const failure = (error: unknown): string => (error instanceof Error ? error.message : "No se pudo calcular.");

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
 * Resultado del caso. Mientras se mueve un control se resuelve de a un caso, siempre el último pedido, y el
 * resultado anterior queda a la vista. `stale`: el resultado no es de los supuestos actuales.
 */
export function useCase(params: Params, levers: Lever[], attempt: number) {
  const [shown, setShown] = useState<{ key: string; result: CaseResult | null }>({ key: "", result: null });
  const [failed, setFailed] = useState<{ key: string; message: string } | null>(null);
  const wanted = JSON.stringify(changes(params, levers)), key = `${attempt}${wanted}`;
  const last = useRef({ key, wanted }), busy = useRef(false), stop = useRef<AbortController | null>(null);
  useEffect(() => {
    const control = new AbortController();
    stop.current = control;
    return () => { control.abort(); busy.current = false; };
  }, []);
  useEffect(() => {
    last.current = { key, wanted };
    if (busy.current || !stop.current) return;
    busy.current = true;
    const { signal } = stop.current;
    (async () => {
      let now = last.current;
      for (;;) {
        try {
          const result = await solve(JSON.parse(now.wanted), signal);
          if (signal.aborted) return;
          setShown({ key: now.key, result });
        } catch (error) {
          if (signal.aborted) return;
          setFailed({ key: now.key, message: failure(error) });
        }
        if (last.current.key === now.key) break;
        now = last.current;
      }
      busy.current = false;
    })();
  }, [key, wanted]);
  return { result: shown.result, error: failed?.key === key ? failed.message : null, stale: shown.key !== key };
}

export interface PricePoint { price: number; npv: number }
const CURVE = [1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000];

/** Resultado del caso con otros precios del oro, y el precio en que deja de perder (USD/oz). */
export function usePriceCurve(params: Params, levers: Lever[], ready: boolean) {
  const { price_usd_oz: _, ...others } = changes(params, levers);
  const key = JSON.stringify(others);
  const [state, set] = useState<{ key: string; points: PricePoint[]; breakeven: number | null }>({ key: "", points: [], breakeven: null });
  useEffect(() => {
    if (!ready) return;
    const stop = new AbortController();
    const at = async (price: number): Promise<PricePoint> => {
      const found = await solve({ ...JSON.parse(key), price_usd_oz: price }, stop.signal);
      return { price, npv: value(found) ?? NaN };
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
        const valid = points.filter((p) => Number.isFinite(p.npv));
        set({ key, points: valid, breakeven: crossing(valid) });
      } catch { /* el gráfico conserva lo anterior; el error del caso ya se muestra arriba */ }
    }, 350);
    return () => { clearTimeout(timer); stop.abort(); };
  }, [key, ready]);
  return { ...state, stale: state.key !== key };
}

/** Cuánto mueve el resultado base cada palanca, un 10 % a favor y en contra. Se calcula una vez. */
export function useDrivers(levers: Lever[], ready: boolean): Driver[] {
  const [drivers, set] = useState<Driver[]>([]);
  useEffect(() => {
    if (!ready) return;
    const stop = new AbortController(), base = baseParams(levers);
    (async () => {
      const found: Driver[] = [];
      for (const lever of levers) {
        const ends: number[] = [];
        for (const factor of [0.9, 1.1]) {
          const moved = Number((base[lever.name] * factor).toPrecision(6));
          ends.push(value(await solve({ [lever.name]: moved }, stop.signal)) ?? NaN);
        }
        if (ends.every(Number.isFinite)) found.push({ name: lever.name, label: lever.label, worse: Math.min(...ends), better: Math.max(...ends) });
      }
      set(found.sort((a, b) => b.better - b.worse - (a.better - a.worse)));
    })().catch(() => { /* sin este gráfico la página sigue sirviendo */ });
    return () => stop.abort();
  }, [levers, ready]);
  return drivers;
}

"use client";
import { useEffect, useState } from "react";
import type { SceneInfo } from "./scene.ts";

const cache = new Map<string, Promise<ArrayBuffer>>();

/** Baja una capa; la versión va en la dirección para que el navegador la guarde sin volver a preguntar. */
function layer(info: SceneInfo, name: string): Promise<ArrayBuffer> {
  const path = `/api/scene/${name}?v=${info.layers[name]?.version}`;
  let found = cache.get(path);
  if (!found) {
    found = fetch(path).then((answer) => {
      if (answer.status === 409) throw new Error("Los datos cambiaron: vuelve a cargar la página.");
      if (!answer.ok || !answer.body) throw new Error(`No se pudo bajar ${name}`);
      return new Response(answer.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
    });
    // Una falla no se guarda: el próximo intento la vuelve a pedir.
    found.catch(() => cache.delete(path));
    cache.set(path, found);
  }
  return found;
}

export const preload = (info: SceneInfo, names: string[]): void => {
  for (const name of names) if (info.layers[name]) layer(info, name).catch(() => undefined);
};

function useLayer(info: SceneInfo, name: string): ArrayBuffer | null {
  const [found, set] = useState<{ name: string; data: ArrayBuffer } | null>(null);
  const [failure, fail] = useState<Error | null>(null);
  useEffect(() => {
    let live = true;
    layer(info, name).then((data) => live && set({ name, data }), (error) => live && fail(error));
    return () => { live = false; };
  }, [info, name]);
  // La recoge el límite de errores de la escena, que ofrece reintentar.
  if (failure) throw failure;
  return found?.name === name ? found.data : null;
}

export function useFloats(info: SceneInfo, name: string): Float32Array<ArrayBuffer> | null {
  const data = useLayer(info, name);
  const [view, set] = useState<Float32Array<ArrayBuffer> | null>(null);
  useEffect(() => set(data && new Float32Array(data)), [data]);
  return view;
}
export function useInts(info: SceneInfo, name: string): Uint32Array<ArrayBuffer> | null {
  const data = useLayer(info, name);
  const [view, set] = useState<Uint32Array<ArrayBuffer> | null>(null);
  useEffect(() => set(data && new Uint32Array(data)), [data]);
  return view;
}

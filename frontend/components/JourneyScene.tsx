"use client";
import { useEffect, useState } from "react";
import { preload } from "@/lib/layers";
import { DOMAINS, type SceneInfo } from "@/lib/scene";
import { Cells, Holes, Pit, Scene, SolidMesh, Surface, SurfaceSwitch, type Point } from "./Scene";
import { SceneGuard } from "./SceneGuard";
import { useT } from "@/lib/lang";
import { msg, type Msg } from "@/lib/i18n";

/** Dirección desde la que se mira en cada etapa (este, norte, alto). El lado largo va hacia el fondo. */
// Con la luz desde el fondo, la pared que se ve queda en sombra: sin eso, un hoyo se lee como un cerro.
const BEHIND: Point = [22, 16, 15];
const VIEWS: { from: Point; light?: Point; label: Msg }[] = [
  { from: [-27, -21, 15], label: msg("Sondajes en 3D, coloreados según su oro") },
  { from: [-27, -21, 15], label: msg("Volúmenes de cada tipo de roca en 3D") },
  { from: [-27, -21, 15], label: msg("Celdas del yacimiento con oro sobre la ley de corte") },
  { from: [-20, -19, 27], light: BEHIND, label: msg("Terreno con la excavación del rajo") },
  { from: [-12, -30, 21], light: BEHIND, label: msg("Terreno con la excavación del rajo, visto desde otro lado") },
];

function Layers({ step, info, ground }: { step: number; info: SceneInfo; ground: boolean }) {
  if (step === 0) return <Holes info={info} />;
  if (step === 1) return (
    <>
      <Holes info={info} faded radius={2.5} />
      {Object.entries(DOMAINS).filter(([code]) => info.solids.includes(code)).map(([code, d]) => (
        // El mármol envuelve a los demás: se ve a través de él.
        <SolidMesh key={code} info={info} code={code} color={d.color} opacity={code === "MB" ? 0.22 : 0.9} />
      ))}
    </>
  );
  // Sin el terreno, el rajo deja ver los cubos con oro que hay adentro y los que quedan afuera.
  return step === 2 ? <Cells info={info} /> : <><Pit info={info} ground={ground} />{!ground && <Cells info={info} />}</>;
}

export default function JourneyScene({ step, info }: { step: number; info: SceneInfo }) {
  const t = useT();
  useEffect(() => {
    // Mientras se lee la primera etapa se baja el resto.
    const solids = Object.keys(DOMAINS).flatMap((code) => [`solid_${code}`, `solid_${code}_faces`]);
    const timer = setTimeout(() => preload(info, ["cells", "surface", ...solids]), 1500);
    return () => clearTimeout(timer);
  }, [info]);
  const [ground, setGround] = useState(true), view = VIEWS[step]!;
  return (
    <>
      <SceneGuard step={step}><Scene info={info} {...view} label={t(view.label)}><Layers step={step} info={info} ground={ground} />{ground && step < 3 && <Surface info={info} />}</Scene></SceneGuard>
      <SurfaceSwitch on={ground} onChange={setGround} />
    </>
  );
}

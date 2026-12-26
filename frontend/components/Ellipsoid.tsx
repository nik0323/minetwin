"use client";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { Line2 } from "three/addons/lines/Line2.js";
import { LineGeometry } from "three/addons/lines/LineGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { DOMAINS, type SceneInfo } from "@/lib/scene";
import { reach, ranges, type Limits, type Vario } from "@/lib/variogram";
import { Holes, Label, reduced, Scene, SolidMesh, Surface, SurfaceSwitch, type Point } from "./Scene";
import { useT } from "@/lib/lang";

const HALF = 500, UP = 300, STEP = 200;
const CIRCLE = Array.from({ length: 97 }, (_, i) => [Math.cos((i * Math.PI) / 48), Math.sin((i * Math.PI) / 48), 0]).flat();
const TURNS: Point[] = [[0, 0, 0], [Math.PI / 2, 0, 0], [0, Math.PI / 2, 0]];

/** Las tres elipses principales: dan la forma sin tapar lo de adentro. */
function Rings() {
  const lines = useMemo(() => {
    const geometry = new LineGeometry().setPositions(CIRCLE);
    const material = new LineMaterial({ color: "#F2E9E4", linewidth: 1.8, transparent: true, opacity: 0.85, depthTest: false });
    return TURNS.map((turn) => { const line = new Line2(geometry, material); line.rotation.set(...turn); line.renderOrder = 3; return line; });
  }, []);
  useEffect(() => () => { lines[0]!.geometry.dispose(); lines[0]!.material.dispose(); }, [lines]);
  return lines.map((line, i) => <primitive key={i} object={line} />);
}

function Axis({ to, label }: { to: Point; label: string }) {
  const key = to.join();
  const geometry = useMemo(() => new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute([...to.map((v) => -v), ...to], 3)), [key]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  return (
    <>
      <lineSegments geometry={geometry} renderOrder={4}><lineBasicMaterial color="#E3BDB3" depthTest={false} transparent /></lineSegments>
      <Label at={[to[0] * 1.08, to[1] * 1.08, to[2] * 1.12]} className="axis-label">{label}</Label>
    </>
  );
}

function Body({ v, at, azimuth, limits }: { v: Vario; at: Point; azimuth: number; limits: Limits }) {
  const t = useT();
  const invalidate = useThree((s) => s.invalidate), group = useRef<THREE.Group>(null), shell = useRef<THREE.Group>(null);
  const r = ranges(v), size = useMemo(() => new THREE.Vector3(r.major, r.minor, r.vertical), [r.major, r.minor, r.vertical]);
  // Azimut horario desde el norte: el eje mayor (x local) apunta a 90° − azimut.
  const turn = ((90 - azimuth) * Math.PI) / 180;
  useEffect(() => { invalidate(); }, [turn, size, at, invalidate]);
  useFrame((_, dt) => {
    if (!group.current || !shell.current) return;
    const k = reduced() ? 1 : 1 - Math.exp(-Math.min(dt, 0.1) * 9), z = group.current.rotation.z;
    // El elipsoide es igual dado vuelta: se gira por el lado más corto.
    const left = ((((turn - z + Math.PI / 2) % Math.PI) + Math.PI) % Math.PI) - Math.PI / 2;
    group.current.rotation.z = z + left * k;
    shell.current.scale.lerp(size, k);
    if (Math.abs(left) * (1 - k) > 1e-3 || shell.current.scale.distanceTo(size) > 0.5) invalidate();
  });
  return (
    <group position={at} ref={group}>
      <group ref={shell} scale={[1, 1, 1]}>
        <mesh renderOrder={2}><sphereGeometry args={[1, 48, 32]} /><meshLambertMaterial color="#F2E9E4" transparent opacity={0.26} depthWrite={false} /></mesh>
        <Rings />
      </group>
      <Axis to={[r.major, 0, 0]} label={t("{0} m a lo largo", reach(t, r.major, limits))} />
      <Axis to={[0, -r.minor, 0]} label={t("{0} m a lo ancho", reach(t, r.minor, limits))} />
      <Axis to={[0, 0, r.vertical]} label={t("{0} m de alto", reach(t, r.vertical, limits))} />
    </group>
  );
}

/** Los sondajes y la roca fuera de la caja no aportan a esta vista. */
function Clip({ bounds }: { bounds: SceneInfo["bounds"] }) {
  const { gl, invalidate } = useThree();
  useEffect(() => {
    gl.clippingPlanes = bounds.flatMap(([low, high], axis) => {
      const normal = new THREE.Vector3().setComponent(axis, 1);
      return [new THREE.Plane(normal, 3 - low), new THREE.Plane(normal.clone().negate(), high + 3)];
    });
    invalidate();
    return () => { gl.clippingPlanes = []; };
  }, [gl, bounds, invalidate]);
  return null;
}

/** Elipsoide de alcances en el centro de su roca, con los sondajes alrededor. */
export default function Ellipsoid({ info, v, azimuth, limits }: { info: SceneInfo; v: Vario; azimuth: number; limits: Limits }) {
  const t = useT();
  const at = useMemo(() => v.center.map((c, k) => c - info.origin[k]!) as Point, [v, info]);
  const bounds = useMemo<SceneInfo["bounds"]>(() => {
    const box = (k: 0 | 1 | 2, half: number): [number, number] => {
      const middle = Math.round((at[k] + info.origin[k]) / 100) * 100 - info.origin[k];
      return [middle - half, middle + half];
    };
    return [box(0, HALF), box(1, HALF), box(2, UP)];
  }, [at, info]);
  const rock = DOMAINS[v.domain], [ground, setGround] = useState(false);
  return (
    <><Scene info={info} bounds={bounds} step={STEP} from={[14, -30, 19]} label={t("Elipsoide de alcances de {0}, con su eje mayor hacia los {1}°", t(rock?.name ?? v.domain).toLowerCase(), azimuth)}>
      <Clip bounds={bounds} />
      <Holes info={info} radius={2.2} />
      {info.solids.includes(v.domain) && <SolidMesh info={info} code={v.domain} color={rock?.color ?? "#ADA1B5"} opacity={0.2} />}
      <Body v={v} at={at} azimuth={azimuth} limits={limits} />
      {ground && <Surface info={info} />}
    </Scene><SurfaceSwitch on={ground} onChange={setGround} /></>
  );
}

"use client";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { useFloats } from "@/lib/layers";
import type { SceneInfo } from "@/lib/scene";
import { extend, FAR } from "@/lib/terrain";

/** Una sola secuencia (s): aparece el terreno, bajan los sondajes, se enciende el oro y se abre el rajo. */
const TERRAIN = [0, 3], DRILL = [1.2, 5.2], GOLD = [3.4, 6], PIT = [6.4, 10.4];
const span = (t: number, [from, to]: number[]): number => { const x = Math.min(1, Math.max(0, (t - from!) / (to! - from!))); return x * x * (3 - 2 * x); };
const RICH = 1, STRIDE = 7;

/** Curvas de nivel sobre el fondo, sin relleno, que se pierden a lo lejos. `uPit` lleva cada nodo del terreno al fondo del rajo. */
function Terrain({ info, clock }: { info: SceneInfo; clock: React.RefObject<number> }) {
  const data = useFloats(info, "surface"), [nx, ny] = info.grid;
  const material = useMemo(() => new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide,
    uniforms: { uShow: { value: 0 }, uPit: { value: 0 }, uReach: { value: Math.hypot(...info.bounds.slice(0, 2).map(([a, b]) => (b - a) / 2)) }, uFar: { value: FAR } },
    vertexShader: `attribute float pit; uniform float uPit; varying float vZ; varying float vDug; varying float vR;
      void main() { vec3 p = position; vDug = position.z - pit; p.z = mix(position.z, pit, uPit); vZ = p.z; vR = length(p.xy); gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0); }`,
    fragmentShader: `uniform float uShow; uniform float uPit; uniform float uReach; uniform float uFar; varying float vZ; varying float vDug; varying float vR;
      float line(float step, float width) { float l = vZ / step; float w = max(fwidth(l), 1e-5); float d = abs(fract(l - 0.5) - 0.5) / w; return (1.0 - smoothstep(width * 0.5, width, d)) * (1.0 - smoothstep(0.18, 0.5, w)); }
      void main() {
        float front = uShow * uFar * 1.1, seen = 1.0 - smoothstep(front * 0.8, front, vR);
        float dug = smoothstep(8.0, 30.0, vDug) * uPit, edge = exp(-pow(max(0.0, vR - uReach * 0.6) / (uFar * 0.36), 1.5)) * (1.0 - smoothstep(uFar * 0.75, uFar * 0.98, vR));
        float a = max(line(20.0, 1.1) * mix(0.30, 0.55, dug), line(100.0, 1.7) * 0.75);
        vec3 c = mix(vec3(0.604, 0.549, 0.596), vec3(0.949, 0.824, 0.780), dug);
        float alpha = (a + dug * 0.05) * seen * edge;
        if (alpha < 0.004) discard;
        gl_FragColor = vec4(c, alpha);
      }`,
  }), [info]);
  const geometry = useMemo(() => {
    if (!data) return null;
    const big = extend(data, nx, ny), index = new Uint32Array((big.nx - 1) * (big.ny - 1) * 6);
    let k = 0;
    for (let i = 0; i < big.nx - 1; i++) for (let j = 0; j < big.ny - 1; j++) { const a = i * big.ny + j, b = a + big.ny; index.set([a, b, a + 1, b, b + 1, a + 1], k); k += 6; }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(big.at, 3)); g.setAttribute("pit", new THREE.BufferAttribute(big.pit, 1)); g.setIndex(new THREE.BufferAttribute(index, 1));
    return g;
  }, [data, nx, ny]);
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => { invalidate(); return () => { geometry?.dispose(); }; }, [geometry, invalidate]);
  useEffect(() => () => material.dispose(), [material]);
  useFrame(() => { material.uniforms.uShow!.value = span(clock.current, TERRAIN); material.uniforms.uPit!.value = span(clock.current, PIT); });
  return geometry && <mesh geometry={geometry} material={material} renderOrder={1} />;
}

/** Sondajes como líneas que bajan desde su boca, y los tramos ricos como puntos de luz. */
function Drill({ info, clock }: { info: SceneInfo; clock: React.RefObject<number> }) {
  const data = useFloats(info, "segments"), dpr = useThree((s) => s.viewport.dpr);
  const made = useMemo(() => {
    if (!data) return null;
    const n = data.length / STRIDE, at = new Float32Array(n * 6), depth = new Float32Array(n * 2), gold: number[] = [], when: number[] = [], much: number[] = [];
    let along = 0;
    for (let i = 0; i < n; i++) {
      const k = i * STRIDE, p = data.subarray(k, k + 6), len = Math.hypot(p[3]! - p[0]!, p[4]! - p[1]!, p[5]! - p[2]!);
      // Un tramo que no parte donde terminó el anterior es de otro sondaje.
      if (i === 0 || Math.hypot(p[0]! - data[k - 4]!, p[1]! - data[k - 3]!, p[2]! - data[k - 2]!) > 8) along = 0;
      at.set(p, i * 6); depth[i * 2] = along; along += len; depth[i * 2 + 1] = along;
      const au = data[k + 6]!;
      if (au >= RICH) { gold.push((p[0]! + p[3]!) / 2, (p[1]! + p[4]!) / 2, (p[2]! + p[5]!) / 2); when.push(along); much.push(Math.min(1, Math.log10(au) + 0.25)); }
    }
    const deepest = depth.reduce((a, b) => Math.max(a, b), 1), lines = new THREE.BufferGeometry(), points = new THREE.BufferGeometry();
    lines.setAttribute("position", new THREE.BufferAttribute(at, 3)); lines.setAttribute("depth", new THREE.BufferAttribute(depth.map((d) => d / deepest), 1));
    points.setAttribute("position", new THREE.Float32BufferAttribute(gold, 3)); points.setAttribute("depth", new THREE.Float32BufferAttribute(when.map((d) => d / deepest), 1)); points.setAttribute("much", new THREE.Float32BufferAttribute(much, 1));
    return { lines, points };
  }, [data]);
  const [line, glow] = useMemo(() => {
    const uniforms = { uDown: { value: 0 }, uGold: { value: 0 }, uFade: { value: 1 }, uSize: { value: 1 } }, shared = { transparent: true, depthWrite: false, uniforms };
    return [
      new THREE.ShaderMaterial({ ...shared, vertexShader: "attribute float depth; varying float vD; void main() { vD = depth; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
        fragmentShader: "uniform float uDown; uniform float uFade; varying float vD; void main() { if (vD > uDown) discard; float tip = smoothstep(uDown - 0.03, uDown, vD) * step(uDown, 0.999); gl_FragColor = vec4(mix(vec3(0.60, 0.57, 0.70), vec3(1.0, 0.94, 0.90), tip), mix(0.42 * uFade, 1.0, tip)); }" }),
      new THREE.ShaderMaterial({ ...shared, blending: THREE.AdditiveBlending,
        vertexShader: "attribute float depth; attribute float much; uniform float uDown; uniform float uGold; uniform float uSize; varying float vA; void main() { vA = step(depth, uDown) * uGold * (0.35 + 0.65 * much); vec4 p = modelViewMatrix * vec4(position, 1.0); gl_PointSize = uSize * (3.0 + 7.0 * much) * (2600.0 / -p.z); gl_Position = projectionMatrix * p; }",
        fragmentShader: "varying float vA; void main() { float r = length(gl_PointCoord - 0.5) * 2.0; float a = pow(max(0.0, 1.0 - r), 2.2) * vA; if (a < 0.01) discard; gl_FragColor = vec4(vec3(0.95, 0.70, 0.60), a * 0.42); }" }),
    ] as const;
  }, []);
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => { invalidate(); return () => { made?.lines.dispose(); made?.points.dispose(); }; }, [made, invalidate]);
  useEffect(() => () => { line.dispose(); glow.dispose(); }, [line, glow]);
  useFrame(() => {
    const u = line.uniforms as Record<string, { value: number }>;
    u.uDown!.value = span(clock.current, DRILL); u.uGold!.value = span(clock.current, GOLD); u.uFade!.value = 1 - 0.45 * span(clock.current, PIT); u.uSize!.value = dpr;
  });
  return made && <><lineSegments geometry={made.lines} material={line} renderOrder={2} /><points geometry={made.points} material={glow} renderOrder={3} /></>;
}

/** Gira muy lento alrededor del yacimiento; el puntero la inclina apenas. */
function Orbit({ info, clock, moving, still }: { info: SceneInfo; clock: React.RefObject<number>; moving: boolean; still: boolean }) {
  const angle = useRef(-0.95), lean = useRef({ x: 0, y: 0 });
  useFrame(({ camera, pointer, size }, dt) => {
    const step = moving ? Math.min(dt, 0.05) : 0;
    if (still) clock.current = 99; else { clock.current += step; angle.current += step * 0.035; }
    lean.current.x += (pointer.x * 0.10 - lean.current.x) * step * 2; lean.current.y += (pointer.y * 0.05 - lean.current.y) * step * 2;
    const wide = size.width / size.height, reach = (info.bounds[0][1] - info.bounds[0][0]) * (wide > 1.2 ? 0.92 : 1.5), a = angle.current + (still ? 0 : lean.current.x), tilt = 0.52 - (still ? 0 : lean.current.y);
    camera.position.set(Math.sin(a) * Math.cos(tilt) * reach, -Math.cos(a) * Math.cos(tilt) * reach, Math.sin(tilt) * reach);
    camera.up.set(0, 0, 1); camera.lookAt(0, 0, -120);
    // El yacimiento queda a un lado del texto (escritorio) o sobre él (celular).
    const p = camera as THREE.PerspectiveCamera;
    p.setViewOffset(size.width, size.height, wide > 1.2 ? -size.width * 0.22 : 0, wide > 1.2 ? size.height * 0.02 : size.height * 0.17, size.width, size.height);
  });
  return null;
}

/** `seen`: está a la vista. `moving`: la animación corre. Quieta, solo se dibuja cuando algo cambia, como el tamaño. */
export default function HeroScene({ info, seen, moving, still }: { info: SceneInfo; seen: boolean; moving: boolean; still: boolean }) {
  const clock = useRef(0);
  return (
    <Canvas flat dpr={[1, 2]} frameloop={!seen ? "never" : moving ? "always" : "demand"} camera={{ fov: 38, near: 10, far: 20000 }} gl={{ antialias: true, alpha: true }}>
      <Orbit info={info} clock={clock} moving={moving} still={still} />
      <Terrain info={info} clock={clock} />
      <Drill info={info} clock={clock} />
    </Canvas>
  );
}

"use client";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { num } from "@/lib/format";
import { useFloats, useInts } from "@/lib/layers";
import type { T } from "@/lib/i18n";
import { useT } from "@/lib/lang";
import { coordinates, frameBox, gradeColor, NO_ASSAY, type SceneInfo } from "@/lib/scene";

export type Point = [number, number, number];
type Bounds = { x: [number, number]; y: [number, number]; z: [number, number]; step: number };
export const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Caja con coordenadas: piso y paredes del fondo, que cambian según desde dónde se mira. */
function Frame3D({ b, origin, t }: { b: Bounds; origin: [number, number, number]; t: T }) {
  const [side, setSide] = useState<[number, number]>([-1, -1]);
  // En el celular, la mitad de las coordenadas: si no, se enciman.
  const wide = useThree((s) => s.size.width > 600);
  const cx = (b.x[0] + b.x[1]) / 2, cy = (b.y[0] + b.y[1]) / 2;
  useFrame(({ camera }) => {
    const s: [number, number] = [Math.sign(camera.position.x - cx) || 1, Math.sign(camera.position.y - cy) || 1];
    if (s[0] !== side[0] || s[1] !== side[1]) setSide(s);
  });
  const xs = useMemo(() => coordinates(b.x, origin[0], b.step), [b, origin]);
  const ys = useMemo(() => coordinates(b.y, origin[1], b.step), [b, origin]);
  const zs = useMemo(() => coordinates(b.z, origin[2], b.step / (b.step > 300 ? 2.5 : 2)), [b, origin]);
  const nearX = side[0] > 0 ? b.x[1] : b.x[0], farX = side[0] > 0 ? b.x[0] : b.x[1];
  const nearY = side[1] > 0 ? b.y[1] : b.y[0], farY = side[1] > 0 ? b.y[0] : b.y[1];
  const lines = useMemo(() => {
    const p: number[] = [], z0 = b.z[0];
    const add = (...v: number[]) => p.push(...v);
    for (const x of xs) { add(x, b.y[0], z0, x, b.y[1], z0); add(x, farY, z0, x, farY, b.z[1]); }
    for (const y of ys) { add(b.x[0], y, z0, b.x[1], y, z0); add(farX, y, z0, farX, y, b.z[1]); }
    for (const z of zs) { add(b.x[0], farY, z, b.x[1], farY, z); add(farX, b.y[0], z, farX, b.y[1], z); }
    for (const [x, y] of [[b.x[0], b.y[0]], [b.x[1], b.y[0]], [b.x[1], b.y[1]], [b.x[0], b.y[1]]] as const)
      if (!(x === nearX && y === nearY)) add(x, y, z0, x, y, b.z[1]);
    add(b.x[0], b.y[0], z0, b.x[1], b.y[0], z0, b.x[1], b.y[0], z0, b.x[1], b.y[1], z0,
        b.x[1], b.y[1], z0, b.x[0], b.y[1], z0, b.x[0], b.y[1], z0, b.x[0], b.y[0], z0);
    return new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
  }, [b, xs, ys, zs, nearX, nearY, farX, farY]);
  useEffect(() => () => lines.dispose(), [lines]);
  const pad = b.step * 0.14;
  return (
    <>
      <lineSegments geometry={lines}><lineBasicMaterial color="#5A5E80" transparent opacity={0.75} /></lineSegments>
      {xs.filter((_, i) => wide || i % 2 === 0).map((x) => <Tick key={`x${x}`} at={[x, nearY + side[1] * pad, b.z[0]]}>{num(x + origin[0])}</Tick>)}
      {ys.filter((_, i) => wide || i % 2 === 0).map((y) => <Tick key={`y${y}`} at={[nearX + side[0] * pad, y, b.z[0]]}>{num(y + origin[1])}</Tick>)}
      {/* La de más abajo caería sobre la primera del este. */}
      {zs.filter((z) => z > b.z[0] + pad).filter((_, i) => wide || i % 2 === 0).map((z) => <Tick key={`z${z}`} at={[farX, nearY + side[1] * pad, z]}>{num(z + origin[2])}</Tick>)}
      <Tick name at={[cx, nearY + side[1] * pad * (wide ? 4 : 7), b.z[0]]}>{t("Este (m)")}</Tick>
      <Tick name at={[nearX + side[0] * pad * (wide ? 5 : 9), cy, b.z[0]]}>{t("Norte (m)")}</Tick>
      <Tick name at={[farX, nearY + side[1] * pad, b.z[1] + pad]}>{t("Cota (msnm)")}</Tick>
    </>
  );
}
function Tick({ at, name, children }: { at: [number, number, number]; name?: boolean; children: string }) {
  return <Label at={at} className={name ? "tick tick-name" : "tick"}>{children}</Label>;
}

/** Texto sobre la escena, siempre legible y del mismo tamaño. */
export function Label({ at, className, children }: { at: [number, number, number]; className: string; children: string }) {
  const anchor = useRef<THREE.Group>(null), el = useRef<HTMLSpanElement | null>(null);
  const { gl, invalidate } = useThree();
  const point = useMemo(() => new THREE.Vector3(), []);
  useEffect(() => {
    const span = document.createElement("span");
    span.className = `label3d ${className}`; span.textContent = children;
    gl.domElement.parentElement?.appendChild(span); el.current = span; invalidate();
    return () => span.remove();
  }, [gl, className, children, invalidate]);
  useFrame(({ camera, size }) => {
    if (!anchor.current || !el.current) return;
    // Los controles mueven la cámara antes del dibujo: sin esto el rótulo queda un cuadro atrás.
    camera.updateMatrixWorld();
    anchor.current.getWorldPosition(point).project(camera);
    const x = (point.x + 1) * size.width / 2, y = (1 - point.y) * size.height / 2;
    const w = el.current.offsetWidth / 2 + 4, inside = x > w && x < size.width - w && y > 8 && y < size.height - 8;
    el.current.style.visibility = point.z < 1 && inside ? "visible" : "hidden";
    el.current.style.transform = `translate(-50%, -50%) translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
  });
  return <group ref={anchor} position={at} />;
}

/** Girar, acercar y desplazar. Pide un cuadro nuevo solo cuando algo se mueve. */
function Controls() {
  const { camera, gl, invalidate, set } = useThree();
  useEffect(() => {
    const c = new OrbitControls(camera, gl.domElement);
    Object.assign(c, { enableDamping: false, maxPolarAngle: Math.PI * 0.49, minDistance: 200, zoomSpeed: 0.7 });
    c.update();
    const redraw = () => invalidate();
    c.addEventListener("change", redraw);
    set({ controls: c });
    // En pantallas angostas la vista va dentro de una página que se desplaza: el gesto vertical y la rueda son de
    // la página. Se gira de lado y se acerca con dos dedos.
    const canvas = gl.domElement, narrow = window.matchMedia("(max-width: 900px)");
    const touch = () => { canvas.style.touchAction = narrow.matches ? "pan-y" : "none"; };
    const wheel = (e: WheelEvent) => { if (narrow.matches && !e.ctrlKey) e.stopImmediatePropagation(); };
    const frame = canvas.parentElement;
    touch(); narrow.addEventListener("change", touch);
    frame?.addEventListener("wheel", wheel, { capture: true });
    // El navegador puede quitar la tarjeta gráfica a una pestaña oculta; al volver hay que dibujar de nuevo.
    canvas.addEventListener("webglcontextrestored", redraw);
    return () => {
      narrow.removeEventListener("change", touch);
      frame?.removeEventListener("wheel", wheel, { capture: true });
      canvas.removeEventListener("webglcontextrestored", redraw);
      c.removeEventListener("change", redraw); c.dispose(); set({ controls: null });
    };
  }, [camera, gl, invalidate, set]);
  return null;
}

function Compass({ needle }: { needle: React.RefObject<SVGGElement | null> }) {
  useFrame(({ camera }) => {
    const e = camera.matrixWorld.elements; // eje derecho de la cámara
    const heading = Math.atan2(e[1], e[0]);
    needle.current?.setAttribute("transform", `rotate(${(heading * 180) / Math.PI} 24 24)`);
  });
  return null;
}

const FOV = 32;

/** Encuadra la caja completa, con sus coordenadas, y mueve la cámara con suavidad cuando cambia la vista. */
function View({ from, bounds }: { from: Point; bounds: SceneInfo["bounds"] }) {
  const { camera, controls, invalidate, size } = useThree();
  const goal = useRef<{ p: THREE.Vector3; t: THREE.Vector3 } | null>(null);
  // Los rótulos necesitan aire, y más en una vista chica.
  const fill = size.width > 600 ? 0.87 : 0.8, aspect = size.width / Math.max(size.height, 1);
  const key = [...from, ...bounds.flat(), fill, aspect.toFixed(2)].join();
  useEffect(() => {
    const c = controls as OrbitControls | null;
    if (!c) return;
    const { to, distance } = frameBox(from, bounds, FOV, aspect, fill);
    const t = new THREE.Vector3(...to), p = new THREE.Vector3(...from).setLength(distance).add(t);
    // Un límite más corto que la vista pedida dejaría a la cámara persiguiéndola sin llegar.
    c.maxDistance = distance * 2;
    if (reduced()) { camera.position.copy(p); c.target.copy(t); c.update(); invalidate(); return; }
    goal.current = { p, t }; invalidate();
    const stop = () => { goal.current = null; };
    c.addEventListener("start", stop);
    return () => c.removeEventListener("start", stop);
  }, [key, controls]);
  useFrame((_, dt) => {
    const c = controls as OrbitControls | null;
    if (!goal.current || !c) return;
    const left = camera.position.distanceTo(goal.current.p), k = 1 - Math.exp(-Math.min(dt, 0.1) * 3.2);
    camera.position.lerp(goal.current.p, k); c.target.lerp(goal.current.t, k); c.update();
    const now = camera.position.distanceTo(goal.current.p);
    if (now < 2 || now >= left) goal.current = null; else invalidate();
  });
  return null;
}

/** `from`: dirección desde la que se mira; el encuadre sale del tamaño de la vista. `light`: de dónde viene la luz.
 * `bounds`: caja que se muestra (m), si no es la del yacimiento; `step`: separación de sus coordenadas (m). */
export function Scene({ info, from, light = [-15, -9, 26], bounds: box = info.bounds, step = 500, children, label }: { info: SceneInfo; from: Point; light?: Point; bounds?: SceneInfo["bounds"]; step?: number; children: React.ReactNode; label: string }) {
  const needle = useRef<SVGGElement>(null), t = useT();
  const bounds = useMemo<Bounds>(() => ({ x: box[0], y: box[1], z: box[2], step }), [box, step]);
  return (
    <div className="scene" role="img" aria-label={label}>
      <Canvas flat frameloop="demand" dpr={[1, 2]} camera={{ up: [0, 0, 1], position: from.map((v) => v * 150) as Point, fov: FOV, near: 10, far: 40000 }}
        fallback={<p>{t("Este navegador no puede mostrar gráficos 3D.")}</p>}>
        <color attach="background" args={["#22223B"]} />
        <ambientLight intensity={1.5} />
        <directionalLight position={light} intensity={2.2} />
        <Frame3D b={bounds} origin={info.origin} t={t} />
        {children}
        <Controls />
        <View from={from} bounds={box} />
        <Compass needle={needle} />
      </Canvas>
      <svg className="compass" viewBox="0 0 48 48" aria-hidden>
        <circle cx="24" cy="24" r="22" /><g ref={needle}><path d="M24 15 L29 34 L24 31 L19 34 Z" /><text x="24" y="13">N</text></g>
      </svg>
    </div>
  );
}

const UP = new THREE.Vector3(0, 1, 0);
/** Sondajes, tramo a tramo; `faded`: sin color de ley, como fondo. */
export function Holes({ info, faded = false, radius = 5 }: { info: SceneInfo; faded?: boolean; radius?: number }) {
  const data = useFloats(info, "segments");
  const mesh = useRef<THREE.InstancedMesh>(null);
  const invalidate = useThree((s) => s.invalidate);
  const count = data ? data.length / 7 : 0;
  useEffect(() => {
    const m = mesh.current; if (!m || !data) return;
    const a = new THREE.Vector3(), b = new THREE.Vector3(), d = new THREE.Vector3(), q = new THREE.Quaternion(), M = new THREE.Matrix4(), c = new THREE.Color();
    for (let i = 0; i < count; i++) {
      a.fromArray(data, i * 7); b.fromArray(data, i * 7 + 3); d.subVectors(b, a);
      const len = d.length(); q.setFromUnitVectors(UP, d.normalize());
      const au = data[i * 7 + 6]!, r = !faded && au >= 1 ? radius * 1.5 : radius;
      M.compose(a.add(b).multiplyScalar(0.5), q, new THREE.Vector3(r, len, r)); m.setMatrixAt(i, M);
      if (faded) c.set("#7F7A97"); else c.setRGB(...(au < 0 ? NO_ASSAY : gradeColor(au)), THREE.SRGBColorSpace);
      m.setColorAt(i, c);
    }
    m.instanceMatrix.needsUpdate = true; if (m.instanceColor) m.instanceColor.needsUpdate = true;
    m.computeBoundingSphere(); invalidate();
  }, [data, count, faded, radius, invalidate]);
  if (!data) return null;
  return (
    <instancedMesh ref={mesh} args={[undefined, undefined, count]}>
      <cylinderGeometry args={[1, 1, 1, 5, 1, true]} /><meshBasicMaterial />
    </instancedMesh>
  );
}

/** Volumen modelado de una roca. */
export function SolidMesh({ info, code, color, opacity }: { info: SceneInfo; code: string; color: string; opacity: number }) {
  const v = useFloats(info, `solid_${code}`), f = useInts(info, `solid_${code}_faces`);
  const invalidate = useThree((s) => s.invalidate);
  const g = useMemo(() => {
    if (!v || !f) return null;
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(v, 3)); geo.setIndex(new THREE.BufferAttribute(f, 1));
    geo.computeVertexNormals(); return geo;
  }, [v, f]);
  useEffect(() => { invalidate(); return () => g?.dispose(); }, [g, invalidate]);
  if (!g) return null;
  return <mesh geometry={g}><meshLambertMaterial color={color} transparent={opacity < 1} opacity={opacity} depthWrite={opacity > 0.6} side={THREE.DoubleSide} /></mesh>;
}

/** Celdas estimadas sobre la ley de corte; cada una mide 20 m. */
export function Cells({ info }: { info: SceneInfo }) {
  const data = useFloats(info, "cells");
  const mesh = useRef<THREE.InstancedMesh>(null);
  const invalidate = useThree((s) => s.invalidate);
  const count = data ? data.length / 4 : 0;
  useEffect(() => {
    const m = mesh.current; if (!m || !data) return;
    const M = new THREE.Matrix4(), c = new THREE.Color();
    for (let i = 0; i < count; i++) {
      M.makeScale(18, 18, 18).setPosition(data[i * 4]!, data[i * 4 + 1]!, data[i * 4 + 2]!); m.setMatrixAt(i, M);
      m.setColorAt(i, c.setRGB(...gradeColor(data[i * 4 + 3]!), THREE.SRGBColorSpace));
    }
    m.instanceMatrix.needsUpdate = true; if (m.instanceColor) m.instanceColor.needsUpdate = true;
    m.computeBoundingSphere(); invalidate();
  }, [data, count, invalidate]);
  if (!data) return null;
  return <instancedMesh ref={mesh} args={[undefined, undefined, count]}><boxGeometry /><meshLambertMaterial /></instancedMesh>;
}

/** Malla del terreno; `dug`: cuánto se excava en cada nodo (m). */
function groundGeometry(data: Float32Array, nx: number, ny: number): THREE.BufferGeometry {
  const n = nx * ny, p = new Float32Array(n * 3), dug = new Float32Array(n), idx: number[] = [];
  for (let i = 0; i < n; i++) { p.set(data.subarray(i * 4, i * 4 + 3), i * 3); dug[i] = data[i * 4 + 2]! - data[i * 4 + 3]!; }
  for (let i = 0; i < nx - 1; i++) for (let j = 0; j < ny - 1; j++) { const a = i * ny + j, b = a + ny; idx.push(a, b, a + 1, b, b + 1, a + 1); }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(p, 3)); geo.setAttribute("dug", new THREE.BufferAttribute(dug, 1));
  geo.setIndex(idx); geo.computeVertexNormals(); return geo;
}

/** Curvas claras cada 25 m y más marcadas cada 100, sobre un velo que deja ver lo de abajo. */
function veil(shader: { vertexShader: string; fragmentShader: string }) {
  shader.vertexShader = shader.vertexShader.replace("#include <common>", "#include <common>\nvarying float vZ;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvZ = position.z;");
  shader.fragmentShader = shader.fragmentShader.replace("#include <common>", `#include <common>
      varying float vZ;
      float level(float step, float width) { float l = vZ / step; float w = max(fwidth(l), 1e-5); return (1.0 - smoothstep(width * 0.5, width, abs(fract(l - 0.5) - 0.5) / w)) * (1.0 - smoothstep(0.25, 0.6, w)); }`)
    .replace("#include <color_fragment>", "#include <color_fragment>\ndiffuseColor.a = max(0.13, max(level(25.0, 1.1) * 0.38, level(100.0, 1.6) * 0.8));");
}
/** Superficie translúcida, para ubicarse: qué queda bajo qué parte del cerro. */
export function Surface({ info }: { info: SceneInfo }) {
  const data = useFloats(info, "surface"), invalidate = useThree((s) => s.invalidate), [nx, ny] = info.grid;
  const g = useMemo(() => (data ? groundGeometry(data, nx, ny) : null), [data, nx, ny]);
  useEffect(() => { invalidate(); return () => { g?.dispose(); invalidate(); }; }, [g, invalidate]);
  return g && <mesh geometry={g} renderOrder={1}><meshBasicMaterial color="#C9ADA7" transparent depthWrite={false} side={THREE.DoubleSide} onBeforeCompile={veil} /></mesh>;
}
/** Interruptor de la superficie; va sobre la escena, no dentro. */
export function SurfaceSwitch({ on, onChange }: { on: boolean; onChange: (on: boolean) => void }) {
  const t = useT();
  return <label className="surface-switch"><input type="checkbox" role="switch" checked={on} onChange={(e) => onChange(e.target.checked)} /><i aria-hidden />{t("Superficie")}</label>;
}

/** Curvas de nivel cada 50 m, como en un plano topográfico. `whole` en 0 deja solo la excavación, translúcida. */
const contours = (whole: { value: number }) => (shader: THREE.WebGLProgramParametersWithUniforms) => {
  shader.uniforms.uWhole = whole;
  drawContours(shader);
};
function drawContours(shader: { vertexShader: string; fragmentShader: string }) {
  shader.vertexShader = shader.vertexShader.replace("#include <common>", "#include <common>\nattribute float dug; varying float vZ; varying float vDug;")
    .replace("#include <begin_vertex>", "#include <begin_vertex>\nvZ = position.z; vDug = dug;");
  shader.fragmentShader = shader.fragmentShader.replace("#include <common>", "#include <common>\nuniform float uWhole; varying float vZ; varying float vDug;")
    // Más oscuro mientras más hondo: sin esto la excavación se lee como un cerro.
    .replace("#include <color_fragment>", `
      if (uWhole < 0.5 && vDug < 9.0) discard;
      diffuseColor.a = mix(0.42, 1.0, uWhole);
      vec3 pit = mix(vec3(0.89, 0.80, 0.75), vec3(0.03, 0.02, 0.06), clamp(vDug / 330.0, 0.0, 1.0));
      diffuseColor.rgb = mix(vec3(0.115, 0.125, 0.235), pit, smoothstep(9.0 - fwidth(vDug), 9.0 + fwidth(vDug), vDug));`)
    .replace("#include <dithering_fragment>", `#include <dithering_fragment>
      float lvl = vZ / 50.0; float d = abs(fract(lvl - 0.5) - 0.5) / max(fwidth(lvl), 1e-5);
      gl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(0.02, 0.02, 0.05), (1.0 - smoothstep(0.4, 1.4, d)) * 0.55);`);
}

/** Terreno que se excava hasta el rajo: la animación muestra qué se saca. Sin `ground` queda solo la excavación. */
export function Pit({ info, ground = true }: { info: SceneInfo; ground?: boolean }) {
  const whole = useRef({ value: 1 }), compile = useMemo(() => contours(whole.current), []);
  const data = useFloats(info, "surface");
  const invalidate = useThree((s) => s.invalidate);
  const t = useRef(0);
  const [nx, ny] = info.grid;
  const g = useMemo(() => (data ? groundGeometry(data, nx, ny) : null), [data, nx, ny]);
  useEffect(() => { whole.current.value = ground ? 1 : 0; invalidate(); }, [ground, invalidate]);
  useEffect(() => { t.current = reduced() ? 0.999 : 0; invalidate(); return () => g?.dispose(); }, [g, invalidate]);
  useFrame((_, dt) => {
    if (!g || !data || t.current >= 1) return;
    t.current = Math.min(1, t.current + Math.min(dt, 0.1) / 2.4);
    const k = 1 - (1 - t.current) ** 3, pos = g.attributes.position as THREE.BufferAttribute;
    for (let i = 0; i < pos.count; i++) pos.setZ(i, data[i * 4 + 2]! + (data[i * 4 + 3]! - data[i * 4 + 2]!) * k);
    pos.needsUpdate = true; g.computeVertexNormals(); invalidate();
  });
  if (!g) return null;
  return <mesh geometry={g}><meshLambertMaterial color="#ffffff" side={THREE.DoubleSide} transparent depthWrite={ground} onBeforeCompile={compile} /></mesh>;
}

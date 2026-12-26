/** Malla de terreno: nodos `nx * ny` en orden de x y luego y, con su cota y el fondo del rajo (m, locales). */
export interface Mesh { nx: number; ny: number; at: Float32Array<ArrayBuffer>; pit: Float32Array<ArrayBuffer> }

/** Radio (m) hasta donde llega el terreno de la portada, y distancia al borde en que deja de seguir al real. */
export const FAR = 8000;
const BLEND = 1500, GROWTH = 1.06, WIDEST = 55;

/** Cerros suaves e inventados (m), con la caída de sur a norte del sector. Siempre iguales. */
const hills = (x: number, y: number): number =>
  -280 * Math.tanh(y / 1600) + 130 * Math.sin(x / 610 + 1.3 * Math.sin(y / 1130)) * Math.cos(y / 740 + 0.4)
  + 75 * Math.sin((x + 0.8 * y) / 390 + 2.1) + 45 * Math.cos((0.7 * x - y) / 270 + 0.9 * Math.sin(x / 830));

/** Nodos que siguen después del borde, cada vez más separados. */
function beyond(step: number, edge: number): number[] {
  const out: number[] = [];
  for (let gap = step, at = edge; at < FAR; gap = Math.min(gap * GROWTH, WIDEST)) out.push(at += gap);
  return out;
}

/**
 * Prolonga el terreno más allá de los datos para que la portada no muestre dónde terminan. Solo es decorado:
 * ningún cálculo lo usa. Adentro no cambia nada. Afuera refleja el terreno respecto de su borde, que conserva
 * cota y pendiente, y de a poco pasa a cerros inventados.
 */
export function extend(surface: Float32Array, nx: number, ny: number): Mesh {
  const x0 = surface[0]!, y0 = surface[1]!, dx = surface[ny * 4]! - x0, dy = surface[5]! - y0, x1 = x0 + dx * (nx - 1), y1 = y0 + dy * (ny - 1);
  const z = (i: number, j: number) => surface[(i * ny + j) * 4 + 2]!;
  const inside = (x: number, y: number): number => {
    const u = Math.min(nx - 1, Math.max(0, (x - x0) / dx)), v = Math.min(ny - 1, Math.max(0, (y - y0) / dy)), i = Math.min(nx - 2, Math.floor(u)), j = Math.min(ny - 2, Math.floor(v)), a = u - i, b = v - j;
    return (1 - a) * ((1 - b) * z(i, j) + b * z(i, j + 1)) + a * ((1 - b) * z(i + 1, j) + b * z(i + 1, j + 1));
  };
  const alongX = (x: number, y: number): number => { const e = Math.min(x1, Math.max(x0, x)); return e === x ? inside(x, y) : 2 * inside(e, y) - inside(2 * e - x, y); };
  const mirrored = (x: number, y: number): number => { const e = Math.min(y1, Math.max(y0, y)); return e === y ? alongX(x, y) : 2 * alongX(x, e) - alongX(x, 2 * e - y); };
  const axis = (from: number, to: number, step: number, n: number) => {
    const before = beyond(step, -from).map((v) => -v).reverse();
    return { all: [...before, ...Array.from({ length: n }, (_, i) => from + i * step), ...beyond(step, to)], skip: before.length };
  };
  const xs = axis(x0, x1, dx, nx), ys = axis(y0, y1, dy, ny), n = xs.all.length * ys.all.length, at = new Float32Array(n * 3), pit = new Float32Array(n);
  let k = 0;
  xs.all.forEach((x, p) => ys.all.forEach((y, q) => {
    const i = p - xs.skip, j = q - ys.skip;
    if (i >= 0 && i < nx && j >= 0 && j < ny) {
      const from = (i * ny + j) * 4;
      at.set(surface.subarray(from, from + 3), k * 3); pit[k] = surface[from + 3]!;
    } else {
      const far = Math.min(1, Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(y0 - y, 0, y - y1)) / BLEND), mix = far * far * (3 - 2 * far);
      const height = mix === 1 ? hills(x, y) : (1 - mix) * mirrored(x, y) + mix * hills(x, y);
      at.set([x, y, height], k * 3); pit[k] = height;
    }
    k++;
  }));
  return { nx: xs.all.length, ny: ys.all.length, at, pit };
}

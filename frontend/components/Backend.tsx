"use client";
import { useState } from "react";
import { REPO } from "@/lib/methods";

interface Part { id: string; name: string; tool: string; does: string; example: string; why: string; code: [string, string][] }
/** El camino de los datos, en orden. Cada pieza dice qué hace, qué deja y por qué se eligió. */
const PARTS: Part[] = [
  { id: "crudo", name: "Archivos crudos", tool: "CSV", does: "Collares, desviaciones, ensayos y litología, tal como llegaron.", example: "Traen problemas reales: separadores distintos, −99 en vez de vacío, tramos traslapados, y el este y el norte cruzados.", why: "No se modifican nunca. Un registro con la huella de cada archivo avisa si alguno cambia.", code: [["src/minetwin/io/manifest.py", "Registro de archivos"]] },
  { id: "silver", name: "Limpieza", tool: "pandas y pandera", does: "Quince reglas de calidad dejan tablas con tipos y unidades.", example: "Una fila que no cumple no se borra: queda en cuarentena, una tabla aparte, con el motivo.", why: "Separar crudo, limpio y calculado permite volver de un resultado a las filas de las que salió.", code: [["src/minetwin/silver", "Reglas de calidad"], ["docs/adr/020-silver-reglas-cuarentena.md", "Decisión"]] },
  { id: "calculo", name: "Cálculo", tool: "Python y numba", does: "Trazas, sólidos, variogramas, kriging, simulación, rajo y plan minero.", example: "El kriging, la simulación y el optimizador de rajo son código propio. El kriging y el optimizador se comparan con librerías conocidas; la simulación se controla con sus propias estadísticas.", why: "Escribirlos obliga a entenderlos, y permite explicar cada número.", code: [["src/minetwin/geostats", "Geoestadística"], ["src/minetwin/economics", "Economía"], ["docs/adr/011-geoestadistica-propia.md", "Decisión"]] },
  { id: "orquesta", name: "Orden de los pasos", tool: "DVC y Dagster", does: "Saben qué depende de qué: si cambia un parámetro, se rehace solo lo que toca.", example: "Al corregir los ejes de las coordenadas se recalculó todo con un comando.", why: "Cada resultado se puede repetir, y se sabe con qué datos y parámetros se hizo.", code: [["dvc.yaml", "Pasos"], ["orchestration/assets.py", "Dagster"]] },
  { id: "base", name: "Base de datos", tool: "PostgreSQL y PostGIS", does: "Recibe los resultados en una sola transacción: o entra todo o no entra nada.", example: "Guarda sondajes con su geometría, bloques, recursos, el plan y los casos que pide la web.", why: "La web nunca lee archivos sueltos, así que todas las páginas muestran la misma versión.", code: [["src/minetwin/serving/load.py", "Carga"], ["docs/adr/036-capa-de-servicio-en-postgis.md", "Decisión"]] },
  { id: "api", name: "API", tool: "FastAPI", does: "Responde consultas y resuelve casos económicos nuevos.", example: "Los casos esperan en una cola y corren de a uno; el resultado se guarda y no se calcula dos veces.", why: "Separa el cálculo de la pantalla: otro sistema podría usar los mismos datos.", code: [["api/data.py", "Rutas"], ["src/minetwin/serving/cases.py", "Cola de casos"]] },
  { id: "web", name: "Esta página", tool: "Next.js y three.js", does: "Dibuja y explica. No calcula resultados: los pide.", example: "El 3D recibe las coordenadas en binario, listas para armar las formas y dibujarlas.", why: "Una sola versión de cada fórmula, en Python y con pruebas.", code: [["frontend", "Código de la web"], ["docs/adr/044-frontend-next.md", "Decisión"]] },
];

export default function Backend() {
  const [at, set] = useState(0), part = PARTS[at]!;
  const move = (e: React.KeyboardEvent) => {
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: PARTS.length - 1 }[e.key];
    if (to === undefined || !PARTS[to]) return;
    e.preventDefault(); set(to); document.getElementById(`tab-${PARTS[to].id}`)?.focus();
  };
  return (
    <div className="backend">
      <ol role="tablist" aria-label="Piezas del sistema" onKeyDown={move}>
        {PARTS.map((p, i) => <li key={p.id} role="presentation"><button type="button" role="tab" id={`tab-${p.id}`} aria-selected={i === at} aria-controls="backend-part" tabIndex={i === at ? 0 : -1} onClick={() => set(i)}><b>{p.name}</b><span>{p.tool}</span></button></li>)}
      </ol>
      <div id="backend-part" role="tabpanel" aria-labelledby={`tab-${part.id}`} className="part">
        <h3>{part.does}</h3>
        <dl><div><dt>Por ejemplo</dt><dd>{part.example}</dd></div><div><dt>Por qué así</dt><dd>{part.why}</dd></div>
          <div><dt>Dónde está</dt><dd>{part.code.map(([file, name]) => <a key={file} href={`${REPO}/${/\.\w+$/.test(file) ? "blob" : "tree"}/master/${file}`} target="_blank" rel="noreferrer">{name}</a>)}</dd></div></dl>
      </div>
    </div>
  );
}

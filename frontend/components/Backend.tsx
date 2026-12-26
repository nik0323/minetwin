"use client";
import { useState } from "react";
import { REPO } from "@/lib/methods";
import { useT } from "@/lib/lang";
import { msg, type Msg } from "@/lib/i18n";

interface Part { id: string; name: Msg; tool: string | Msg; does: Msg; example: Msg; why: Msg; code: [string, Msg][] }
/** El camino de los datos, en orden. Cada pieza dice qué hace, qué deja y por qué se eligió. */
const PARTS: Part[] = [
  { id: "crudo", name: msg("Archivos crudos"), tool: "CSV", does: msg("Collares, desviaciones, ensayos y litología, tal como llegaron."), example: msg("Traen problemas reales: separadores distintos, −99 en vez de vacío, tramos traslapados, y el este y el norte cruzados."), why: msg("No se modifican nunca. Un registro con la huella de cada archivo avisa si alguno cambia."), code: [["src/minetwin/io/manifest.py", msg("Registro de archivos")]] },
  { id: "silver", name: msg("Limpieza"), tool: msg("pandas y pandera"), does: msg("Quince reglas de calidad dejan tablas con tipos y unidades."), example: msg("Una fila que no cumple no se borra: queda en cuarentena, una tabla aparte, con el motivo."), why: msg("Separar crudo, limpio y calculado permite volver de un resultado a las filas de las que salió."), code: [["src/minetwin/silver", msg("Reglas de calidad")], ["docs/adr/020-silver-reglas-cuarentena.md", msg("Decisión")]] },
  { id: "calculo", name: msg("Cálculo"), tool: msg("Python y numba"), does: msg("Trazas, sólidos, variogramas, kriging, simulación, rajo y plan minero."), example: msg("El kriging, la simulación y el optimizador de rajo son código propio. El kriging y el optimizador se comparan con librerías conocidas; la simulación se controla con sus propias estadísticas."), why: msg("Escribirlos obliga a entenderlos, y permite explicar cada número."), code: [["src/minetwin/geostats", msg("Geoestadística")], ["src/minetwin/economics", msg("Economía")], ["docs/adr/011-geoestadistica-propia.md", msg("Decisión")]] },
  { id: "orquesta", name: msg("Orden de los pasos"), tool: msg("DVC y Dagster"), does: msg("Saben qué depende de qué: si cambia un parámetro, se rehace solo lo que toca."), example: msg("Al corregir los ejes de las coordenadas se recalculó todo con un comando."), why: msg("Cada resultado se puede repetir, y se sabe con qué datos y parámetros se hizo."), code: [["dvc.yaml", msg("Pasos")], ["orchestration/assets.py", msg("Dagster")]] },
  { id: "base", name: msg("Base de datos"), tool: msg("PostgreSQL y PostGIS"), does: msg("Recibe los resultados en una sola transacción: o entra todo o no entra nada."), example: msg("Guarda sondajes con su geometría, bloques, recursos, el plan y los casos que pide la web."), why: msg("La web nunca lee archivos sueltos, así que todas las páginas muestran la misma versión."), code: [["src/minetwin/serving/load.py", msg("Carga")], ["docs/adr/036-capa-de-servicio-en-postgis.md", msg("Decisión")]] },
  { id: "api", name: msg("API"), tool: msg("FastAPI"), does: msg("Responde consultas y resuelve casos económicos nuevos."), example: msg("Los casos esperan en una cola y corren de a uno; el resultado se guarda y no se calcula dos veces."), why: msg("Separa el cálculo de la pantalla: otro sistema podría usar los mismos datos."), code: [["api/data.py", msg("Rutas")], ["src/minetwin/serving/cases.py", msg("Cola de casos")]] },
  { id: "web", name: msg("Esta página"), tool: msg("Next.js y three.js"), does: msg("Dibuja y explica. No calcula resultados: los pide."), example: msg("El 3D recibe las coordenadas en binario, listas para armar las formas y dibujarlas."), why: msg("Una sola versión de cada fórmula, en Python y con pruebas."), code: [["frontend", msg("Código de la web")], ["docs/adr/044-frontend-next.md", msg("Decisión")]] },
];

export default function Backend() {
  const t = useT();
  const [at, set] = useState(0), part = PARTS[at]!;
  const move = (e: React.KeyboardEvent) => {
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: PARTS.length - 1 }[e.key];
    if (to === undefined || !PARTS[to]) return;
    e.preventDefault(); set(to); document.getElementById(`tab-${PARTS[to].id}`)?.focus();
  };
  return (
    <div className="backend">
      <ol role="tablist" aria-label={t("Piezas del sistema")} onKeyDown={move}>
        {PARTS.map((p, i) => <li key={p.id} role="presentation"><button type="button" role="tab" id={`tab-${p.id}`} aria-selected={i === at} aria-controls="backend-part" tabIndex={i === at ? 0 : -1} onClick={() => set(i)}><b>{t(p.name)}</b><span>{t(p.tool)}</span></button></li>)}
      </ol>
      <div id="backend-part" role="tabpanel" aria-labelledby={`tab-${part.id}`} className="part">
        <h3>{t(part.does)}</h3>
        <dl><div><dt>{t("Por ejemplo")}</dt><dd>{t(part.example)}</dd></div><div><dt>{t("Por qué así")}</dt><dd>{t(part.why)}</dd></div>
          <div><dt>{t("Dónde está")}</dt><dd>{part.code.map(([file, name]) => <a key={file} href={`${REPO}/${/\.\w+$/.test(file) ? "blob" : "tree"}/master/${file}`} target="_blank" rel="noreferrer">{t(name)}</a>)}</dd></div></dl>
      </div>
    </div>
  );
}

import type { Metadata } from "next";
import Backend from "@/components/Backend";
import Live from "@/components/Live";
import Method from "@/components/Method";
import { METHODS, REPO, type MethodId } from "@/lib/methods";

export const metadata: Metadata = { title: "Cómo está hecho" };

const DOCS: [string, string, string][] = [
  ["docs/informe.pdf", "Informe técnico (PDF)", "La memoria de cálculo completa, con todas las tablas."],
  ["docs/methodology", "Metodología", "Lo mismo por temas, con las cifras al día."],
  ["docs/adr", "Decisiones", "Qué se eligió en cada bifurcación, qué se descartó y por qué."],
  ["configs", "Parámetros", "Todos los valores que se pueden cambiar, con su justificación."],
];

export default function Page() {
  return (
    <main className="page made">
      <header className="lead"><h1>Cómo está hecho</h1>
        <p>Una cifra de esta web recorre siete piezas antes de llegar a la pantalla. Toca cada una para ver qué hace, por qué se eligió y dónde está su código.</p></header>
      <Backend />
      <section aria-labelledby="live-title"><h2 id="live-title">Qué pasa cuando mueves un control</h2>
        <p className="intro">El navegador no calcula nada. Manda lo que cambiaste, la API busca de nuevo el mejor plan entre unas 4 000 combinaciones y guarda el resultado. Este botón hace ese pedido ahora mismo y muestra cada mensaje con su tiempo.</p>
        <Live /></section>
      <section aria-labelledby="methods-title"><h2 id="methods-title">Cómo se calculó cada resultado</h2>
        <p className="intro">El método en pasos cortos, su fórmula, cómo se comprobó y qué no se puede concluir.</p>
        <div className="methods">{(Object.keys(METHODS) as MethodId[]).map((id) => <Method key={id} of={id} listed />)}</div></section>
      <section aria-labelledby="error-title" className="story"><h2 id="error-title">Un error encontrado en los datos</h2>
        <p>La base rotula como «norte-sur» la columna del este, y al revés. Las coordenadas se leían cruzadas, y cada sondaje apuntaba hacia otro lado.</p>
        <p>Se comprobó con los propios datos. Si la orientación es la correcta, dos sondajes que pasan cerca deben encontrar la misma roca y leyes parecidas. De 16 orientaciones, la de los ejes intercambiados fue la que mejor calzó, y lo mismo mostraron por separado el oro, el arsénico y el zinc.</p>
        <p>Con los ejes corregidos el modelo predice mejor las zonas que no vio. También hay 28 % menos oro que antes, pero mejor ubicado para sacarlo: el proyecto rinde más. <a href={`${REPO}/blob/master/docs/adr/047-ejes-de-las-coordenadas.md`} target="_blank" rel="noreferrer">Ver la prueba y su efecto</a></p></section>
      <section aria-labelledby="docs-title"><h2 id="docs-title">Para revisar a fondo</h2>
        <ul className="docs">{DOCS.map(([file, name, what]) => <li key={file}><a href={`${REPO}/${/\.\w+$/.test(file) ? "blob" : "tree"}/master/${file}`} target="_blank" rel="noreferrer">{name}</a><span>{what}</span></li>)}</ul></section>
    </main>
  );
}

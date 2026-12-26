import type { Metadata } from "next";
import Backend from "@/components/Backend";
import Live from "@/components/Live";
import Method from "@/components/Method";
import { AUTHOR } from "@/lib/author";
import { METHODS, REPO, type MethodId } from "@/lib/methods";
import { getT } from "@/lib/server-lang";
import { msg, type Msg } from "@/lib/i18n";

export const generateMetadata = async (): Promise<Metadata> => ({ title: (await getT())("Cómo está hecho") });

const DOCS: [string, Msg, Msg][] = [
  ["docs/informe.pdf", msg("Informe técnico (PDF)"), msg("La memoria de cálculo completa, con todas las tablas.")],
  ["docs/methodology", msg("Metodología"), msg("Lo mismo por temas, con las cifras al día.")],
  ["docs/adr", msg("Decisiones"), msg("Qué se eligió en cada bifurcación, qué se descartó y por qué.")],
  ["configs", msg("Parámetros"), msg("Todos los valores que se pueden cambiar, con su justificación.")],
];

export default async function Page() {
  const t = await getT();
  return (
    <main className="page made">
      <header className="lead"><h1>{t("Cómo está hecho")}</h1>
        <p>{t("Una cifra de esta web recorre siete piezas antes de llegar a la pantalla. Toca cada una para ver qué hace, por qué se eligió y dónde está su código.")}</p></header>
      <Backend />
      <section aria-labelledby="live-title"><h2 id="live-title">{t("Qué pasa cuando mueves un control")}</h2>
        <p className="intro">{t("El navegador no calcula el plan. Manda lo que cambiaste, la API busca de nuevo el mejor entre casi 5 000 combinaciones y guarda el resultado. Este botón hace ese pedido ahora mismo y muestra cada mensaje con su tiempo.")}</p>
        <Live /></section>
      <section aria-labelledby="methods-title"><h2 id="methods-title">{t("Cómo se calculó cada resultado")}</h2>
        <p className="intro">{t("El método en pasos cortos, su fórmula, cómo se comprobó y qué no se puede concluir.")}</p>
        <div className="methods">{(Object.keys(METHODS) as MethodId[]).map((id) => <Method key={id} of={id} listed />)}</div></section>
      <section aria-labelledby="error-title" className="story"><h2 id="error-title">{t("Un error encontrado en los datos")}</h2>
        <p>{t("La base rotula como «norte-sur» la columna del este, y al revés. Las coordenadas se leían cruzadas, y cada sondaje apuntaba hacia otro lado.")}</p>
        <p>{t("Se comprobó con los propios datos. Si la orientación es la correcta, dos sondajes que pasan cerca deben encontrar leyes parecidas. De 16 orientaciones, la de los ejes intercambiados fue la que mejor calzó en oro y en arsénico. Para descartar la casualidad se giró cada grupo de sondajes al azar 300 veces: ninguna la igualó. El zinc apunta a lo mismo con menos fuerza, y el tipo de roca no distingue.")}</p>
        <p>{t.rich("Con los ejes corregidos el modelo predice mejor las zonas que no vio. Hay 28 % menos oro que antes. El proyecto gana algo menos en total (262 millones de dólares contra 287), pero rinde más por año (11.3 % contra 9.0 %), porque hay que mover menos estéril. {0}", <a href={`${REPO}/blob/master/docs/adr/047-ejes-de-las-coordenadas.md`} target="_blank" rel="noreferrer">{t("Ver la prueba y su efecto")}</a>)}</p></section>
      <section aria-labelledby="who-title"><h2 id="who-title">{t("De dónde sale")}</h2>
        <p className="intro">{t("Es un proyecto personal de {0}, hecho a partir de la base de sondajes del curso universitario Modelamiento y Evaluación de Recursos. Los precios, costos e impuestos vienen de fuentes públicas, y cada supuesto dice la suya en la página de Economía.", AUTHOR.name)}</p></section>
      <section aria-labelledby="docs-title"><h2 id="docs-title">{t("Para revisar a fondo")}</h2>
        <ul className="docs">{DOCS.map(([file, name, what]) => <li key={file}><a href={`${REPO}/${/\.\w+$/.test(file) ? "blob" : "tree"}/master/${file}`} target="_blank" rel="noreferrer">{t(name)}</a><span>{t(what)}</span></li>)}</ul></section>
    </main>
  );
}

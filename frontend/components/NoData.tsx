/** Página sin datos: qué falta y cómo resolverlo. */
export default function NoData({ what }: { what: string }) {
  return (
    <main className="page empty"><h1>No hay datos para mostrar</h1>
      <p>La página está bien, pero la API de datos no responde o todavía no tiene {what}.</p>
      <p>Levanta el proyecto con <code>make up</code>, carga los datos con <code>make load-postgis</code> y vuelve a abrir esta página.</p>
    </main>
  );
}

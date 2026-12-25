# ADR-042: Las cifras de la documentación salen de gold y se citan por nombre
Fecha: 2026-12-24   Estado: aceptado

## Contexto
El README, las páginas de metodología y el informe en LaTeX (ADR-017) repiten resultados. En la semana previa las cifras de
recursos y del plan cambiaron tres veces. `data/` y `reports/` no se versionan, así que CI y GitHub no pueden leerlas de ahí.

## Decisión
- `make cifras` lee silver, gold y `configs/` y escribe `docs/cifras.json`, versionado: nombre, texto y qué es.
- Los textos citan por nombre. En Markdown el número queda escrito entre dos comentarios (`<!-- cifra:nombre -->287<!-- /cifra -->`) y
  `make cifras` lo actualiza: se lee igual en GitHub y en el sitio. En LaTeX, `\cifra{nombre}`. Un nombre que no existe es un error.
- Los textos y las conclusiones se escriben a mano.
- Un test local compara `docs/cifras.json` con gold y falla si difieren. En CI, sin datos, se omite.
- Las figuras de impresión se dibujan con matplotlib sobre blanco; la web sigue con Plotly.
- El PDF se compila en un contenedor Debian con TeX Live (`make informe`) y se versiona en `docs/informe.pdf`. `make informe` guarda la huella
  de sus fuentes y un test falla si cambiaron sin recompilar. CI lo compila para detectar errores, sin publicarlo.

## Alternativas consideradas
- **Copiar las cifras a mano:** se desactualizan sin que nadie lo note.
- **Generar también los textos:** `reports/` ya lo hace. Una conclusión necesita criterio.
- **Reemplazar al construir el sitio (`mkdocs-macros-plugin` o un hook):** GitHub mostraría `{{ nombre }}` en vez del número.
- **Figuras de Plotly con kaleido:** necesita un navegador y salen con el fondo oscuro de la web.
- **Etapa de DVC:** sus salidas van al caché, y estas deben ir en git.

## Consecuencias (positivas / negativas)
- (+) Cambiar un supuesto actualiza todas las cifras con un comando, y olvidarlo hace fallar `make check`.
- (−) El test avisa que la cifra cambió, no que la frase dejó de ser cierta: hay que releer los textos que la citan.
- (−) Ningún test compara las figuras con gold: se rehacen junto con las cifras en `make cifras`.
- (−) El PDF y las figuras son binarios en git; cambian solo si cambia su contenido.
- (−) La imagen de LaTeX ocupa cerca de 1 GB. Solo hace falta para recompilar el informe.

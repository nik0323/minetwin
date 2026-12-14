# ADR-017: MkDocs Material + mkdocstrings y un informe técnico en LaTeX
Fecha: 2026-12-13   Estado: aceptado

## Contexto
Hay dos públicos: quien navega el proyecto (plan, ADRs, metodología, referencia de código) y quien
evalúa el trabajo técnico (memoria de cálculo) (PLAN §3.2, Fase 11).

## Decisión
- MkDocs con el tema Material, `mkdocs.yml` en la raíz y `docs_dir: docs`; mkdocstrings
  (handler Python) genera la referencia desde los docstrings Google de `src/minetwin/`.
  Se construye con `strict: true` en CI y se sirve con `make docs`.
- Informe técnico en LaTeX en `docs/latex/`, estilo memoria de cálculo.

## Alternativas consideradas
- **Zensical** (sucesor de Material, del mismo equipo, compatible con `mkdocs.yml`): descartado por
  ahora por estar en versión 0.x (0.1.6 al 2026-12-13).
- **Sphinx:** más potente para referencias cruzadas, pero reStructuredText y configuración más
  pesada; el resto de la documentación ya está en Markdown.

## Consecuencias (positivas / negativas)
- (+) Documentación en Markdown junto al código, con referencia generada que no se desactualiza.
- (−) Material for MkDocs llega al fin de vida el 2027-05-05 (aviso del propio paquete 9.8.2):
  antes de esa fecha hay que migrar a Zensical y registrar la migración en un ADR que reemplace a este.

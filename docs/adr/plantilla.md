# Plantilla de ADR

Cada decisión de arquitectura nueva se registra como `docs/adr/NNN-titulo.md` (PLAN §11), con
numeración correlativa, y se agrega al índice (`docs/adr/index.md`) y al `nav` de `mkdocs.yml`.
`tests/unit/test_docs.py` verifica el formato.

```markdown
# ADR-NNN: <título>
Fecha: YYYY-MM-DD   Estado: propuesto | aceptado | reemplazado por ADR-XXX

## Contexto
## Decisión
## Alternativas consideradas
## Consecuencias (positivas / negativas)
```

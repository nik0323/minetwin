# CLAUDE.md — minetwin

Plataforma de data science minera (proyecto aurífero Au-Ag-As). El plan completo está en `docs/PLAN_MAESTRO.md`.

## Al iniciar cada sesión
1. Lee `docs/estado.md`: indica la fase y la tarea activas y los pendientes.
2. Del plan, lee **solo** la sección de la fase activa (§10) y las secciones que esa tarea cite. No leas el plan completo.
3. Trabaja solo en la tarea activa. Al cerrarla, actualiza `docs/estado.md`.

## Reglas de trabajo
- Idioma: documentación y comentarios en español; identificadores de código en inglés.
- La lógica vive en `src/minetwin/`. Notebooks, Dagster, API y web solo importan y orquestan.
- TDD: escribe el test antes de la implementación. `make check` (ruff + mypy + pytest) debe pasar antes de cerrar una tarea.
- Funciones puras siempre que se pueda; tipado estático completo en `src/`; docstrings con unidades de cada argumento.
- Nada de pseudocódigo ni `# TODO` en lógica crítica.
- Todo parámetro no derivado de datos reales va en `configs/*.yaml` y se marca `[SUPUESTO: justificación]`.
- Unidades: m, msnm, g/t, ppm, ppb, t/m³, t, oz troy, USD. Dip negativo = hacia abajo. Azimut 0–360° horario desde el N.
- Nunca modificar `data/00_raw/`. Nunca commitear nada de `data/`.
- Datos espaciales: prohibida la validación cruzada aleatoria; usar GroupKFold por sondaje o bloques espaciales.
- Toda decisión de arquitectura nueva → ADR en `docs/adr/`.
- Commits convencionales (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`), pequeños y atómicos.
- La UI debe mostrar: "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235".

## Comandos
- `make up` / `make down`: levantar o bajar el stack docker
- `make check`: lint + tipos + tests
- `make pipeline`: materializar todos los assets Dagster
- `make docs`: servir MkDocs
- `make anonymize`: generar `data/public/`

## Datos
La auditoría del dataset (resumen, inventario, reglas de calidad Q1–Q15 y pendientes) está en `data/auditoria_dataset.md` (no versionado). Léela cuando la tarea toque los datos.

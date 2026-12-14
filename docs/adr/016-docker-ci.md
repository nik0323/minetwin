# ADR-016: docker compose y GitHub Actions para entorno y CI
Fecha: 2026-12-13   Estado: aceptado

## Contexto
`make up` debe levantar el stack de forma reproducible y cada cambio debe verificarse
automáticamente (PLAN §3.2, §9.4).

## Decisión
- docker compose con los servicios db, mlflow y dagster (ya en ADR-001), más api y web en sus fases.
- GitHub Actions: ruff → mypy → tests unitarios y de propiedades → integración sobre fixture →
  `dbt build` en fixture → build y prueba de humo del stack docker. Badge en el README;
  un tag de release dispara build de imágenes y deploy de la demo.

## Alternativas consideradas
- **Instalación manual de servicios:** no reproducible.
- **Otros CI (GitLab CI, CircleCI):** el repo vive en GitHub.

## Consecuencias (positivas / negativas)
- (+) Mismo stack en local y CI; los errores se detectan en el PR.
- (−) El job de docker tarda ~3 min por PR.

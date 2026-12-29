# ADR-018: Despliegue de la demo en servicios gratuitos o de bajo costo
Fecha: 2026-12-13   Estado: aceptado

## Contexto
La demo pública debe estar en línea con costo cercano a cero. Solo puede usar `data/public/`
(anonimizado) mientras no haya permiso de publicación (PLAN §3.4, Fase 8).

## Decisión
API y frontend en Render, Fly.io o Hugging Face Spaces (front), con PostgreSQL gestionado (Neon o
Supabase). Un tag de release dispara el deploy (ADR-016). La elección concreta de proveedor se
registrará en la Fase 8.

## Actualización (2026-12-29)
El proveedor y la forma de publicar quedaron en el ADR-051. Se usan los datos reales: hay permiso para publicarlos.

## Alternativas consideradas
- **AWS completo (ECS/RDS):** más representativo de producción, pero con costo fijo mensual.

## Consecuencias (positivas / negativas)
- (+) Demo accesible sin costo fijo.
- (−) Límites de los planes gratuitos (suspensión por inactividad, poca RAM): el modelo de bloques
  servido debe ser liviano.
- (−) La demo depende de que `data/public/` exista antes de publicar.

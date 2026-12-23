# ADR-033: Los sondajes con coordenadas sospechosas no entran a la estimación
Fecha: 2026-12-23   Estado: aceptado

## Contexto
La regla Q12 marca 17 sondajes cuyos collares están a pasos perfectamente iguales: no parecen medidos en
terreno. La auditoría propuso excluirlos de la estimación por defecto. Quedaron marcados en silver
(ADR-020), pero ninguna tarea posterior usó la marca: entraban a los sólidos, compósitos, kriging,
simulación, recursos, rajo y plan. Se encontró en la 7.1 y el usuario decidió excluirlos.

## Decisión
- Gold `intervals_merged` conserva todos los tramos y agrega `for_estimation`. Se calcula en un solo
  lugar, con `suspect_collars.exclude_from_estimation` de `configs/silver.yaml`.
- Usan solo los tramos aptos, con `estimation_intervals`: EDA y topes, contactos, sólidos, compósitos y
  contraste. Lo demás (variografía, kriging, simulación, recursos, rajo, plan y los casos de ML de ley y
  dominio) los hereda de los compósitos.
- El terreno del rajo tampoco usa sus collares ni sus muestras: la cota también es artificial.
- Siguen a la vista donde la posición no importa: visor, `drillhole_summary`, estadísticas de dbt,
  reporte de calidad y búsqueda de ensayos raros.
- Una tabla anterior a la columna da error y pide volver a correr el pipeline.

## Alternativas consideradas
- **Mandarlos a cuarentena en silver:** se perderían su logueo y sus ensayos, que son válidos.
- **Filtrar en cada módulo con `coord_quality`:** la misma decisión repetida en seis lugares.
- **Usarlos solo donde la posición no cuenta (topes, contactos):** más datos, pero topes y compósitos
  saldrían de poblaciones distintas.

## Consecuencias (positivas / negativas)
- (+) Ninguna onza depende de una posición inventada. Se revierte con un parámetro.
- (−) Los recursos inferidos bajan de 5 436 a 4 631 koz (P50), el rajo de 2 976 a 2 329 koz y el VAN
  base de 825 a 568 MUSD. Si los collares se volvieran a medir, parte podría recuperarse.
- (−) CL (clásticos) queda sin variograma: el 85 % de sus metros estaba en estos sondajes. Sus bloques
  no se estiman.
- (−) 08QD-570 podría ser real: es el punto de partida de la serie. Se excluye igual.

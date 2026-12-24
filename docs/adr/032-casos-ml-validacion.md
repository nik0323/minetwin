# ADR-032: Casos de ML: comparación con kriging, fuga e intervalos
Fecha: 2026-12-23   Estado: aceptado

## Contexto
El ADR-012 prohíbe la validación cruzada aleatoria. PLAN §6 M9 pide, además, mostrar cuánto infla las
métricas y comparar el ML con el kriging.

## Decisión
- La validación aleatoria se permite solo como medida de la fuga, nunca para elegir ni informar un
  modelo. Se publica junto a la espacial.
- El kriging se valida con los mismos grupos que el ML (`cross_validate` de la 4.3 recibe los grupos).
- Los grupos espaciales se anidan y nunca parten un sondaje. La cifra oficial es la de bloques.
- SHAP se calcula con `pred_contrib` de LightGBM; no se agrega la librería `shap`.
- La ley se valida con 5 repartos distintos de los grupos y se publica la media y el rango: con unos
  50 bloques, el resultado depende de cuáles quedan juntos.
- El kriging no alcanza los compósitos más lejanos. La tabla compara solo los que todos estiman y el
  efecto de la posición se mide además sobre todos (`TODOS`).
- El rango P10–P90 se corrige con el método conforme, por dominio, sobre predicciones fuera de grupo.
- Los bloques son vecinos, sin franja de separación. Por eso se informa la distancia mediana al dato
  más cercano y se mide aparte lo que queda a más de un bloque (`LEJOS`; lo reemplaza la franja del ADR-040).
- La lista de ensayos raros junta los primeros de Isolation Forest y de la regla de mayor diferencia:
  el primero encuentra pocos errores de unidad de Au y la segunda, casi todos.
- El modelo de recuperación sobre datos sintéticos (PLAN §6 M7) no entra en la 7.1: sin ensayos
  metalúrgicos solo aprendería la curva supuesta en la 6.1. Queda pendiente en `docs/estado.md`.
- LightGBM corre en modo determinista, con semilla derivada de `configs/project.yaml`.

## Alternativas consideradas
- **Comparar con la validación cruzada de la 4.3 (un sondaje a la vez):** el kriging tendría más datos
  que el ML.
- **Librería `shap`:** mismo resultado para árboles y una dependencia más.
- **Regresión sobre el logaritmo:** mejor en rangos, pero subestima la media entre un 34 % y un 39 %.

## Consecuencias (positivas / negativas)
- (+) Una sola tabla responde cuánto se pierde al alejarse de los datos.
- (−) El objetivo gamma no elimina el sesgo: el ML subestima la media (cifra en `reports/ml.md`).
- (−) Las imágenes de Docker necesitan `libgomp1`, que LightGBM usa y `python:3.12-slim` no trae.
- (−) El variograma y el tope de leyes se ajustaron con todos los datos, igual que en la 4.3.

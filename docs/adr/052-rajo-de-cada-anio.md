# ADR-052: El rajo de cada año se guarda en el plan y la web lo anima
Fecha: 2026-12-30   Estado: aceptado

## Contexto
La página del rajo explicaba el plan con tablas y curvas. Una animación lo cuenta mejor, pero gold solo tenía el rajo final y la fase de cada
columna. El plan dice qué fracción de cada banco sale cada año, no qué parte.

## Decisión
- **El plan guarda el fondo del rajo al final de cada año** (`plan_surface_years`), solo del escenario que usa la web.
- **Un banco a medio sacar baja parejo, en la proporción que ya salió.** Con los datos reales, el volumen acumulado que se ve salir sigue a la roca
  del plan con menos de 0.4 puntos de diferencia cada año, y el último año es el rajo final.
- **La API lo entrega como una capa más de la escena** (`pit_years`, ADR-045) y el navegador interpola entre un año y otro.
- **Los bloques con oro van en dorado en esta vista**: con la escala de los sondajes se confundían con las paredes del rajo.

## Alternativas consideradas
- **Ir de las fases al rajo final sin calcular los años:** más simple, pero la animación no calzaría con la plata ni la roca que muestra al lado.
- **Sacar cada banco por partes, de un lado a otro:** más realista a la vista, pero ese orden no lo calcula el plan: sería inventado.
- **Un video:** no se puede girar ni detener, y habría que rehacerlo con cada recálculo.

## Consecuencias (positivas / negativas)
- (+) Todos los años pesan 72 kB comprimidos.
- (−) Dentro de un año, el avance parejo es una interpolación.
- (−) La base publicada debe cargarse antes que la API nueva: sin la tabla, la escena no se arma.

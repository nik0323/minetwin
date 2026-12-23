# ADR-030: Plan minero por búsqueda entre fases y simulación anual
Fecha: 2026-12-22   Estado: aceptado

## Contexto
La tarea 6.3 necesita un programa anual para descontar flujos. Hay que resolverlo muchas veces: cuatro
escenarios, 21 rajos anidados y 12 casos de sensibilidad. El resultado debe respetar el talud y las
capacidades de mina y planta.

## Decisión
Se describe un plan con pocas decisiones: rajo final, número de fases (rajos anidados que las
cierran), desfase entre fases en bancos, si se adelanta estéril con la planta llena y margen mínimo
para ir a planta. `src/minetwin/economics/schedule.py` simula año a año cada combinación por
prioridad, en numba, y `plan_io.py` se queda con la de mayor VAN.

Una fase solo toca el banco `b` cuando todas las anteriores terminaron los bancos de más arriba. Como
los rajos son anidados, eso basta para respetar el talud.

## Alternativas consideradas
- **Programación lineal por banco y fase:** da el óptimo de un problema relajado que permite sacar una
  fracción de todos los bancos a la vez, incluido el fondo. Sobrestima el VAN.
- **Programación entera:** exacta, pero demasiado lenta para repetirla en escenarios y sensibilidad, y
  suma un solver como dependencia.
- **Solo mejor y peor caso (fase por fase y banco a banco):** es la práctica usual para elegir el rajo
  final, pero ninguno es un plan operable. Se conservan como referencia.

## Consecuencias (positivas / negativas)
- (+) Transparente, sin dependencias nuevas, y unos veinte segundos por escenario con datos reales.
- (+) Cada plan probado es factible, así que su VAN nunca está inflado por relajar restricciones.
- (−) Es el mejor de los planes probados, no un óptimo demostrado.
- (−) Sin acopios: el mineral bajo el margen mínimo se pierde.

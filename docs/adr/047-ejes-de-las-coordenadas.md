# ADR-047: El este y el norte de los collares vienen cruzados
Fecha: 2026-12-26   Estado: aceptado

## Contexto
La tabla de collares rotula `eastwest` una columna de 6.71 millones y `northsouth` una de 2.53 millones. La auditoría lo anotó
como dudoso (Q13) y el proyecto respetó las etiquetas. Si están cruzadas no cambia solo el rótulo: la boca de cada sondaje queda en
su lugar, en espejo, pero el rumbo se mide desde el norte verdadero, así que **el sondaje apunta hacia otro lado** respecto de sus vecinos.

## Cómo se comprobó
Con la orientación correcta, dos sondajes distintos que pasan a menos de 12 m deben encontrar más seguido la misma roca y leyes
parecidas. Se probaron 16 orientaciones: ocho giros de 45°, con y sin espejo. Cada par de sondajes pesa igual. La diferencia es de
rangos, de 0 a 1; menor es más parecido.

| Orientación | Misma roca | Au | As | Zn |
|---|---:|---:|---:|---:|
| **Ejes corregidos** | **0.698** | **0.196** | **0.171** | **0.190** |
| Las otras 15, rango | 0.673 a 0.697 | 0.204 a 0.211 | 0.181 a 0.193 | 0.199 a 0.215 |
| La que usaba el proyecto | 0.690 | 0.211 | 0.188 | 0.202 |

Los ejes corregidos ganan en las cuatro medidas. En oro, la orientación anterior era la peor de las 16. En una segunda prueba con giros de 10°,
el mejor calce de Au, As y Zn cae en 0°. Se repite con `python -m minetwin.drillholes.axis_check`.

## Decisión
`configs/silver.yaml` toma `northsouth_decimal` como este y `eastwest_decimal` como norte. Se recalculó todo el pipeline.

## Alternativas consideradas
- **Seguir con las etiquetas y advertirlo:** la advertencia no arregla trazas, sólidos, recursos ni rajo.
- **Girar los rumbos en vez de cambiar los ejes:** da los mismos resultados en espejo, pero deja rotulado como este un valor que no lo es.

## Consecuencias (positivas / negativas)
- (+) **El modelo predice mejor lo que no vio.** Al esconder una plataforma entera, la parte del error que el kriging evita frente a la media
  pasa de −3 a 15 % en BX y de −11 a 7 % en MB. Es una comprobación aparte: no se usó para elegir los ejes.
- (+) Menos oro, pero mejor puesto para el rajo:

| | Antes | Corregido |
|---|---:|---:|
| Oro clasificado sobre 0.5 g/t (P50) | 4 646 koz | 3 344 koz |
| Medido + Indicado | 0 Mt | 2.7 Mt |
| Mineral del plan | 38.3 Mt | 33.4 Mt |
| Estéril por tonelada de mineral | 11.0 | 5.3 |
| VAN | 287 MUSD | 262 MUSD |
| TIR | 9.0 % | 11.3 % |
| Probabilidad de VAN negativo | 48 % | 42 % |

- (−) Los resultados de todas las tareas anteriores a esta fecha quedan reemplazados; las cifras de `docs/estado.md` son las de su momento.
- (−) En BX el kriging da 25 % más que el vecino más cercano (P5 a P95: 11 a 44 %), y el 60 % de esa diferencia sale de una zona rica
  cerca de la cota 2 010, que tiene el 8 % de los bloques. Queda pendiente revisarla.

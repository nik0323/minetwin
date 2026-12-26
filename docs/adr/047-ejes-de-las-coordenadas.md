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

**La evidencia fuerte es la del oro y el arsénico.** Se mantiene con radios de 8 a 30 m y comparando solo plataformas distintas. Para descartar la
casualidad se giró cada plataforma al azar 300 veces: ninguna igualó a la orientación corregida en Au ni en As (0.3 %); en Zn lo hizo el 4 % y en roca el
25 %. El zinc apoya, y **la roca no distingue**: su ventaja en la tabla es mínima y cambia con el radio.

Hay pocos pares independientes: de 1 254, solo 108 son de bocas a más de 15 m. Por eso el azar se probó por plataforma y no por sondaje.
Se repite con `python -m minetwin.drillholes.axis_check --draws 300`.

La tarea 6.2 había concluido que "la coincidencia entre sondajes vecinos no distingue una opción de otra". No quedó escrito cómo se midió. Esta prueba compara
rangos de ley en vez de solo roca, da el mismo peso a cada par de sondajes y deja fuera los de coordenadas sospechosas.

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

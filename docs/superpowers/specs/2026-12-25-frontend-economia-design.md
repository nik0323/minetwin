# 9.1 — Frontend nuevo y simulador económico (diseño)
Fecha: 2026-12-25. Decisiones y alternativas: ADR-044.

## Por qué
La web en Streamlit cumple como primera versión, pero cuesta explicarla a quien no es del rubro. El usuario
pidió algo más profesional y, sobre todo, **fácil de entender y de explicar**; y para la economía, un panel
interactivo y muy visual, con la estructura de matiasbertuzzi.com.ar (caso, diseño, resultado, hallazgos
explicados que cambian con cada ajuste). Aprobó el estilo del prototipo el 2026-12-25.

[SUPUESTO: el primer lector no es especialista, porque el usuario habló de "las demás personas".]

## Etapas de la Fase 9
| Etapa | Qué entrega |
|---|---|
| **9.1** | Base de `frontend/` (estilo, navegación, etiquetas de fuente) y **simulador económico** |
| 9.2 | Portada: recorrido del yacimiento en 3D, con grilla, coordenadas y rajo |
| 9.3 | Variografía: elipsoides, mapas horizontales y verticales |
| 9.4 | Exploración de datos, bloques y validación |
| 9.5 | Recursos, planta, machine learning y metodología; retiro de la web en Streamlit |

Cada etapa se puede mostrar sola. La web en Streamlit sigue funcionando, sin cambios, hasta la 9.5.
Publicar (8.3) sigue en pausa hasta que el usuario lo pida.

## Qué muestra el simulador (`/economia`)
1. **La respuesta**: "Con estos supuestos, el proyecto gana 287 millones de dólares", o pierde, o no hay
   mineral que pague la planta. Al lado, la diferencia con el caso base.
2. **Las palancas**: precio del oro, oro recuperado, costos, inversión, tasa de descuento y tamaño de la
   planta. Cada una con su valor, su caso base y su fuente. Hay casos armados ("Oro a precio de hoy",
   "Costos 20 % más altos") y un botón para volver al caso base.
3. **De qué se compone el resultado**: cascada de ventas a ganancia, en dólares de hoy.
4. **Cuándo entra y sale el dinero**: flujo de cada año y acumulado.
5. **Qué pesa más**: cuánto cambia el resultado base si cada palanca se mueve 10 % a favor y en contra.
6. **Qué mirar**: hallazgos en palabras simples, con nivel (bien, atención, problema), según reglas sobre el
   resultado: TIR contra la tasa, años para recuperar la inversión, vida de la mina, rajo más grande.
7. **De dónde sale cada valor**: tabla con valor, tipo (dato, calculado, con referencia, sin fuente), documento
   y enlace.

El aviso "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235" va en todas las
páginas. El caso queda en la dirección, para compartirlo.

## Piezas
| Módulo | Qué cambia |
|---|---|
| `minetwin.economics.plan` | El flujo de cada plan se calcula compilado; `PlanCase` suma `metal_factor` |
| `minetwin.serving.cases` | El resultado suma la cascada y las partidas de cada año; se prepara al arrancar |
| `configs/sources.yaml` | Fuente de cada supuesto. No repite el valor: apunta a su clave |
| `minetwin.serving.assumptions` | Junta valor vigente, rango y fuente |
| `api.data` | `GET /economics/assumptions` |
| `frontend/` | Next.js y TypeScript. Llama a la API a través de su propio servidor (`/api/...`) |

## Decisiones
- **El cálculo sigue en Python.** Copiarlo a TypeScript daría respuesta inmediata, pero serían dos versiones
  de los impuestos y del plan. En su lugar se acelera el que hay.
- **`metal_factor`** multiplica el oro que se vende. Reúne la ley y la recuperación, que en el margen entran
  como un producto: moverlas por separado daría lo mismo. [SUPUESTO: rango 0.7 a 1.15.]
- El resultado anterior queda en pantalla, atenuado, mientras llega el nuevo.
- Las fuentes se nombran y se enlazan. Los logos quedan fuera mientras no se revise si sus dueños lo permiten.

## Pruebas
- El cálculo compilado contra 15 casos guardados antes del cambio: mismos planes, mismo VAN.
- La cascada suma el VAN. Todas las claves de `sources.yaml` existen en la configuración.
- `frontend/`: tipos, pruebas de las reglas de hallazgos y de los formatos, compilación; en la CI.
- Capturas en escritorio y celular contra la API real.

## Fuera de alcance
Reoptimizar los rajos con cada caso, repetir la simulación de riesgo con cada caso y publicar.

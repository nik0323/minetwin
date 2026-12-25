# Metodología

Cómo se calculó cada resultado, por qué así y cuánto confiar en él. El [informe técnico](../informe.pdf) (PDF) cuenta lo
mismo como memoria de cálculo, con todas las tablas.

!!! warning "Aviso"
    Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235.

| Página | Responde | Resultado principal |
|---|---|---|
| [Datos y calidad](datos.md) | ¿Con qué se trabaja y qué se descartó? | {{ datos.sondajes }} sondajes, {{ datos.metros }} m |
| [Estimación](estimacion.md) | ¿Qué ley tiene cada bloque? | Kriging por dominio, débil lejos de los sondajes |
| [Incertidumbre y recursos](recursos.md) | ¿Cuánto oro hay y con qué rango? | {{ recursos.TOTAL.koz_p50 }} koz, todo Inferido |
| [Economía](economia.md) | ¿Vale la pena extraerlo? | VAN {{ plan.sgs.van }} MUSD; {{ plan.sgs.negativo }} % de probabilidad de perder |
| [Aprendizaje automático](ml.md) | ¿Se puede predecir el oro desde otros elementos? | R² {{ ml.ml.bloque }} en zonas que no vio |
| [Planta](planta.md) | ¿Se puede anticipar la sílice del concentrado? | R² {{ planta.principal }}; los sensores no ayudan |
| [Supuestos y límites](limites.md) | ¿Qué no se puede concluir? | Lo que falta medir |

Las cifras de estas páginas salen de las tablas del proyecto al construir el sitio
([ADR-042](../adr/042-cifras-de-la-documentacion.md)). Los supuestos llevan la marca `[SUPUESTO]` y su justificación en
`configs/`.

# Metodología

Cómo se calculó cada resultado, por qué así y cuánto confiar en él. El [informe técnico](../informe.pdf) (PDF) cuenta lo
mismo como memoria de cálculo, con todas las tablas.

> **Aviso.** Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235.

| Página | Responde | Resultado principal |
|---|---|---|
| [Datos y calidad](datos.md) | ¿Con qué se trabaja y qué se descartó? | <!-- cifra:datos.sondajes -->264<!-- /cifra --> sondajes, <!-- cifra:datos.metros -->68 321<!-- /cifra --> m |
| [Estimación](estimacion.md) | ¿Qué ley tiene cada bloque? | Kriging por dominio, débil lejos de los sondajes |
| [Incertidumbre y recursos](recursos.md) | ¿Cuánto oro hay y con qué rango? | <!-- cifra:recursos.TOTAL.koz_p50 -->3 171<!-- /cifra --> koz, casi todo Inferido |
| [Economía](economia.md) | ¿Vale la pena extraerlo? | VAN <!-- cifra:plan.sgs.van -->262<!-- /cifra --> MUSD; <!-- cifra:plan.sgs.negativo -->42<!-- /cifra --> % de probabilidad de que sea negativo |
| [Aprendizaje automático](ml.md) | ¿Se puede predecir el oro desde otros elementos? | R² <!-- cifra:ml.ml.bloque -->0.60<!-- /cifra --> en zonas que no vio |
| [Planta](planta.md) | ¿Se puede anticipar la sílice del concentrado? | R² <!-- cifra:planta.principal -->0.43<!-- /cifra -->; los sensores no ayudan |
| [Molienda](molienda.md) | ¿Conviene moler más fino? | Con el molino a tope, no: <!-- cifra:molienda.oro -->5.9<!-- /cifra --> % menos oro por hora |
| [Supuestos y límites](limites.md) | ¿Qué no se puede concluir? | Lo que falta medir |

Las cifras de estas páginas salen de las tablas del proyecto con `make cifras`
([ADR-042](../adr/042-cifras-de-la-documentacion.md)). Los supuestos llevan la marca `[SUPUESTO]` y su justificación en
`configs/`.

## Palabras que se repiten

- **Ley:** oro por tonelada de roca (g/t). **Ley de corte:** la mínima que se cuenta. **koz:** miles de onzas troy. **Mt:** millones de
  toneladas.
- **Dominio:** roca con leyes parecidas, que se estima por separado. **Compósito:** promedio de las muestras en tramos de 2 m.
- **Plataforma:** grupo de sondajes que parten casi del mismo lugar (a 15 m o menos).
- **P10, P50 y P90:** el 10, 50 y 90 % de los casos queda por debajo. El P50 es la mediana.
- **R²:** parte de la variación que un modelo explica; 1 es perfecto y 0 equivale a dar siempre la media.
- **VAN:** suma de los flujos de dinero, descontados al <!-- cifra:supuesto.descuento -->5<!-- /cifra --> % anual. Un VAN negativo no siempre es perder plata: es rendir menos que
  ese <!-- cifra:supuesto.descuento -->5<!-- /cifra --> %. **TIR:** la tasa que rinde el proyecto.

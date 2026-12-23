# Diseño corto: tarea 6.4, precios de metales como asset programado

Fecha: 2026-12-23. Tarea 6.4 del PLAN §10 (Fase 6), §6 M8. Sin ronda de preguntas: decisiones mías,
`[SUPUESTO]` donde corresponde. Arquitectura en el ADR-031.

## Intención
Que el precio del oro se actualice solo, con una segunda fuente que lo confirme, y que se note cuando
el precio base del proyecto queda lejos del mercado.

**No-objetivos:** precios diarios, pronósticos, precios reales (deflactados) y el panel ejecutivo.
**Anti-objetivo:** que una descarga cambie el VAN sin que nadie lo decida.

## Fuentes probadas (2026-12-23)
| Fuente | Resultado | Uso |
|---|---|---|
| Banco Mundial, Pink Sheet | Mensual desde 1960, sin credenciales. La dirección del archivo cambia, pero su página siempre enlaza la vigente | Serie principal |
| Cochilco, histórico de precios | Mensual de 1978 a 2024-12, sin credenciales | Contraste |
| Banco Central de Chile (API BDE) | Exige cuenta y token personales; no se verificó el código de la serie del oro | No se usa |
| LBMA | Responde 403 a un cliente automático y pide licencia de IBA | No se usa |

Hasta mayo de 2025 ambas series son fijaciones de Londres (de la tarde y de la mañana); desde junio
el Banco Mundial publica el precio spot. El contraste detecta errores de copia, de unidades o de
lectura, no un error de origen.

## Decisiones
- **Descarga y lectura separadas.** `price_files` usa la red; `gold_price_monthly` y las demás tablas
  leen `data/external/`, verificado con SHA-256. El job `pipeline` y la CI siguen sin usar la red.
- **Job `precios`**, el día 5 de cada mes a las 12:00 de Santiago `[SUPUESTO: el Pink Sheet sale los
  primeros días hábiles]`. También `make prices`.
- **La dirección se busca en la página de la fuente**, no se fija en el YAML.
- **Nada bueno se pisa con algo malo.** El archivo nuevo se valida antes de cambiar el registro. Se
  rechaza si no se puede leer, si repite meses, si no alcanza para los promedios, si termina antes que
  el actual o si pierde precios ya registrados (esto último, a pedido de la revisión independiente).
  Se informa cuántos meses ya publicados cambiaron.
- **Si falla el contraste, la serie principal se actualiza igual** y queda un aviso, siempre que haya
  una copia registrada de Cochilco. Si falla la principal, falla el asset (con reintentos).
- **El precio base no se toca solo.** Sigue en `configs/economics.yaml`. Tres checks que avisan sin
  bloquear: serie al día, contraste con Cochilco y precio base cerca del promedio de 5 años.
- **El plan minero no se recalcula en el job.** Usa la serie para la volatilidad; Dagster lo marca
  desactualizado y se rehace con `make plan` cuando se decida.
- Los precios salen de la 2.5: `contrast` deja de leer el Pink Sheet y de escribir su tabla.

## Salidas
- `configs/prices.yaml`; `minetwin.economics.prices` (puro) y `prices_io`.
- Gold `gold_price_monthly` (mismo esquema), `price_summary`, `price_crosscheck` y `price_sources`;
  `reports/precios.md`; `make prices`.
- Web: página **"Precio del oro"**: serie con el precio base, promedios frente al rango de la
  sensibilidad, y diferencia con Cochilco.

## Validación
- Tests sin red con una página y planillas sintéticas: enlace que cambia, HTML en vez de planilla,
  archivo más viejo, historia perdida, meses repetidos, descarga interrumpida, contraste caído.
- Con los datos reales: diferencia con Cochilco en los últimos 20 años bajo la tolerancia.

# ADR-031: Precios como asset programado, con la descarga fuera del job pipeline
Fecha: 2026-12-23   Estado: aceptado

## Contexto
El ADR-025 dejó las descargas fuera de Dagster para que el pipeline y la CI no dependan de la red. La
tarea 6.4 pide la ingesta de precios como asset programado, y el Pink Sheet publica un archivo nuevo
cada mes, en una dirección que cambia. El PLAN nombra tres fuentes: Banco Central, Cochilco y LBMA.

## Decisión
- Un asset nuevo, `price_files`, es el único que usa la red. Busca el enlace vigente en la página de
  cada fuente, valida el archivo y solo entonces cambia el registro de `data/external/`. Cada versión queda en su
  propio archivo, con parte del SHA-256 en el nombre.
- `price_files` queda fuera del job `pipeline`. El job `precios` lo corre junto con las tablas de
  precios, con una programación mensual activa por defecto en `orchestration/definitions.py`.
- Serie principal: Pink Sheet del Banco Mundial. Contraste: planillas históricas de Cochilco.
- El precio base sigue en `configs/economics.yaml`. La ingesta avisa si se aleja del promedio, pero no
  lo cambia ni recalcula el plan.
- El resto de las fuentes externas (USGS) sigue como dice el ADR-025.

## Alternativas consideradas
- **LBMA directo:** exige licencia de IBA y rechaza clientes automáticos.
- **API del Banco Central de Chile:** pide cuenta y token personales. Serviría para tener precios
  diarios; hoy ningún cálculo los usa.
- **Descargar dentro de `gold_price_monthly`:** cada corrida del pipeline usaría la red y podría traer
  otra versión.
- **Actualizar el precio base con el promedio vigente:** el VAN cambiaría cada mes sin una decisión.

## Consecuencias (positivas / negativas)
- (+) Precio al día sin pasos manuales, y una planilla dañada no reemplaza a la buena.
- (+) Pipeline y CI siguen sin red.
- (−) La programación solo corre con el stack levantado (`make up`); si estuvo abajo, Dagster lanza al
  volver la corrida pendiente más reciente.
- (−) Las dos fuentes salen del mercado de Londres: no son mediciones independientes.
- (−) Desde junio de 2025 el Banco Mundial publica precio spot en vez de la fijación de la tarde.
- (−) Cochilco llega hasta 2024-12: los meses posteriores no tienen contraste.

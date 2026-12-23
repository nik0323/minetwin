# ADR-025: Fuentes públicas externas en data/external, descargadas fuera del pipeline y con registro SHA-256
Fecha: 2026-12-17   Estado: aceptado

## Contexto
La tarea 2.5 contrasta el proyecto con fuentes públicas: modelos ley-tonelaje del USGS (OFR 2014-1074,
Bulletin 1930) y precios mensuales del Banco Mundial (Pink Sheet). Son archivos de terceros que
cambian sin aviso (el Pink Sheet se actualiza cada mes) y que no se pueden commitear (`data/` fuera de
git). Hace falta saber exactamente qué versión usó cada reporte. Una de las fuentes (Bulletin 1930)
solo existe en PDF.

## Decisión
- Las fuentes se declaran en `configs/contrast.yaml` (nombre, URL, archivo, cita) y se descargan con
  `make external` (`minetwin.io.external`) a `data/external/` (`paths.external`).
- `data/external/external_manifest.json` registra URL, archivo, SHA-256 y fecha de descarga. Un
  archivo que ya calza no se vuelve a descargar.
- Quien lee una fuente llama a `require_external`, que falla si la fuente falta o si su SHA-256 no
  calza. El reporte publica la cita, la fecha y el SHA-256 de cada fuente.
- La descarga **no** es un asset de Dagster: el pipeline y la CI no dependen de la red. Los assets
  que usan fuentes externas fallan con un mensaje que pide `make external`.
- Las tablas que solo existen en PDF se transcriben a mano a `configs/external/*.csv`, con la página
  de origen por fila; un test reproduce las medianas publicadas.

> **Desde la 6.4 (ADR-031):** los precios tienen su propia descarga, `make prices` o el job `precios`, y
> sus fuentes están en `configs/prices.yaml`. Lo demás sigue igual.

## Alternativas consideradas
- **Asset que descarga:** el pipeline fallaría sin red y cada corrida podría traer otra versión.
- **Commitear las fuentes:** `data/` no se versiona; además el Pink Sheet cambia cada mes.
- **Extraer la tabla del PDF con una librería:** dependencia nueva y frágil para 40 filas.

## Consecuencias (positivas / negativas)
- (+) Cada reporte dice qué versión de cada fuente usó; un archivo alterado se detecta.
- (+) Tests sin red (fixtures sintéticos) en la CI.
- (−) `make pipeline` necesita `make external` una vez antes.
- (−) Una actualización del Pink Sheet exige volver a descargar (borrar la entrada o el archivo).

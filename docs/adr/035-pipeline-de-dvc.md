# ADR-035: Pipeline de DVC generado y aislado del entorno
Fecha: 2026-12-23   Estado: aceptado

## Contexto
El ADR-009 eligió DVC para versionar `data/` y reproducir gold con `dvc repro`. Falta decidir qué declara
cada etapa, cómo se mantiene al día y dónde se instala DVC, que comparte librerías con Dagster.

## Decisión
- **25 etapas, de raw a gold y reportes**, una por paso del pipeline. Los datos crudos y las fuentes
  públicas son entradas (`raw.dvc`, `external.dvc`): ninguna etapa los escribe.
- **`dvc.yaml` se genera** (`make dvc-yaml`). Las entradas, salidas y parámetros están en
  `minetwin.io.dvc_pipeline`; los archivos de código salen de seguir los `import` de cada módulo.
- **Tests:** el archivo está al día; cada etapa corre sola en una carpeta que solo tiene lo que declara,
  y se anota qué parámetros lee; las dependencias entre etapas son las mismas que en Dagster.
- **Parámetros por clave** (`params`), y el archivo completo donde los datos sintéticos no recorren todas
  las ramas (SGS y ML): ahí el test no vería una clave olvidada.
- **La SGS se compila en cada proceso.** Numba no rehace la caché de una función si cambia otra que está
  en otro archivo: DVC repetía la etapa, pero con el kriging viejo. Un test lo prohíbe en todos los núcleos.
- **DVC corre con `uvx`**, con versión y fecha fijas. Instalado en el entorno bajaría `antlr4` de 4.13 a
  4.9, que también usa Dagster, y sumaría unos 40 paquetes.
- **La caché** queda en `.dvc/cache`, fuera de git y de las imágenes. En git solo hay huellas
  (`dvc.lock`). El remoto privado se configura en cada equipo (`.dvc/config.local`).

## Alternativas consideradas
- **`dvc.yaml` a mano:** con hasta 35 archivos de código por etapa, quedaría viejo al primer cambio.
- **Declarar `src/` completo:** cualquier cambio en la web o en ML repetiría la estimación.
- **Una sola etapa que llame a Dagster:** DVC no podría rehacer solo lo que cambió.
- **DVC en el grupo `dev`:** el choque con las dependencias de Dagster.

## Consecuencias (positivas / negativas)
- (+) `make repro` rehace solo lo afectado, y lo que ya se calculó una vez vuelve de la caché.
- (+) Un paso nuevo en Dagster sin su etapa, o al revés, hace fallar un test.
- (−) Las versiones de las librerías no se declaran: tras actualizar una que cambie los cálculos hay
  que usar `make dvc ARGS="repro -f"`.
- (−) Los pasos que se corren con `make` o Dagster no quedan en DVC hasta `make dvc ARGS="commit <etapa>"`.
  Sin etapa, `commit` da por vigentes todas las tablas, también las viejas.
- (−) DVC borra las salidas de una etapa antes de correrla: si falla, hay que recuperarlas con `checkout`.
- (−) `checkout` en un commit anterior a la 7.3 borra `data/00_raw` y `data/external`, porque ahí DVC no los
  conoce. Al recuperarlos pierden la marca de solo lectura; el manifiesto los sigue verificando.
- (−) `config.py` es entrada de las 25 etapas: tocarlo repite todo, aunque el cambio sea de la web.
- (−) Los `__init__.py` no se declaran: no deben llevar cálculos.
- (−) DVC corre las etapas de a una, y guarda una copia de cada versión de gold (unos 380 MB).
- (−) En Windows, la caché supera los 260 caracteres si el repo está en una ruta larga.

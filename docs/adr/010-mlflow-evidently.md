# ADR-010: MLflow para experimentos y Evidently para drift
Fecha: 2026-12-13   Estado: aceptado

## Contexto
Los módulos de ML (geometalurgia, planta, mantención) necesitan comparar corridas, registrar modelos
y monitorear deriva en el módulo planta (PLAN §6 M9–M11, §9.5).

## Decisión
- MLflow (tracking + model registry): cada corrida registra el YAML aplanado como parámetros,
  métricas y artefactos. Servidor local definido en ADR-001.
- Evidently para reportes HTML de drift del módulo planta, servidos en la web.

## Alternativas consideradas
- **Weights & Biases:** SaaS; datos fuera de la máquina.
- **Registro manual en CSV/JSON:** sin UI ni registry.

## Consecuencias (positivas / negativas)
- (+) Estándar de la industria, autoalojado y sin costo.
- (−) Un servicio más en el stack; las versiones del cliente y del servidor deben ser compatibles.

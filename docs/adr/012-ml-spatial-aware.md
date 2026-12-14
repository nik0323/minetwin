# ADR-012: scikit-learn y LightGBM con validación cruzada espacial
Fecha: 2026-12-13   Estado: aceptado

## Contexto
Los datos espaciales están autocorrelacionados: la validación cruzada aleatoria sobreestima el
desempeño (PLAN §6 M9, CLAUDE.md).

## Decisión
scikit-learn y LightGBM como base; PyTorch solo si un módulo lo justifica. Validación con
GroupKFold por sondaje o por bloques espaciales (`src/minetwin/ml/spatial_cv.py`); la validación
cruzada aleatoria está prohibida en datos espaciales.

## Alternativas consideradas
- **Deep learning por defecto:** pocos datos tabulares; más difícil de explicar y validar.
- **KFold aleatorio:** fuga de información espacial.

## Consecuencias (positivas / negativas)
- (+) Métricas honestas y modelos explicables.
- (−) Métricas más bajas que con validación aleatoria; hay que explicar por qué.

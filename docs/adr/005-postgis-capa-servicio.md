# ADR-005: PostgreSQL 16 + PostGIS como capa de servicio
Fecha: 2026-12-13   Estado: aceptado

## Contexto
La API y el frontend necesitan consultas espaciales (collars, trazas, compósitos, bancos del modelo
de bloques) concurrentes y con índices (PLAN §5.3, §8).

## Decisión
PostgreSQL 16 con PostGIS como capa de servicio: geometrías `POINTZ` y `LINESTRINGZ` con
índices GiST; modelo de bloques como tabla con índice B-tree en `(k, j, i)` y vistas por banco.
Se carga desde gold con el asset `load_postgis`. La instancia local se define en ADR-001.

## Alternativas consideradas
- **SQLite / SpatiaLite:** sin concurrencia real y menos usado en la industria.
- **Servir directo desde Parquet con DuckDB:** sirve para análisis, no para una API multiusuario.

## Consecuencias (positivas / negativas)
- (+) Estándar de la industria; consultas espaciales e índices maduros; despliegue gestionado barato.
- (−) Un servidor más que operar y un paso de carga gold → PostGIS que mantener.

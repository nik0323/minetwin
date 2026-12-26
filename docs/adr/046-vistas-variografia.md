# ADR-046: Las vistas de la variografía se calculan en el pipeline
Fecha: 2026-12-25   Estado: aceptado

## Contexto
La página nueva de variografía (9.3) deja girar el elipsoide y ver el parecido en tres cortes. El pipeline guardaba solo las
tres direcciones del ajuste y el mapa horizontal. Faltan el variograma en cada azimut y los mapas en planos verticales.
El dominio más grande tiene unos 20 millones de pares.

## Decisión
- **Un paso nuevo, `variography_views`**, con los mismos datos, parámetros y semilla que el ajuste. Guarda el variograma en los 12 azimuts
  que se probaron y el mapa en los planos verticales del eje mayor y del menor.
- **No toca el ajuste ni sus tablas**: el kriging y la simulación no dependen de este paso.
- **`GET /variography` entrega todo junto** por dominio, sin las clases y celdas con menos pares que el mínimo del ajuste.
- **El modelo se dibuja en el navegador** (una suma de esféricas); es la única fórmula repetida, y tiene su prueba.

## Alternativas consideradas
- **Calcular en la API al pedirlo:** cerca de medio minuto por visita y la misma respuesta siempre.
- **Agregar las tablas a la etapa `variography`:** geometalurgia también usa ese cálculo, y pagaría un trabajo que no necesita.
- **Mapas suavizados o con curvas de nivel:** se ven mejor, pero esconden cuántos datos hay detrás de cada celda.

## Consecuencias (positivas / negativas)
- (+) Girar el control responde al instante: no hay consultas al servidor.
- (+) Una prueba comprueba que en los dos ejes del modelo el abanico repite el experimental del ajuste.
- (−) Otro paso de unos 25 s y dos tablas más. **Requiere `make variography-views` y `make load-postgis`.**
- (−) En una grilla perfectamente regular, una distancia justo en el borde cae en una celda distinta en `h` y en `−h`; pasa igual en
  el mapa horizontal, y con datos reales no se nota.

# ADR-045: La API entrega la escena 3D como arreglos binarios
Fecha: 2026-12-25   Estado: aceptado

## Contexto
La portada nueva (9.2) dibuja en el navegador 33 mil tramos de sondaje, cuatro volúmenes de roca, 6 mil celdas y
el terreno con el rajo. Los datos ya están en la base como Parquet, para la web en Streamlit. Las coordenadas son
grandes (siete cifras): en 32 bits, que es lo que usa la tarjeta gráfica, pierden precisión de decímetros.

## Decisión
- **`minetwin.serving.scene` arma la escena desde las tablas de la web**, al pedirla, y la guarda en memoria mientras no
  cambie su versión. No hay tablas nuevas ni que volver a cargar la base.
- **Cada capa es un arreglo de 32 bits, en metros desde un origen** que va aparte. El navegador lo pasa a la tarjeta
  gráfica sin interpretarlo.
- **Las cifras del recorrido vienen en la misma respuesta**, de las mismas tablas: vista y texto no se contradicen.
- **three.js con `@react-three/fiber`**, solo con los controles de cámara que trae three.js.

## Alternativas consideradas
- **Leer Parquet en el navegador:** otra librería y otro paso de conversión, y bajarían columnas que no se dibujan.
- **JSON:** entre cuatro y cinco veces más pesado, y hay que convertirlo.
- **glTF:** sirve para mallas, pero los tramos y las celdas se dibujan como copias de una forma con su color.
- **vtk.js o deck.gl** (previstos en el plan): el primero pesa más y trae su propia forma de armar la página; el segundo está
  pensado para mapas.

## Consecuencias (positivas / negativas)
- (+) Unos 2.8 MB en total, cerca de la mitad comprimidos. La vista solo se redibuja cuando algo cambia.
- (+) Un cambio en los datos llega solo: la versión va en la dirección de cada capa.
- (−) La API usa unos 50 MB más mientras guarda la escena.
- (−) La primera petición después de cargar datos demora cerca de un segundo.
- (−) La página descomprime cada capa: Next quita el encabezado con que el navegador lo haría solo.

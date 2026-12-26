# ADR-048: Los recursos no cuentan lo que queda sobre el terreno
Fecha: 2026-12-26   Estado: aceptado

## Contexto
La base no trae topografía. El modelo de bloques se construye alrededor de los sondajes, y una parte de sus bloques queda más arriba
que la superficie interpolada desde los collares: es aire. El rajo (6.2) ya los descartaba, pero la clasificación (5.3) y la
geometalurgia (6.1) los contaban. Sobre 0.5 g/t eran 242 mil onzas del kriging, cerca del 8 % de las clasificadas.

## Decisión
- `resources_io` calcula el mismo terreno que el rajo (`minetwin.economics.terrain_io.load_terrain`) y deja fuera de las curvas, los
  criterios y la sensibilidad los bloques con el centro a la altura del terreno o más arriba. Los paneles que miden el error también usan
  solo la roca.
- `block_class` conserva esos bloques, con `above_terrain` en verdadero y su categoría por distancia. El rajo los necesita: su
  sensibilidad sube y baja el terreno 40 m.
- La geometalurgia los descuenta. La web, la API y los visores los muestran como «Sin clasificar».

## Alternativas consideradas
- **Solo advertirlo.** Es lo que hacía la web. El inventario seguía contando oro que no puede existir.
- **Quitar los bloques del modelo.** Obliga a repetir el kriging y la simulación, y rompe la sensibilidad del terreno.
- **Una categoría nueva.** Cambia todas las tablas y figuras por categoría sin agregar información.

## Consecuencias (positivas / negativas)
- (+) Las onzas clasificadas sobre 0.5 g/t pasan de 3 344 a 3 171 mil (P50). El plan y su VAN no cambian en ninguna cifra, lo que
  confirma que el rajo ya los excluía.
- (+) Recursos, geometalurgia y rajo usan una sola superficie.
- (−) El descuento hereda el error del terreno, de unos 34 m en promedio.
- (−) La etapa de recursos depende ahora del visor y de los intervalos, y de `pit` en `economics.yaml`.

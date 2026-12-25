# Aprendizaje automático

## La trampa de validar al azar

Dos muestras vecinas de un sondaje son casi iguales. Si una entrena y la otra prueba, el modelo parece mejor de lo que es. Por eso se
deja fuera un grupo completo: un sondaje, una plataforma o un bloque de 200 m
([ADR-032](../adr/032-casos-ml-validacion.md)).

![Varianza explicada según qué se deja fuera](../img/informe/ml-validacion.png)

Al azar, el kriging explica {{ ml.kriging.azar }} de la varianza; en bloques que no vio, {{ ml.kriging.bloque }}. El modelo con
geoquímica pasa de {{ ml.ml.azar }} a **{{ ml.ml.bloque }}**, y esa es la cifra que se informa.

## Ley de oro desde la geoquímica

Un modelo de árboles predice el Au de un compósito con su Ag, As, Cu, Zn y roca. El arsénico es la variable que más pesa.

- **Sirve para** completar un ensayo de Au que falta o señalar uno dudoso.
- **No sirve para** llenar bloques sin muestras: necesita los otros elementos en el mismo punto. Eso lo hace el kriging.
- **Más lejos empeora.** Con 200 m sin datos alrededor, el R² baja a {{ ml.lejos.r2 }}, subestima el oro (sesgo de
  {{ ml.lejos.sesgo }} %) y el rango P10–P90 contiene el {{ ml.lejos.cobertura }} % de los ensayos en vez del 80 %
  ([ADR-040](../adr/040-factor-unico-y-limites-del-modelo-de-ley.md)).
- **Aprende leyes con tope.** Contra el oro sin tope, su sesgo es {{ ml.sesgo_sin_tope }} %.

## Dominio desde la geoquímica

El mismo enfoque acierta el dominio del {{ ml.dominio.bloque }} % de los compósitos. Donde contradice con fuerza al registro, por 10 m o más,
marca el tramo para revisar: son {{ ml.dominio.tramos }}. No prueban un error; dicen dónde mirar primero.

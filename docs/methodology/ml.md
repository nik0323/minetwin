# Aprendizaje automático

## La trampa de validar al azar

Dos muestras vecinas de un sondaje son casi iguales. Si una entrena y la otra prueba, el modelo parece mejor de lo que es. Por eso se
deja fuera un grupo completo: un sondaje, una plataforma o un bloque de 200 m
([ADR-032](../adr/032-casos-ml-validacion.md)).

![Varianza explicada según qué se deja fuera](../img/informe/ml-validacion.png)

Al azar, el kriging explica <!-- cifra:ml.kriging.azar -->0.70<!-- /cifra --> de la varianza; en bloques que no vio, <!-- cifra:ml.kriging.bloque -->0.01<!-- /cifra -->. El modelo con
geoquímica pasa de <!-- cifra:ml.ml.azar -->0.66<!-- /cifra --> a **<!-- cifra:ml.ml.bloque -->0.59<!-- /cifra -->**, y esa es la cifra que se informa.

## Ley de oro desde la geoquímica

Un modelo de árboles predice el Au de un compósito con su Ag, As, Cu, Zn y roca. El arsénico es la variable que más pesa.

- **Sirve para** completar un ensayo de Au que falta o señalar uno dudoso.
- **No sirve para** llenar bloques sin muestras: necesita los otros elementos en el mismo punto. Eso lo hace el kriging.
- **Más lejos empeora.** Con 200 m sin datos alrededor, el R² baja a <!-- cifra:ml.lejos.r2 -->0.43<!-- /cifra -->. Cerca de la mitad de la caída es por entrenar con menos
  datos: al quitar la misma cantidad al azar da <!-- cifra:ml.lejos.control -->0.51<!-- /cifra -->. Además subestima el oro (sesgo
  de <!-- cifra:ml.lejos.sesgo -->−32<!-- /cifra --> %) y el rango P10–P90 contiene el <!-- cifra:ml.lejos.cobertura -->74<!-- /cifra --> % de los ensayos en vez del 80 %
  ([ADR-040](../adr/040-factor-unico-y-limites-del-modelo-de-ley.md)).
- **Aprende leyes con tope.** Contra el oro sin tope, su sesgo es <!-- cifra:ml.sesgo_sin_tope -->−9<!-- /cifra --> %.

## Dominio desde la geoquímica

El mismo enfoque acierta el dominio del <!-- cifra:ml.dominio.bloque -->67<!-- /cifra --> % de los compósitos. El mármol es cerca de dos tercios del total, así que la medida
justa es el promedio por dominio: <!-- cifra:ml.dominio.promedio -->51<!-- /cifra --> %, contra 20 % de elegir siempre el mismo entre los cinco. Donde contradice con fuerza al registro, por 10 m o más,
marca el tramo para revisar: son <!-- cifra:ml.dominio.tramos -->21<!-- /cifra -->. No prueban un error; dicen dónde mirar primero.

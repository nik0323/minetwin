# Molienda: ¿conviene moler más fino?

> **Otra planta.** Este módulo usa el registro público de una planta de **oro** real (Zyfra, 2016-2018). No es la del proyecto. La fuente no
> declara licencia: los datos no se redistribuyen y aquí solo hay resultados agregados.

Moler más fino deja el oro más expuesto, pero gasta energía y frena la planta. La pregunta es cuánto se gana y si compensa.

- **En bruto, los datos engañan.** Moler 10 % más fino se asocia a <!-- cifra:molienda.bruto -->−0.61<!-- /cifra --> puntos de recuperación. Entre 2016 y 2018 la planta pasó a
  moler más grueso y a la vez a recuperar más, y la lectura directa le atribuye esa mejora al tamaño.
- **Dentro de la misma semana, el signo se da vuelta.** Con igual ley, tonelaje y sólidos son <!-- cifra:molienda.principal -->0.19<!-- /cifra --> puntos
  (de <!-- cifra:molienda.principal_bajo -->0.01<!-- /cifra --> a <!-- cifra:molienda.principal_alto -->0.37<!-- /cifra -->).
- **La decisión depende del molino.** Pasar de <!-- cifra:molienda.tamano -->55<!-- /cifra --> a <!-- cifra:molienda.tamano_fino -->49<!-- /cifra --> µm pide <!-- cifra:molienda.energia -->1.0<!-- /cifra --> kWh/t más. Si el molino está a plena
  potencia, pasa <!-- cifra:molienda.tonelaje -->6.1<!-- /cifra --> % menos mineral y se pierde <!-- cifra:molienda.oro -->5.9<!-- /cifra --> % del oro por hora: no conviene. Si le sobra potencia, el oro
  adicional paga la energía desde <!-- cifra:molienda.ley -->0.6<!-- /cifra --> g/t `[SUPUESTO: Wi, F80 y precios, en configs/grinding.yaml]`.

## Cómo se calcula

Se usan <!-- cifra:molienda.horas -->18 626<!-- /cifra --> horas de <!-- cifra:molienda.semanas -->136<!-- /cifra --> semanas con la planta en marcha. A cada hora se le resta la media de su semana (efectos fijos) y se
ajusta la recuperación según el logaritmo del tamaño. El intervalo repite el ajuste sorteando semanas completas, porque las horas vecinas
se parecen. La energía sale de la ley de Bond ([ADR-053](../adr/053-molienda-efectos-fijos.md)).

## Límites

- **El efecto está al límite de lo distinguible.** Con la recuperación medida una hora después son <!-- cifra:molienda.una_hora -->0.15<!-- /cifra --> puntos,
  de <!-- cifra:molienda.una_hora_bajo -->−0.03<!-- /cifra --> a <!-- cifra:molienda.una_hora_alto -->0.35<!-- /cifra -->: el intervalo ya incluye el cero.
- **Son datos de operación, no un experimento.** Confirmarlo pide una prueba en planta, alternando períodos de molienda fina y gruesa.
- **Bond subestima la energía** bajo unos 70 µm, así que moler más fino cuesta algo más que lo indicado.

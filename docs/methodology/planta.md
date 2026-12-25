# Planta: sensor virtual de sílice

!!! info "Otra mina"
    Este módulo usa datos públicos de una flotación de **hierro** ([Kaggle](https://www.kaggle.com/datasets/edumagalhaes/quality-prediction-in-a-mining-process),
    CC0). No tiene relación con el depósito de oro.

El laboratorio informa la sílice del concentrado con atraso. La pregunta es si se puede anticipar, y con qué información.

![Varianza explicada según la información disponible](../img/informe/planta-modelos.png)

- **Los ensayos anteriores ayudan.** El modelo elegido, lineal, llega a R² {{ planta.principal }} en {{ planta.horas }} horas de prueba. Repetir el
  último ensayo da {{ planta.ultimo }}.
- **Los 19 sensores no.** Al sumarlos al modelo lineal, el error cuadrático sube {{ planta.sensores_lineal }} %.
- **Los valores altos son trampas.** El hierro sale del mismo ensayo que la sílice: usarlo da {{ planta.hierro }}, pero llega cuando la
  respuesta ya se conoce. Mezclar además horas vecinas da {{ planta.hierro_azar }}.

## Cómo se valida

Siempre se entrena con el pasado y se predice el futuro: el primer 40 % de las horas entrena, y luego se avanza en seis tramos, con un día
libre entre medio. Las horas con el laboratorio detenido, o con valores interpolados, no se predicen
([ADR-041](../adr/041-sensor-virtual-de-planta.md)).

## Límites

- **El atraso real no se conoce.** Se supone una hora `[SUPUESTO]`; con cuatro, el R² baja a {{ planta.principal_4h }}.
- **El rango es desparejo.** Contiene el {{ planta.cobertura }} % de los ensayos en total, y solo el {{ planta.cobertura_alta }} % cuando la sílice
  predicha es alta, que es cuando más importa.

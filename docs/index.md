# minetwin

Plataforma de data science minera para un proyecto aurífero Au‑Ag‑As: desde sondajes hasta
geoestadística, simulación, optimización de pit y ML, con prácticas de ingeniería de software.

!!! warning "Aviso"
    Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235.

**[Ver la web en línea](https://minetwin.fly.dev)**

![Entrada de la web](img/entrada.png)

## Resultado

Sobre 0.5 g/t hay <!-- cifra:recursos.TOTAL.koz_p50 -->3 171<!-- /cifra --> koz de oro, casi todo Inferido. Con el oro a <!-- cifra:supuesto.precio -->2 750<!-- /cifra --> USD/oz el plan
vale <!-- cifra:plan.sgs.van -->262<!-- /cifra --> MUSD después de impuestos, y con precio y ley inciertos la probabilidad de que el VAN sea negativo es <!-- cifra:plan.sgs.negativo -->42<!-- /cifra --> %.
[Cuánto confiar en esto](methodology/limites.md).

## Por dónde empezar

- [Metodología](methodology/index.md): cómo se calculó cada resultado, un tema por página.
- [Informe técnico](informe.pdf) (PDF): la memoria de cálculo completa.
- [Decisiones de arquitectura](adr/index.md): un ADR por decisión técnica.
- [Referencia del código](referencia.md): generada desde los docstrings.
- [Estado del proyecto](estado.md) y [plan maestro](PLAN_MAESTRO.md).

## Convenciones

Unidades: m, msnm, g/t, ppm, ppb, t/m³, t, oz troy, USD. Dip negativo = hacia abajo.
Azimut 0–360° horario desde el norte (PLAN §3.3).

# minetwin

Plataforma de data science minera para un proyecto aurífero Au‑Ag‑As: desde sondajes hasta
geoestadística, simulación, optimización de pit y ML, con prácticas de ingeniería de software.

!!! warning "Aviso"
    Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235.

![Resumen del proyecto en la web](img/resumen.png)

## Resultado

Sobre 0.5 g/t hay {{ recursos.TOTAL.koz_p50 }} koz de oro, todo Inferido. Con el oro a {{ supuesto.precio }} USD/oz el plan vale
{{ plan.sgs.van }} MUSD después de impuestos, y con precio y ley inciertos la probabilidad de perder dinero es {{ plan.sgs.negativo }} %.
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

"""Página "Sobre el proyecto": qué es, de dónde salen los datos y qué no es."""

import streamlit as st
import ui

REPO = "https://github.com/nik0323/minetwin"

ui.apply_style()

st.title("Sobre el proyecto")
st.html(
    '<p class="mt-lede">minetwin es una plataforma de ciencia de datos para un proyecto aurífero: '
    "de los sondajes crudos a recursos, economía y operación, con cada paso reproducible.</p>"
)

left, right = st.columns(2, gap="large")
with left:
    st.subheader("Qué se puede ver")
    st.markdown(
        """
- **Resumen**: valor, recursos, producción, precio del oro y alertas en una sola página.
- **Trazas en 3D** calculadas por curvatura mínima a partir del collar y los surveys.
- **Ley de Au** de cada tramo ensayado, en escala logarítmica de 0.01 a 10 g/t. Los tramos bajo el
  límite de detección van en gris.
- **Dominios** geológicos asignados desde la descripción litológica (8 dominios).
- **Registro por sondaje**: columna de dominios y ley de Au contra profundidad.
- **Estimación y simulación**: ley de cada bloque por kriging y 100 realizaciones que miden cuánto
  se desconoce, con su validación y sus recursos.
- **Geometalurgia, rajo y plan**: oro recuperable, arsénico, límite del rajo, orden de extracción y
  VAN con su distribución.
- **Precio del oro**: serie mensual que se actualiza sola, contrastada con una segunda fuente y
  comparada con el precio que usa el proyecto.
- **ML Lab**: oro predicho desde la geoquímica, tramos de logueo dudoso y ensayos raros, con
  validación en zonas que el modelo no vio.
- **Planta**: sensor virtual de sílice con datos públicos de otra mina, una flotación de hierro.
"""
    )
    st.subheader("Cómo se construyen los datos")
    st.markdown(
        f"""
Los CSV entregados pasan por capas bronze, silver y gold con reglas de calidad explícitas, todo
orquestado con Dagster y probado con pytest y dbt.

- [Informe técnico (PDF)]({REPO}/blob/master/docs/informe.pdf): la memoria de cálculo.
- [Metodología]({REPO}/blob/master/docs/methodology/index.md): un tema por página.
- [Decisiones de arquitectura]({REPO}/blob/master/docs/adr/index.md) y código, en el repositorio.
"""
    )
with right:
    st.subheader("Qué no es")
    st.markdown(
        """
- No es un reporte de recursos ni un estudio económico: todo el recurso es Inferido, y precio,
  costos, inversión, talud y terreno son supuestos.
- Los sondajes son la base de un curso universitario y no tienen un sistema de coordenadas
  conocido: las coordenadas son una
  grilla local en metros.
- Las leyes se comparan con modelos públicos del USGS: se parecen a un depósito tipo Carlin
  (oro diseminado en carbonatos), no a un skarn de alta ley.
"""
    )
    st.html(f'<p class="mt-callout">{ui.DISCLAIMER}.</p>')
ui.page_footer()

"""Punto de entrada de la web (Streamlit multipágina, tarea 2.6). Correr con `make web`."""

import streamlit as st
import ui

st.set_page_config(
    page_title="minetwin",
    page_icon=":material/landscape:",
    layout="wide",
    initial_sidebar_state="auto",
)

navigation = st.navigation(
    [
        st.Page("views/resumen.py", title="Resumen", icon=":material/dashboard:", default=True),
        st.Page("views/visor.py", title="Visor 3D", icon=":material/view_in_ar:"),
        st.Page("views/dominios.py", title="Dominios", icon=":material/layers:"),
        st.Page("views/variografia.py", title="Variografía", icon=":material/scatter_plot:"),
        st.Page("views/estimacion.py", title="Estimación", icon=":material/grid_on:"),
        st.Page("views/validacion.py", title="Validación", icon=":material/rule:"),
        st.Page("views/simulacion.py", title="Simulación", icon=":material/stacks:"),
        st.Page("views/recursos.py", title="Recursos", icon=":material/bar_chart:"),
        st.Page("views/geometalurgia.py", title="Geometalurgia", icon=":material/science:"),
        st.Page("views/rajo.py", title="Rajo", icon=":material/terrain:"),
        st.Page("views/plan.py", title="Plan y VAN", icon=":material/payments:"),
        st.Page("views/precios.py", title="Precio del oro", icon=":material/show_chart:"),
        st.Page("views/ml.py", title="ML Lab", icon=":material/model_training:"),
        st.Page("views/planta.py", title="Planta", icon=":material/factory:"),
        st.Page("views/proyecto.py", title="Sobre el proyecto", icon=":material/info:"),
    ],
    expanded=True,  # sin esto, el visor esconde las últimas páginas tras un "View more"
)
try:
    navigation.run()
except ui.NoDataError as exc:
    # Una descarga cortada o una carga nueva a mitad de la página.
    st.error(str(exc))

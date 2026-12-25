# LaTeX para compilar docs/latex/informe.tex (tarea 11.1). Uso: `make informe`.
FROM debian:12.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        latexmk texlive-latex-base texlive-latex-recommended texlive-latex-extra \
        texlive-fonts-recommended texlive-lang-spanish lmodern \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /informe
# Fecha fija: el PDF solo cambia si cambia el contenido.
ENV SOURCE_DATE_EPOCH=1798070400 FORCE_SOURCE_DATE=1
ENTRYPOINT ["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error"]

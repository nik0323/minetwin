"""Cifras citadas en el README, las páginas de metodología y el informe (tarea 11.1)."""

import re
from pathlib import Path

import pytest

from minetwin.config import find_project_root
from minetwin.reporting.embed import (
    MissingFigureError,
    latex_definitions,
    latex_keys,
    marked_pages,
    marked_values,
    report_hash,
    update_marked,
)
from minetwin.reporting.key_figures import KeyFigure, read_figures, write_figures

ROOT = find_project_root(Path(__file__).parent)
FIGURES = {
    "recursos.koz": KeyFigure("4 646", "onzas"),
    "ml.sesgo": KeyFigure("−2", "sesgo (%)"),
}


def test_readme_values_are_replaced_between_marks() -> None:
    old = "**<!-- cifra:recursos.koz -->1<!-- /cifra --> koz**"
    new = update_marked(old, FIGURES)
    assert new == "**<!-- cifra:recursos.koz -->4\u202f646<!-- /cifra --> koz**"
    assert update_marked(new, FIGURES) == new
    assert marked_values(new) == {"recursos.koz": "4\u202f646"}
    with pytest.raises(MissingFigureError):
        update_marked("<!-- cifra:nada -->1<!-- /cifra -->", FIGURES)


def test_latex_uses_thin_spaces_and_a_real_minus() -> None:
    text = latex_definitions(FIGURES)
    assert r"\defcifra{recursos.koz}{4\,646}" in text
    assert r"\defcifra{ml.sesgo}{\ensuremath{-}2}" in text
    assert latex_keys("% \\cifra{nada}\n5 \\% \\cifra{ml.sesgo}") == {"ml.sesgo"}
    assert latex_keys(r"\cifra{recursos.koz} y \cifra{ml.sesgo}") == {"recursos.koz", "ml.sesgo"}


def test_figures_survive_a_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "cifras.json"
    write_figures(FIGURES, path)
    assert read_figures(path) == FIGURES


# --- Lo que está en el repositorio ---


def test_report_cites_only_existing_figures() -> None:
    cited = latex_keys((ROOT / "docs" / "latex" / "informe.tex").read_text(encoding="utf-8"))
    assert cited
    assert not cited - set(read_figures(ROOT / "docs" / "cifras.json"))


@pytest.mark.parametrize("page", marked_pages(ROOT), ids=lambda p: p.name)
def test_pages_show_the_current_figures(page: Path) -> None:
    text = page.read_text(encoding="utf-8")
    assert marked_values(text)
    assert text.count("<!-- cifra:") == len(
        re.findall(r"<!-- cifra:\S+ -->[^<]*<!-- /cifra -->", text)
    )
    assert update_marked(text, read_figures(ROOT / "docs" / "cifras.json")) == text


@pytest.mark.parametrize("page", marked_pages(ROOT), ids=lambda p: p.name)
def test_no_line_starts_with_a_mark(page: Path) -> None:
    """Un comentario al comienzo de una línea corta el párrafo o la lista en Markdown."""
    lines = page.read_text(encoding="utf-8").splitlines()
    assert not [line for line in lines if re.match(r"[\s>*-]*<!--", line)]


def test_the_pdf_was_compiled_from_the_current_sources() -> None:
    saved = (ROOT / "docs" / "latex" / "informe.sha256").read_text(encoding="utf-8").strip()
    assert saved == report_hash(ROOT), "corre `make informe`"


def test_report_hash_sees_every_source(tmp_path: Path) -> None:
    latex = tmp_path / "docs" / "latex"
    (latex / "figuras").mkdir(parents=True)
    sources = [latex / "informe.tex", latex / "cifras.tex", latex / "figuras" / "a.pdf"]
    for path in sources:
        path.write_bytes(b"uno\n")
    seen = {report_hash(tmp_path)}
    for path in sources:
        path.write_bytes(b"dos\n")
        seen.add(report_hash(tmp_path))
    assert len(seen) == 4


def test_latex_definitions_are_up_to_date() -> None:
    figures = read_figures(ROOT / "docs" / "cifras.json")
    written = (ROOT / "docs" / "latex" / "cifras.tex").read_text(encoding="utf-8")
    assert written == latex_definitions(figures)


def test_every_figure_file_in_the_report_exists() -> None:
    latex = ROOT / "docs" / "latex"
    text = (latex / "informe.tex").read_text(encoding="utf-8")
    names = re.findall(r"\\figura\{([\w-]+)\}", text)
    assert names
    assert not [n for n in names if not (latex / "figuras" / f"{n}.pdf").is_file()]


def test_report_and_pages_carry_the_disclaimer() -> None:
    notice = "no es un reporte conforme a JORC"
    for page in (
        "README.md",
        "docs/index.md",
        "docs/methodology/index.md",
        "docs/latex/informe.tex",
    ):
        text = " ".join((ROOT / page).read_text(encoding="utf-8").split())
        assert notice in text, page

"""Cifras citadas en el README, las páginas de metodología y el informe (tarea 11.1)."""

import re
from pathlib import Path

import pytest

from minetwin.config import find_project_root
from minetwin.reporting.embed import (
    MissingFigureError,
    fill_markdown,
    latex_definitions,
    latex_keys,
    markdown_keys,
    marked_values,
    update_marked,
)
from minetwin.reporting.key_figures import KeyFigure, read_figures, write_figures

ROOT = find_project_root(Path(__file__).parent)
FIGURES = {
    "recursos.koz": KeyFigure("4 646", "onzas"),
    "ml.sesgo": KeyFigure("−2", "sesgo (%)"),
}


def test_markdown_takes_the_value_by_name() -> None:
    text = fill_markdown("Son {{ recursos.koz }} koz y {{ ml.sesgo }} %.", FIGURES)
    assert text == "Son 4\u202f646 koz y −2 %."


def test_a_wrong_name_is_an_error_that_lists_it() -> None:
    with pytest.raises(MissingFigureError, match=r"recursos\.kozz"):
        fill_markdown("{{ recursos.kozz }}", FIGURES)
    with pytest.raises(MissingFigureError, match="koz"):
        fill_markdown("{{ koz }}", FIGURES)


def test_other_double_braces_are_left_alone() -> None:
    assert fill_markdown("{{ ref('silver') }}", FIGURES) == "{{ ref('silver') }}"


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


def test_every_cited_figure_exists() -> None:
    known = set(read_figures(ROOT / "docs" / "cifras.json"))
    pages = [*(ROOT / "docs" / "methodology").glob("*.md"), ROOT / "docs" / "index.md"]
    cited = {key for page in pages for key in markdown_keys(page.read_text(encoding="utf-8"))}
    cited |= latex_keys((ROOT / "docs" / "latex" / "informe.tex").read_text(encoding="utf-8"))
    assert cited
    assert not cited - known


def test_readme_shows_the_current_figures() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert marked_values(text)
    assert update_marked(text, read_figures(ROOT / "docs" / "cifras.json")) == text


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


def test_site_hook_fills_only_our_pages() -> None:
    from types import SimpleNamespace

    from minetwin.reporting.mkdocs_hook import on_page_markdown

    def render(source: str) -> str:
        page = SimpleNamespace(file=SimpleNamespace(src_uri=source))
        config = {"docs_dir": str(ROOT / "docs")}
        return on_page_markdown("{{ datos.sondajes }}", page=page, config=config, files=None)

    assert render("methodology/datos.md").isdigit()
    assert render("index.md").isdigit()
    assert render("adr/023.md") == "{{ datos.sondajes }}"

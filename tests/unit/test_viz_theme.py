"""Pruebas del sistema visual (`minetwin.viz.theme`)."""

import math

import pytest

from minetwin.viz.theme import (
    AU_RANGE_GPT,
    BASALT,
    DOMAIN_PALETTE,
    GRADE_STOPS,
    LOGSHEET,
    domain_colors,
    grade_colorscale,
    grade_to_color_value,
    plotly_template,
)


def test_grade_colorscale_spans_zero_to_one() -> None:
    scale = grade_colorscale()
    assert [color for _, color in scale] == list(GRADE_STOPS)
    assert scale[0][0] == 0.0
    assert scale[-1][0] == 1.0
    positions = [p for p, _ in scale]
    assert positions == sorted(positions)


def test_grade_to_color_value_is_log10_clipped() -> None:
    low, high = AU_RANGE_GPT
    assert grade_to_color_value(1.0) == 0.0
    assert grade_to_color_value(0.1) == pytest.approx(-1.0)
    assert grade_to_color_value(low / 10) == pytest.approx(math.log10(low))
    assert grade_to_color_value(high * 10) == pytest.approx(math.log10(high))
    assert math.isnan(grade_to_color_value(float("nan")))


def test_domain_colors_follow_code_order() -> None:
    colors = domain_colors({"Skarn": 5, "Coarse-clastic": 1, "N.R": 8})
    assert colors == {
        "Coarse-clastic": DOMAIN_PALETTE[0],
        "Skarn": DOMAIN_PALETTE[4],
        "N.R": DOMAIN_PALETTE[7],
    }


def test_domain_colors_reject_codes_beyond_palette() -> None:
    with pytest.raises(ValueError, match="9"):
        domain_colors({"Otro": 9})


def test_plotly_template_uses_tokens() -> None:
    template = plotly_template()
    assert template.layout.paper_bgcolor == BASALT
    assert template.layout.font.color == LOGSHEET
    assert "Barlow" in template.layout.font.family
    assert template.layout.separators == ". "

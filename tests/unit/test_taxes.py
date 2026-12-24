"""Royalty minero e impuesto a la renta (`minetwin.economics.taxes`), con cuentas a mano."""

from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from minetwin.config import TaxConfig, find_project_root, load_mine_plan_config
from minetwin.economics.taxes import crossed_npv, depreciation, tax_rules, yearly_taxes

TAX = load_mine_plan_config(
    find_project_root(Path(__file__).parent) / "configs" / "mine_plan.yaml"
).tax
RULES = tax_rules(TAX)
COPPER = TAX.royalty.copper_usd_t


def one_year(tonnes: float, margin: float) -> float:
    """Tasa efectiva del royalty de un año, sobre el resultado operacional."""
    sales = np.array([tonnes * COPPER])
    zero = np.zeros(1)
    royalty, _ = yearly_taxes(sales, sales * (1 - margin), 0.0, zero, zero, RULES)
    return float(royalty[0] / (sales[0] * margin))


@pytest.mark.parametrize(
    ("tonnes", "margin", "rate"),
    [
        (12_000, 0.5, 0.0),  # exento
        (15_000, 0.5, 3 * 0.004 / 15),
        (18_000, 0.5, (3 * 0.004 + 3 * 0.009) / 18),
        (50_000, 0.5, (3 * 0.4 + 5 * (0.9 + 1.4 + 1.9 + 2.4 + 2.9) + 10 * 4.4) / 100 / 50),
        (50_001, 0.30, 0.05),  # sobre 50 000 t manda el margen
        (50_001, 0.35, 0.05),
        (60_000, 0.42, (35 * 0.05 + 5 * 0.08 + 2 * 0.105) / 42),
        (60_000, 0.90, 0.14),
    ],
)
def test_the_royalty_follows_the_brackets_of_the_law(
    tonnes: float, margin: float, rate: float
) -> None:
    assert one_year(tonnes, margin) == pytest.approx(rate)


def test_the_margin_brackets_end_at_the_top_rate() -> None:
    """El promedio por tramos llega solo al 14 % del último: así se leyó bien la tabla."""
    assert one_year(60_000, 0.85) == pytest.approx(0.14, abs=1e-4)


def test_the_bracket_uses_the_average_sales_of_six_years() -> None:
    # Promedio 60 000 t el año 1 y 35 000 el año 2: cambia de tabla.
    sales = np.array([0.0, 60_000.0, 10_000.0]) * COPPER
    zero = np.zeros(3)
    royalty, _ = yearly_taxes(sales, sales * 0.7, 0.0, zero, zero, RULES)
    assert royalty[1] == pytest.approx(0.05 * 0.3 * sales[1])
    expected = (3 * 0.4 + 5 * (0.9 + 1.4 + 1.9 + 2.4)) / 100 / 35
    assert royalty[2] == pytest.approx(expected * 0.3 * sales[2])
    long = np.array([60_000.0] + [10_000.0] * 6) * COPPER
    zero = np.zeros(7)
    royalty, _ = yearly_taxes(long, long * 0.7, 0.0, zero, zero, RULES)
    assert royalty[5] > 0  # promedio de seis años: 18 333 t
    assert royalty[6] == 0  # el año grande ya salió del promedio: 10 000 t


def test_losses_are_carried_forward_and_never_refunded() -> None:
    small = np.array([0.0, 100.0, 100.0, 0.0])  # sin royalty: ventas mínimas
    costs = np.array([80.0, 50.0, 50.0, 40.0])
    zero = np.zeros(4)
    royalty, income = yearly_taxes(small, costs, 0.0, zero, zero, RULES)
    assert (royalty == 0).all()
    # −80, +50 (quedan −30), +50 (paga por 20) y el cierre, que ya no se aprovecha.
    np.testing.assert_allclose(income, [0, 0, TAX.income_rate * 20, 0])


def test_income_tax_deducts_royalties_and_accelerated_depreciation() -> None:
    sales = np.array([60_000 * COPPER])
    costs, normal, fast = 0.5 * sales, 0.2 * sales, 0.3 * sales
    royalty, income = yearly_taxes(sales, costs, 0.015, normal, fast, RULES)
    # El royalty minero usa la depreciación normal y no descuenta la regalía privada.
    assert royalty[0] == pytest.approx(0.05 * 0.3 * sales[0])
    assert income[0] == pytest.approx(TAX.income_rate * (0.2 - 0.015 - 0.015) * sales[0])


def test_depreciation_charges_the_whole_investment() -> None:
    np.testing.assert_allclose(depreciation(90.0, 1, 3, 5, 7), [0, 30, 30, 30, 0, 0, 0])
    # La mina dura menos que el equipo: el saldo se carga el último año.
    np.testing.assert_allclose(depreciation(90.0, 1, 9, 3, 5), [0, 10, 10, 70, 0])


def test_the_crossed_npv_matches_one_case_at_a_time() -> None:
    rng = np.random.default_rng(4)
    ounces = rng.uniform(1e5, 3e5, (6, 3))
    prices = rng.uniform(1000, 4000, (6, 4))
    ounces[0] = 0
    charges, costs = np.full(6, 1e7), np.full(6, 2e8)
    capex = np.array([5e8, 0, 0, 0, 0, 0])
    normal, fast = depreciation(5e8, 1, 9, 5, 6), depreciation(5e8, 1, 3, 5, 6)
    factors = 1.05 ** -np.arange(1.0, 7.0)
    got = crossed_npv(ounces, prices, charges, costs, capex, 0.015, normal, fast, factors, RULES)
    for r in range(3):
        for p in range(4):
            sales = ounces[:, r] * prices[:, p] - charges
            royalty, income = yearly_taxes(sales, costs, 0.015, normal, fast, RULES)
            cash = sales * 0.985 - costs - capex - royalty - income
            assert got[r, p] == pytest.approx(cash @ factors)


@pytest.mark.parametrize(
    ("sales", "costs", "normal", "expected"),
    [
        # Renta de 200 y resultado operacional de 156: 45.5 % son 70.98, y 35 % de la renta, 70.
        (600.0, 400.0, 44.0, (0.455 * 156 - 0.35 * 200) / 0.65),
        # Sobre 80 000 t el límite sube a 46.5 %.
        (900.0, 700.0, 46.0, (0.465 * 154 - 0.35 * 200) / 0.65),
        # La sola renta ya supera el límite: no queda royalty, pero tampoco se devuelve nada.
        (600.0, 420.0, 100.0, 0.0),
        # Sin nada raro el límite no actúa: 5 % del resultado.
        (600.0, 400.0, 0.0, 0.05 * 200),
    ],
)
def test_the_royalty_gives_way_to_the_limit_on_the_total_burden(
    sales: float, costs: float, normal: float, expected: float
) -> None:
    """Art. 8, con la inversión ya depreciada para la renta y todavía no para el royalty."""
    unit = 1e6 * COPPER / 10_000  # 600 son 60 000 t de cobre
    royalty, income = yearly_taxes(
        np.array([sales * unit]),
        np.array([costs * unit]),
        0.0,
        np.array([normal * unit]),
        np.zeros(1),
        RULES,
    )
    assert royalty[0] / unit == pytest.approx(expected)
    assert income[0] / unit == pytest.approx(TAX.income_rate * (sales - costs - expected))


def test_brackets_must_grow_and_match_their_rates() -> None:
    data = TAX.model_dump()
    data["royalty"]["sales_t"] = data["royalty"]["sales_t"][::-1]
    with pytest.raises(ValidationError, match="crecientes"):
        TaxConfig.model_validate(data)
    data = TAX.model_dump()
    data["royalty"]["margin_rates"] = data["royalty"]["margin_rates"][:-1]
    with pytest.raises(ValidationError, match="tasa"):
        TaxConfig.model_validate(data)

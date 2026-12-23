"""Pruebas de la validación de dominios (`minetwin.geology.domain_validation`)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from minetwin.config import ContactConfig, DomainsConfig
from minetwin.geology.domain_validation import (
    DISCLAIMER,
    REPORT_NAME,
    STATS_COLUMNS,
    TABLES,
    assign_estimation_domains,
    build_domain_report,
    build_domain_validation,
    domain_grade_stats,
    main,
)
from tests.fixtures.excluded_hole import usable
from tests.unit.test_contacts import _hole

CONFIG = DomainsConfig(
    estimation_domains={"BX": ("Breccia",), "MB": ("Marble", "Carbonates")},
    contacts=ContactConfig(
        bin_m=2.0,
        max_distance_m=10.0,
        near_m=4.0,
        hard_ratio=0.7,
        min_contrast=1.5,
        min_contacts=1,
        min_metres=4.0,
    ),
)


def _merged() -> pd.DataFrame:
    step = _hole("H1", "Marble", "Breccia", np.array([100.0] * 10 + [2000.0] * 10))
    flat = _hole("H2", "Marble", "Carbonates", np.full(20, 150.0))
    return pd.concat([step, flat], ignore_index=True)


def test_assign_estimation_domains() -> None:
    merged = _merged()
    merged.loc[0, "domain"] = None
    out = assign_estimation_domains(merged, CONFIG)
    assert out.loc[0, "domain"] is None or pd.isna(out.loc[0, "domain"])
    assert out["domain"].dropna().unique().tolist() == ["MB", "BX"]


def test_assign_estimation_domains_rejects_unknown_lithology() -> None:
    merged = _merged()
    merged.loc[0, "domain"] = "Granite"
    with pytest.raises(ValueError, match="Granite"):
        assign_estimation_domains(merged, CONFIG)


def test_domain_grade_stats_levels() -> None:
    stats = domain_grade_stats(_merged(), CONFIG, factor=0.5, dl_ppb=5.0)
    assert tuple(stats.columns) == STATS_COLUMNS
    est = stats[stats["level"] == "estimación"].set_index("domain")
    assert est.loc["BX", "mean_gpt"] == pytest.approx(2.0)
    assert est.loc["MB", "metres"] == pytest.approx(60.0)  # 20 m de H1 + 40 m de H2
    lith = stats[stats["level"] == "litológico"].set_index("domain")
    assert lith.loc["Carbonates", "mean_gpt"] == pytest.approx(0.15)
    assert lith.loc["Carbonates", "estimation_domain"] == "MB"


def test_build_domain_validation_both_levels() -> None:
    result = build_domain_validation(_merged(), CONFIG, factor=0.5, dl_ppb=5.0, tolerance_m=0.001)
    classes = result.classes.set_index(["level", "pair"])
    assert classes.loc[("litológico", "Breccia|Marble"), "kind"] == "duro"
    assert classes.loc[("litológico", "Carbonates|Marble"), "kind"] == "sin contraste"
    # Marble|Carbonates queda dentro de MB: en el nivel de estimación solo existe BX|MB.
    assert classes.loc["estimación"].index.tolist() == ["BX|MB"]
    assert set(result.contacts["level"]) == {"litológico", "estimación"}


def test_report_has_sections_and_disclaimer() -> None:
    result = build_domain_validation(_merged(), CONFIG, factor=0.5, dl_ppb=5.0, tolerance_m=0.001)
    text = build_domain_report(result, CONFIG)
    assert DISCLAIMER in text
    assert "BX\\|MB" in text  # el | del par va escapado: si no, rompe la tabla Markdown
    headers = [line for line in text.splitlines() if line.startswith("| Par")]
    assert headers
    assert all("A\\|B" in line for line in headers)
    assert "duro" in text
    assert "respalda la agrupación" in text  # Carbonates|Marble sin contraste dentro de MB
    assert "[SUPUESTO" in text
    assert text == build_domain_report(result, CONFIG)


def test_report_flags_hard_contact_inside_a_group() -> None:
    config = CONFIG.model_copy(
        update={"estimation_domains": {"ALL": ("Breccia", "Marble", "Carbonates")}}
    )
    result = build_domain_validation(_merged(), config, factor=0.5, dl_ppb=5.0, tolerance_m=0.001)
    assert "revisar la agrupación" in build_domain_report(result, config)


def test_report_flags_contact_anomaly_inside_a_group() -> None:
    grade = np.full(20, 150.0)
    grade[10:12] = 4000.0  # Carbonates rico solo junto al contacto con Marble
    merged = _hole("H2", "Marble", "Carbonates", grade)
    result = build_domain_validation(merged, CONFIG, factor=0.5, dl_ppb=5.0, tolerance_m=0.001)
    text = build_domain_report(result, CONFIG)
    assert "anomalía de contacto; revisar la agrupación" in text


def test_main_writes_tables_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = Path(__file__).resolve().parents[2]
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in ("project.yaml", "silver.yaml", "eda.yaml", "domains.yaml"):
        (configs / name).write_text((root / "configs" / name).read_text(encoding="utf-8"), "utf-8")
    assert main(["--root", str(tmp_path)]) == 1
    assert "intervals_merged" in capsys.readouterr().err
    gold = tmp_path / "data" / "03_gold"
    gold.mkdir(parents=True)
    usable(_merged()).to_parquet(gold / "intervals_merged.parquet")
    assert main(["--root", str(tmp_path)]) == 0
    for table in TABLES:
        assert (gold / f"{table}.parquet").is_file()
    assert (tmp_path / "reports" / REPORT_NAME).is_file()

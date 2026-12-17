"""Pruebas del reporte de contraste con datos públicos (`minetwin.geology.contrast_io`)."""

import io
import shutil
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from openpyxl import Workbook

from minetwin.config import ContrastConfig, EdaConfig, ExternalSource, find_project_root
from minetwin.geology.benchmark import SEDIMENT_HOSTED_MEMBER
from minetwin.geology.contrast_io import (
    DISCLAIMER,
    POSITIONS_TABLE,
    PRICES_TABLE,
    REPORT_NAME,
    REPORT_SECTIONS,
    ContrastResult,
    build_contrast,
    build_contrast_report,
    main,
)
from minetwin.io.external import download_sources

REPO = find_project_root(Path(__file__).parent)
EDA = EdaConfig.model_validate(
    {
        "elements": ["au_ppb", "ag_ppm", "as_ppm"],
        "censored": {"factor": 0.5, "sensitivity_factors": [0.0, 0.5, 1.0]},
        "declustering": {"cell_sizes_m": [5, 10, 20], "n_offsets": 3, "anisotropy_z": 1.0},
        "capping": {"default_percentile": 99.0},
        "min_samples": 20,
        "upper_limit_ppm": 10000,
    }
)
SOURCES = (
    ExternalSource(
        name="usgs_sediment_hosted_au",
        url="https://example.org/sed.zip",
        filename="sed.zip",
        citation="USGS OFR 2014-1074",
    ),
    ExternalSource(
        name="usgs_au_skarn", url="https://example.org/b.pdf", filename="b.pdf", citation="B1930"
    ),
    ExternalSource(
        name="worldbank_pink_sheet",
        url="https://example.org/pink.xlsx",
        filename="pink.xlsx",
        citation="Pink Sheet",
    ),
)


def _contrast(
    cutoffs: tuple[float, ...] = (0.3, 0.5, 1.0), main_cutoff: float = 0.5
) -> ContrastConfig:
    return ContrastConfig(
        sources=SOURCES,
        cutoff_gpt=main_cutoff,
        cutoff_sensitivity_gpt=cutoffs,
        au_skarn_csv=Path("configs/external/skarn.csv"),
        price_windows_years=(1,),
    )


def _merged() -> pd.DataFrame:
    rng = np.random.default_rng(7)
    n = 30
    au = rng.lognormal(mean=5.5, sigma=1.5, size=n)
    return pd.DataFrame(
        {
            "hole_id": [f"H{i % 3}" for i in range(n)],
            "domain": ["Breccia" if i % 2 else "Skarn" for i in range(n)],
            "sample_id": [f"S{i}" for i in range(n)],
            "x_mid": (np.arange(n) % 3) * 50.0,
            "y_mid": np.zeros(n),
            "z_mid": -np.arange(n, dtype=float),
            "length": np.full(n, 2.0),
            "au_ppb": au,
            "au_below_dl": [False] * n,
            "ag_ppm": au / 500.0,
            "as_ppm": au * 3.0 + rng.uniform(0, 10, n),
        }
    )


def _caps() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "domain": ["Breccia", "Skarn"],
            "element": ["au_ppb", "au_ppb"],
            "cap_effective": [True, False],
            "cap_value": [5000.0, 1.0],
        }
    )


def _eda_stats() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "domain": ["Breccia", "Breccia", "Skarn", "Skarn"],
            "element": ["au_ppb"] * 4,
            "basis": ["declustered", "capped"] * 2,
            "mean": [1100.0, 1400.0, 200.0, 400.0],
        }
    )


def _deposits() -> pd.DataFrame:
    rows = []
    for model, grades in {
        "au_skarn": [2.0, 8.0, 12.0, 20.0],
        "sediment_hosted": [0.5, 1.5, 3.0, 6.0],
        "sediment_hosted_carlin": [0.5, 1.5],
        "sediment_hosted_chinese": [3.0, 6.0],
    }.items():
        for i, g in enumerate(grades):
            rows.append(
                {
                    "deposit": f"{model}-{i}",
                    "model": model,
                    "au_gpt": g,
                    "ag_gpt": g * 2 if i % 2 else np.nan,
                    "tonnage_mt": 1.0 + i,
                    "lists_as": pd.NA if model == "au_skarn" else bool(i % 2),
                }
            )
    out = pd.DataFrame(rows)
    out["lists_as"] = out["lists_as"].astype("boolean")
    return out


def _prices() -> pd.DataFrame:
    months = pd.date_range("2025-01-01", "2026-11-01", freq="MS")
    return pd.DataFrame(
        {
            "month": months,
            "gold_usd_oz": np.linspace(2000, 4000, len(months)),
            "silver_usd_oz": np.linspace(20, 40, len(months)),
        }
    )


MANIFEST = {
    s.name: {
        "url": s.url,
        "filename": s.filename,
        "sha256": "ab" * 32,
        "downloaded": "2026-12-17",
    }
    for s in SOURCES
}


def _build(contrast: ContrastConfig | None = None) -> ContrastResult:
    return build_contrast(
        _merged(),
        _caps(),
        _eda_stats(),
        _deposits(),
        _prices(),
        contrast or _contrast(),
        EDA,
        au_dl_ppb=5.0,
        manifest=MANIFEST,
    )


def test_build_contrast_tables() -> None:
    result = _build()
    # 3 cortes + 2 dominios × 2 bases, en 4 modelos.
    assert len(result.positions) == (3 + 4) * 4
    assert result.cutoff_grades["cutoff_gpt"].tolist() == [0.3, 0.5, 1.0]
    assert result.cutoff_grades["metres"].is_monotonic_decreasing
    ratio = result.signature[result.signature["statistic"] == "au_ag_ratio"]
    assert set(ratio["model"]) == {
        "au_skarn",
        "sediment_hosted",
        "sediment_hosted_carlin",
        "sediment_hosted_chinese",
    }
    # Ag (ppm) = Au (ppb) / 500 → Au (g/t) / Ag = 0.5 sin topes; el tope de Breccia solo baja Au.
    assert 0.3 < ratio["project"].iloc[0] <= 0.5
    assert 0.9 < result.spearman_au_as <= 1.0
    assert set(result.price_summary["metal"]) == {"gold", "silver"}


def test_report_has_disclaimer_and_sections() -> None:
    result = _build()
    text = build_contrast_report(result, _contrast(), EDA)
    assert DISCLAIMER in text
    assert DISCLAIMER == (
        "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235"
    )
    positions = [text.index(f"## {title}") for title in REPORT_SECTIONS]
    assert positions == sorted(positions)
    assert len(REPORT_SECTIONS) == 7
    assert "abababababab" in text  # SHA-256 abreviado de las fuentes
    assert "[SUPUESTO" in text


def test_report_deterministic() -> None:
    first = build_contrast_report(_build(), _contrast(), EDA)
    second = build_contrast_report(_build(), _contrast(), EDA)
    assert first == second


def test_report_says_no_segments_above_cutoff() -> None:
    contrast = _contrast(cutoffs=(0.5, 100.0), main_cutoff=100.0)
    text = build_contrast_report(_build(contrast), contrast, EDA)
    assert "sin segmentos sobre el corte" in text


def test_report_skips_models_without_deposits() -> None:
    deposits = _deposits()
    deposits = deposits[deposits["model"] != "sediment_hosted_chinese"]
    result = build_contrast(
        _merged(), _caps(), _eda_stats(), deposits, _prices(), _contrast(), EDA, 5.0, MANIFEST
    )
    text = build_contrast_report(result, _contrast(), EDA)
    assert "subtipo chino" not in text


@pytest.mark.parametrize(
    ("grade", "word"),
    [(0.001, "sobre el rango intercuartil"), (1000.0, "bajo el rango intercuartil")],
)
def test_report_position_words(grade: float, word: str) -> None:
    deposits = _deposits().assign(au_gpt=grade)
    result = build_contrast(
        _merged(), _caps(), _eda_stats(), deposits, _prices(), _contrast(), EDA, 5.0, MANIFEST
    )
    assert word in build_contrast_report(result, _contrast(), EDA)


def test_report_flags_declustering_at_edge_of_range() -> None:
    result = _build()
    edge = ContrastResult(**{**vars(result), "declustering_cell_m": 20.0})
    assert "borde del rango probado" in build_contrast_report(edge, _contrast(), EDA)
    inside = ContrastResult(**{**vars(result), "declustering_cell_m": 10.0})
    assert "borde del rango probado" not in build_contrast_report(inside, _contrast(), EDA)
    plain = ContrastResult(**{**vars(result), "declustering_cell_m": None})
    assert "sin desagrupar" in build_contrast_report(plain, _contrast(), EDA)


def test_spearman_without_arsenic_is_nan() -> None:
    merged = _merged().assign(as_ppm=np.nan)
    result = build_contrast(
        merged, _caps(), _eda_stats(), _deposits(), _prices(), _contrast(), EDA, 5.0, MANIFEST
    )
    assert np.isnan(result.spearman_au_as)
    assert "Spearman —" in build_contrast_report(result, _contrast(), EDA)


def _skarn_csv() -> str:
    return "deposit,au_gpt,ag_gpt,tonnage_t,source_page\nA,8,5,200000,41\nB,2,,1500000,43\n"


def _sediment_zip() -> bytes:
    table = pd.DataFrame(
        {
            "NameDeposit": ["Uno", "Dos"],
            "Subtype": ["Carlin", "Chinese"],
            "AuToGrade": [2.0, 4.0],
            "AgToGrade": [0.0, 1.0],
            "TotalTonnage": [5.0, 3.0],
            "GeochemicalIndicators": ["Au, As", "Au, Sb"],
        }
    )
    xlsx = io.BytesIO()
    table.to_excel(xlsx, index=False)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr(SEDIMENT_HOSTED_MEMBER, xlsx.getvalue())
    return buffer.getvalue()


def _pink_sheet() -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Monthly Prices"
    for _ in range(4):
        ws.append(["título"])
    ws.append([None, "Gold", "Silver"])
    ws.append([None, "($/troy oz)", "($/troy oz)"])
    for p in pd.period_range("2025-01", "2026-11", freq="M"):
        ws.append([f"{p.year}M{p.month:02d}", 3000.0, 30.0])
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _repo(tmp_path: Path) -> Path:
    root = tmp_path
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    configs = root / "configs"
    (configs / "external").mkdir(parents=True)
    shutil.copy(REPO / "configs" / "project.yaml", configs / "project.yaml")
    shutil.copy(REPO / "configs" / "silver.yaml", configs / "silver.yaml")
    (configs / "eda.yaml").write_text(
        "elements: [au_ppb, ag_ppm]\ncensored:\n  factor: 0.5\n  sensitivity_factors: [0.5]\n"
        "declustering:\n  cell_sizes_m: [5, 10, 20]\n  n_offsets: 3\n  anisotropy_z: 1.0\n"
        "capping:\n  default_percentile: 99.0\nmin_samples: 20\nupper_limit_ppm: 10000\n",
        encoding="utf-8",
    )
    (configs / "contrast.yaml").write_text(
        "sources:\n"
        + "".join(
            f"  - {{name: {s.name}, url: '{s.url}', filename: {s.filename}, "
            f"citation: '{s.citation}'}}\n"
            for s in SOURCES
        )
        + "cutoff_gpt: 0.5\ncutoff_sensitivity_gpt: [0.5]\n"
        "au_skarn_csv: configs/external/skarn.csv\nprice_windows_years: [1]\n",
        encoding="utf-8",
    )
    (configs / "external" / "skarn.csv").write_text(_skarn_csv(), encoding="utf-8")
    gold = root / "data" / "03_gold"
    gold.mkdir(parents=True)
    _merged().to_parquet(gold / "intervals_merged.parquet")
    _caps().to_parquet(gold / "grade_caps.parquet")
    _eda_stats().to_parquet(gold / "eda_stats.parquet")
    payload = {"sed.zip": _sediment_zip(), "b.pdf": b"%PDF", "pink.xlsx": _pink_sheet()}
    download_sources(
        SOURCES,
        root / "data" / "external",
        fetch=lambda url: payload[url.rsplit("/", 1)[1]],
        today=date(2026, 12, 17),
    )
    return root


def test_write_contrast_writes_outputs(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    assert main(["--root", str(root)]) == 0
    assert (root / "data" / "03_gold" / f"{POSITIONS_TABLE}.parquet").is_file()
    prices = pd.read_parquet(root / "data" / "03_gold" / f"{PRICES_TABLE}.parquet")
    assert len(prices) == 23
    text = (root / "reports" / REPORT_NAME).read_text(encoding="utf-8")
    assert DISCLAIMER in text


def test_write_contrast_refuses_modified_external(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _repo(tmp_path)
    (root / "data" / "external" / "pink.xlsx").write_bytes(b"otro")
    assert main(["--root", str(root)]) == 1
    assert "worldbank_pink_sheet" in capsys.readouterr().err
    assert not (root / "reports" / REPORT_NAME).exists()


def test_write_contrast_requires_eda_tables(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _repo(tmp_path)
    (root / "data" / "03_gold" / "grade_caps.parquet").unlink()
    assert main(["--root", str(root)]) == 1
    assert "grade_caps" in capsys.readouterr().err

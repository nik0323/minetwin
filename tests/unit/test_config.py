"""Pruebas de la carga de configuración (`configs/*.yaml` → modelos Pydantic)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from minetwin.config import (
    ProjectConfig,
    find_project_root,
    load_composites_config,
    load_contrast_config,
    load_densities_config,
    load_domains_config,
    load_economics_config,
    load_eda_config,
    load_geomet_config,
    load_ik_config,
    load_ingest_config,
    load_kriging_config,
    load_mine_plan_config,
    load_ml_config,
    load_prices_config,
    load_project_config,
    load_resources_config,
    load_sgs_config,
    load_silver_config,
    load_solids_config,
    load_validation_config,
    load_variography_config,
)
from minetwin.geology.domains import load_domain_mapping

VALID_YAML = """\
name: minetwin
seed: 42
crs: null
paths:
  raw: data/00_raw
  bronze: data/01_bronze
  silver: data/02_silver
  gold: data/03_gold
  models: data/04_models
  quarantine: data/quarantine
  public: data/public
  reports: reports
  raw_manifest: data/raw_manifest.json
logging:
  level: INFO
  format: json
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "project.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_valid_config(tmp_path: Path) -> None:
    cfg = load_project_config(write(tmp_path, VALID_YAML))
    assert isinstance(cfg, ProjectConfig)
    assert cfg.name == "minetwin"
    assert cfg.seed == 42
    assert cfg.crs is None
    assert cfg.paths.raw == Path("data/00_raw")
    assert cfg.logging.level == "INFO"
    assert cfg.logging.format == "json"


def test_config_is_immutable(tmp_path: Path) -> None:
    cfg = load_project_config(write(tmp_path, VALID_YAML))
    with pytest.raises(ValidationError):
        cfg.seed = 1  # type: ignore[misc]


def test_unknown_key_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="extra"):
        load_project_config(write(tmp_path, VALID_YAML + "typo_key: 1\n"))


def test_negative_seed_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        load_project_config(write(tmp_path, VALID_YAML.replace("seed: 42", "seed: -1")))


def test_invalid_log_level_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        load_project_config(write(tmp_path, VALID_YAML.replace("level: INFO", "level: LOUD")))


def test_absolute_data_path_is_rejected(tmp_path: Path) -> None:
    text = VALID_YAML.replace("raw: data/00_raw", "raw: /abs/00_raw")
    with pytest.raises(ValidationError, match="relativa"):
        load_project_config(write(tmp_path, text))


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_project_config(tmp_path / "missing.yaml")


def test_non_mapping_yaml_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="mapeo"):
        load_project_config(write(tmp_path, "- a\n- b\n"))


def test_resolve_path_joins_project_root(tmp_path: Path) -> None:
    cfg = load_project_config(write(tmp_path, VALID_YAML))
    assert cfg.paths.resolve("silver", tmp_path) == tmp_path / "data" / "02_silver"


def test_resolve_raw_manifest_path(tmp_path: Path) -> None:
    cfg = load_project_config(write(tmp_path, VALID_YAML))
    expected = tmp_path / "data" / "raw_manifest.json"
    assert cfg.paths.resolve("raw_manifest", tmp_path) == expected


def test_find_project_root_walks_up(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    assert find_project_root(nested) == tmp_path


def test_find_project_root_fails_without_marker(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        find_project_root(tmp_path, marker="no_such_marker.toml")


INGEST_YAML = """\
missing_sentinels: [-99]
tables:
  collar: Collars.csv
  assay: sub/Assays.csv
"""


def test_load_ingest_config(tmp_path: Path) -> None:
    path = tmp_path / "ingest.yaml"
    path.write_text(INGEST_YAML, encoding="utf-8")
    cfg = load_ingest_config(path)
    assert cfg.missing_sentinels == (-99.0,)
    assert cfg.tables == {"collar": "Collars.csv", "assay": "sub/Assays.csv"}


@pytest.mark.parametrize(
    "bad",
    [
        "missing_sentinels: []\ntables:\n  Collar: a.csv\n",  # nombre no snake_case
        "missing_sentinels: []\ntables:\n  a: x.csv\n  b: x.csv\n",  # archivo repetido
        "missing_sentinels: []\ntables:\n  a: ../x.csv\n",  # ruta que sale de 00_raw
        "missing_sentinels: []\ntables: {}\n",  # sin tablas
    ],
)
def test_invalid_ingest_config_is_rejected(tmp_path: Path, bad: str) -> None:
    path = tmp_path / "ingest.yaml"
    path.write_text(bad, encoding="utf-8")
    with pytest.raises(ValidationError):
        load_ingest_config(path)


def test_repository_ingest_yaml_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_ingest_config(root / "configs" / "ingest.yaml")
    assert set(cfg.tables) == {"collar", "survey", "assay", "lithology", "domain_codification"}


SILVER_YAML = """\
coordinates: {x: eastwest_decimal, y: northsouth_decimal, z: elevation}
au_detection_limit_ppb: 5.0
interval_tolerance_m: 0.001
length_tolerance_m: 0.01
suspect_collars: {min_points: 5, tolerance_m: 0.01, exclude_from_estimation: true}
domain_mapping_csv: configs/domain_mapping.csv
positive_dip_is_down: true
duplicate_samples_seed: 11
"""


def test_load_silver_config(tmp_path: Path) -> None:
    path = tmp_path / "silver.yaml"
    path.write_text(SILVER_YAML, encoding="utf-8")
    cfg = load_silver_config(path)
    assert cfg.coordinates.x == "eastwest_decimal"
    assert cfg.au_detection_limit_ppb == 5.0
    assert cfg.suspect_collars.min_points == 5
    assert cfg.suspect_collars.exclude_from_estimation is True


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("au_detection_limit_ppb: 5.0", "au_detection_limit_ppb: 0"),
        ("interval_tolerance_m: 0.001", "interval_tolerance_m: -1"),
        ("min_points: 5", "min_points: 2"),
        ("z: elevation}", "z: eastwest_decimal}"),  # columna repetida
        ("configs/domain_mapping.csv", "/abs/domain_mapping.csv"),  # ruta absoluta
    ],
)
def test_invalid_silver_config_is_rejected(tmp_path: Path, old: str, new: str) -> None:
    path = tmp_path / "silver.yaml"
    path.write_text(SILVER_YAML.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_silver_config(path)


def test_repository_silver_yaml_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_silver_config(root / "configs" / "silver.yaml")
    assert cfg.au_detection_limit_ppb > 0
    assert cfg.suspect_collars.exclude_from_estimation  # decisión del usuario (ADR-033)


def test_repository_project_yaml_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_project_config(root / "configs" / "project.yaml")
    assert cfg.name == "minetwin"


EDA_YAML = """\
elements: [au_ppb, ag_ppm]
censored:
  factor: 0.5
  sensitivity_factors: [0.0, 0.5, 1.0]
declustering:
  cell_sizes_m: [10, 50, 100]
  n_offsets: 5
  anisotropy_z: 0.5
capping:
  default_percentile: 99.0
  percentile_by_domain: {Breccia: 99.5}
min_samples: 20
upper_limit_ppm: 10000
"""


def test_load_eda_config(tmp_path: Path) -> None:
    path = tmp_path / "eda.yaml"
    path.write_text(EDA_YAML, encoding="utf-8")
    cfg = load_eda_config(path)
    assert cfg.elements == ("au_ppb", "ag_ppm")
    assert cfg.declustering.cell_sizes_m == (10.0, 50.0, 100.0)
    assert cfg.capping.percentile_for("Breccia") == 99.5
    assert cfg.capping.percentile_for("Skarn") == 99.0


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("factor: 0.5", "factor: 1.5"),
        ("sensitivity_factors: [0.0, 0.5, 1.0]", "sensitivity_factors: [0.0, 1.0]"),  # sin factor
        ("sensitivity_factors: [0.0, 0.5, 1.0]", "sensitivity_factors: [0.5, 2.0]"),
        ("sensitivity_factors: [0.0, 0.5, 1.0]", "sensitivity_factors: [0.5, 0.5]"),
        ("cell_sizes_m: [10, 50, 100]", "cell_sizes_m: []"),
        ("cell_sizes_m: [10, 50, 100]", "cell_sizes_m: [0, 50]"),
        ("default_percentile: 99.0", "default_percentile: 100"),
        ("{Breccia: 99.5}", "{Breccia: 0}"),
        ("elements: [au_ppb, ag_ppm]", "elements: [au_ppb, Ag]"),
        ("min_samples: 20", "min_samples: 5"),
        ("upper_limit_ppm: 10000", "upper_limit_ppm: 0"),
    ],
)
def test_invalid_eda_config_is_rejected(tmp_path: Path, old: str, new: str) -> None:
    path = tmp_path / "eda.yaml"
    path.write_text(EDA_YAML.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_eda_config(path)


def test_repository_eda_yaml_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_eda_config(root / "configs" / "eda.yaml")
    assert "au_ppb" in cfg.elements


CONTRAST_YAML = """\
sources:
  - {name: a, url: "https://example.org/a.zip", filename: a.zip, citation: "Autor A, 2014"}
  - {name: b, url: "https://example.org/b.xlsx", filename: b.xlsx, citation: "Autor B"}
cutoff_gpt: 0.5
cutoff_sensitivity_gpt: [0.3, 0.5, 1.0]
au_skarn_csv: configs/external/skarn.csv
"""


def test_load_contrast_config(tmp_path: Path) -> None:
    path = tmp_path / "contrast.yaml"
    path.write_text(CONTRAST_YAML, encoding="utf-8")
    cfg = load_contrast_config(path)
    assert [s.name for s in cfg.sources] == ["a", "b"]
    assert cfg.cutoff_gpt == 0.5
    assert cfg.au_skarn_csv == Path("configs/external/skarn.csv")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("cutoff_gpt: 0.5", "cutoff_gpt: 0.7"),  # no está en la sensibilidad
        ("cutoff_gpt: 0.5", "cutoff_gpt: 0"),
        ("name: b,", "name: a,"),  # nombres repetidos
        ("filename: b.xlsx", "filename: ../b.xlsx"),
        ("au_skarn_csv: configs/external/skarn.csv", "au_skarn_csv: /abs/skarn.csv"),
        ("name: a,", "name: Fuente-A,"),
        ("[0.3, 0.5, 1.0]", "[-0.3, 0.5, 1.0]"),
    ],
)
def test_invalid_contrast_config_is_rejected(tmp_path: Path, old: str, new: str) -> None:
    path = tmp_path / "contrast.yaml"
    path.write_text(CONTRAST_YAML.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_contrast_config(path)


def test_repository_contrast_yaml_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_contrast_config(root / "configs" / "contrast.yaml")
    assert {s.name for s in cfg.sources} == {"usgs_sediment_hosted_au", "usgs_au_skarn"}
    assert cfg.cutoff_gpt in cfg.cutoff_sensitivity_gpt


PRICES_YAML = """\
primary:
  name: pink
  page: "https://example.org/markets"
  link_pattern: 'https://example\\.org/[^"]*/monthly\\.xlsx'
  filename: pink.xlsx
  citation: Banco Mundial
crosscheck:
  gold:
    name: cochilco_gold
    page: "https://example.org/historico"
    link_pattern: 'https://example\\.org/[^"]*oro[^"]*\\.xlsx'
    filename: oro.xlsx
    citation: Cochilco
windows_years: [1, 5]
max_months_behind: 2
crosscheck_window_years: 20
crosscheck_tolerance: 0.02
base_price:
  reference_years: 5
  tolerance: 0.1
schedule:
  cron: "0 12 5 * *"
  timezone: America/Santiago
"""


def test_load_prices_config(tmp_path: Path) -> None:
    path = tmp_path / "prices.yaml"
    path.write_text(PRICES_YAML, encoding="utf-8")
    cfg = load_prices_config(path)
    assert [s.name for s in cfg.sources] == ["pink", "cochilco_gold"]
    assert cfg.base_price.reference_years == 5


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("name: cochilco_gold", "name: pink"),  # nombres repetidos
        ("filename: oro.xlsx", "filename: pink.xlsx"),  # un archivo pisaría al otro
        ("  gold:", "  copper:"),  # metal sin serie principal
        ("reference_years: 5", "reference_years: 7"),  # no está en las ventanas
        ("windows_years: [1, 5]", "windows_years: [0, 5]"),
        ('page: "https://example.org/markets"', 'page: "http://example.org/markets"'),
        ("link_pattern: 'https://example\\.org/[^\"]*/m", "link_pattern: 'http://[^\"]*/m"),
        ("link_pattern: 'https://example\\.org/[^\"]*/m", "link_pattern: 'https://(/m"),
        ("timezone: America/Santiago", "timezone: America/Copiapo"),
        ("0 12 5 * *", "cada mes"),
    ],
)
def test_invalid_prices_config_is_rejected(tmp_path: Path, old: str, new: str) -> None:
    assert old in PRICES_YAML
    path = tmp_path / "prices.yaml"
    path.write_text(PRICES_YAML.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_prices_config(path)


def test_repository_prices_yaml_covers_both_metals() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_prices_config(root / "configs" / "prices.yaml")
    assert set(cfg.crosscheck) == {"gold", "silver"}


def test_external_path_defaults_to_data_external(tmp_path: Path) -> None:
    cfg = load_project_config(write(tmp_path, VALID_YAML))
    assert cfg.paths.resolve("external", tmp_path) == tmp_path / "data" / "external"


DOMAINS_YAML = """\
estimation_domains:
  BX: [Breccia]
  MB: [Marble, Carbonates]
contacts:
  bin_m: 2.0
  max_distance_m: 20.0
  near_m: 4.0
  hard_ratio: 0.7
  min_contrast: 1.5
  min_contacts: 10
  min_metres: 20.0
"""


def test_load_domains_config(tmp_path: Path) -> None:
    path = tmp_path / "domains.yaml"
    path.write_text(DOMAINS_YAML, encoding="utf-8")
    cfg = load_domains_config(path)
    assert cfg.estimation_domain_of() == {"Breccia": "BX", "Marble": "MB", "Carbonates": "MB"}
    assert cfg.contacts.near_m == 4.0


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("MB: [Marble, Carbonates]", "MB: [Marble, Breccia]"),  # litología en dos dominios
        ("MB: [Marble, Carbonates]", "mb: [Marble]"),  # código en minúsculas
        ("MB: [Marble, Carbonates]", "MB: []"),
        ("near_m: 4.0", "near_m: 20.0"),  # cerca debe ser menor que el máximo
        ("near_m: 4.0", "near_m: 3.0"),  # múltiplo de bin_m
        ("hard_ratio: 0.7", "hard_ratio: 1.5"),
        ("min_contrast: 1.5", "min_contrast: 0.9"),
        ("min_contacts: 10", "min_contacts: 0"),
        ("MB: [Marble, Carbonates]", "MB: [Marble, Marble]"),  # repetida dentro del grupo
    ],
)
def test_invalid_domains_config_is_rejected(tmp_path: Path, old: str, new: str) -> None:
    path = tmp_path / "domains.yaml"
    path.write_text(DOMAINS_YAML.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_domains_config(path)


def test_repository_domains_yaml_covers_every_lithological_domain() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_domains_config(root / "configs" / "domains.yaml")
    mapping = load_domain_mapping(root / "configs" / "domain_mapping.csv")
    assert set(cfg.estimation_domain_of()) == set(mapping["domain"])


SOLIDS_YAML = """\
cell_m: 20.0
cap_m: 30.0
mask_m: 60.0
kernel: linear
neighbors: 48
smoothing: 1.0
folds: 5
pad_m: 15.0
mesh_smoothing: 10
"""


def test_load_solids_config(tmp_path: Path) -> None:
    path = tmp_path / "solids.yaml"
    path.write_text(SOLIDS_YAML, encoding="utf-8")
    cfg = load_solids_config(path)
    assert cfg.cell_m == 20.0
    assert cfg.kernel == "linear"
    assert cfg.folds == 5


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("cell_m: 20.0", "cell_m: 0"),
        ("cap_m: 30.0", "cap_m: -1"),
        ("mask_m: 60.0", "mask_m: 10.0"),  # el volumen modelado debe cubrir al menos una celda
        ("kernel: linear", "kernel: gaussian"),  # núcleos con escala no se aceptan
        ("neighbors: 48", "neighbors: 2"),
        ("smoothing: 1.0", "smoothing: -0.5"),
        ("folds: 5", "folds: 1"),
        ("mesh_smoothing: 10", "mesh_smoothing: -1"),
        ("pad_m: 15.0", "pad_m: -1"),
        ("mesh_smoothing: 10", "mesh_smoothing: 10\nextra: 1"),
    ],
)
def test_invalid_solids_config_is_rejected(tmp_path: Path, old: str, new: str) -> None:
    path = tmp_path / "solids.yaml"
    path.write_text(SOLIDS_YAML.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_solids_config(path)


def test_repository_solids_yaml_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    assert load_solids_config(root / "configs" / "solids.yaml").folds >= 2


COMPOSITES_YAML = """\
lengths_m: [2.0, 4.0, 6.0]
default_length_m: 2.0
min_coverage: 0.5
min_length_fraction: 0.5
"""


def test_load_composites_config(tmp_path: Path) -> None:
    path = tmp_path / "composites.yaml"
    path.write_text(COMPOSITES_YAML, encoding="utf-8")
    cfg = load_composites_config(path)
    assert cfg.lengths_m == (2.0, 4.0, 6.0)
    assert cfg.table_name(4.0) == "composites_4m"
    assert cfg.table_name(2.5) == "composites_2.5m"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("lengths_m: [2.0, 4.0, 6.0]", "lengths_m: []"),
        ("lengths_m: [2.0, 4.0, 6.0]", "lengths_m: [2.0, 0.0]"),
        ("lengths_m: [2.0, 4.0, 6.0]", "lengths_m: [2.0, 2.0]"),
        ("default_length_m: 2.0", "default_length_m: 3.0"),  # debe estar en lengths_m
        ("min_coverage: 0.5", "min_coverage: 1.5"),
        ("min_length_fraction: 0.5", "min_length_fraction: -0.1"),
        ("min_length_fraction: 0.5", "min_length_fraction: 0.5\nextra: 1"),
    ],
)
def test_invalid_composites_config_is_rejected(tmp_path: Path, old: str, new: str) -> None:
    path = tmp_path / "composites.yaml"
    path.write_text(COMPOSITES_YAML.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_composites_config(path)


def test_repository_composites_yaml_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_composites_config(root / "configs" / "composites.yaml")
    assert cfg.default_length_m in cfg.lengths_m


def _variography_yaml(root: Path) -> str:
    return (root / "configs" / "variography.yaml").read_text(encoding="utf-8")


def test_repository_variography_yaml_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_variography_config(root / "configs" / "variography.yaml")
    assert cfg.variable == "au_ppb_cap"
    assert cfg.normal_score_variable == "au_ppb_cap_ns"
    assert cfg.directions.azimuth_step_deg == 15.0


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("max_lag_m: 200.0", "max_lag_m: 205.0"),  # no es múltiplo de lag_m
        ("max_lag_m: 200.0", "max_lag_m: 10.0"),  # una sola clase
        ("downhole_max_lag_m: 40.0", "downhole_max_lag_m: 41.0"),
        ("azimuth_step_deg: 15.0", "azimuth_step_deg: 25.0"),  # no divide 180
        ("selection_max_lag_m: 100.0", "selection_max_lag_m: 300.0"),
        ("angle_tolerance_deg: 22.5", "angle_tolerance_deg: 95.0"),
        ("min_samples: 300", "min_samples: 300\nextra: 1"),
        ("sill_band: [0.8, 1.2]", "sill_band: [1.1, 1.2]"),  # el mínimo debe ser ≤ 1
        ("sill_band: [0.8, 1.2]", "sill_band: [0.8, 0.9]"),  # el máximo debe ser ≥ 1
    ],
)
def test_invalid_variography_config_is_rejected(tmp_path: Path, old: str, new: str) -> None:
    root = find_project_root(Path(__file__).parent)
    text = _variography_yaml(root)
    assert old in text
    path = tmp_path / "variography.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_variography_config(path)


def _kriging_yaml(root: Path) -> str:
    return (root / "configs" / "kriging.yaml").read_text(encoding="utf-8")


def test_repository_kriging_yaml_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_kriging_config(root / "configs" / "kriging.yaml")
    assert cfg.variable == "au_ppb_cap"
    assert cfg.block_size_m == (10.0, 10.0, 5.0)
    assert cfg.discretization == (3, 3, 2)
    assert cfg.search.max_samples == 24


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("min_samples: 4", "min_samples: 30"),  # más que el máximo
        ("max_per_octant: 4", "max_per_octant: 0"),
        ("candidates: 96", "candidates: 10"),  # menos que el máximo
        ("block_size_m: [10.0, 10.0, 5.0]", "block_size_m: [10.0, 0.0, 5.0]"),
        ("discretization: [3, 3, 2]", "discretization: [3, 0, 2]"),
        ("max_radius_m: 200.0", "max_radius_m: -1.0"),
        ("batch_blocks: 20000", "batch_blocks: 20000\nextra: 1"),
    ],
)
def test_invalid_kriging_config_is_rejected(tmp_path: Path, old: str, new: str) -> None:
    root = find_project_root(Path(__file__).parent)
    text = _kriging_yaml(root)
    assert old in text
    path = tmp_path / "kriging.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_kriging_config(path)


def _validation_yaml(root: Path) -> str:
    return (root / "configs" / "validation.yaml").read_text(encoding="utf-8")


def test_repository_validation_yaml_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_validation_config(root / "configs" / "validation.yaml")
    assert cfg.crossval.schemes == ("hole", "pad")
    assert 24 in cfg.qkna.max_samples
    assert cfg.swaths.width_vertical_m == 10.0


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("global_tolerance: 0.05", "global_tolerance: 0.0"),
        ("schemes: [hole, pad]", "schemes: [hole, random]"),  # nada de validación aleatoria
        ("schemes: [hole, pad]", "schemes: []"),
        ("max_samples: [8, 12, 16, 24, 32, 48]", "max_samples: [0, 12]"),
        ("slope_threshold: 0.8", "slope_threshold: 1.5"),
        ("z_variance_band: [0.5, 2.0]", "z_variance_band: [1.2, 2.0]"),
        ("min_blocks: 20", "min_blocks: 20\n  extra: 1"),
    ],
)
def test_invalid_validation_config_is_rejected(tmp_path: Path, old: str, new: str) -> None:
    root = find_project_root(Path(__file__).parent)
    text = _validation_yaml(root)
    assert old in text
    path = tmp_path / "validation.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_validation_config(path)


def test_repository_ik_yaml_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_ik_config(root / "configs" / "ik.yaml")
    assert len(cfg.probabilities) == 9
    assert cfg.min_cutoffs == 7


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("probabilities: [0.1, 0.2,", "probabilities: [0.3, 0.2,"),  # no creciente
        ("0.8, 0.9]", "0.8, 1.0]"),  # fuera de (0, 1)
        ("min_cutoffs: 7", "min_cutoffs: 10"),
        ("tie_fraction: 0.1", "tie_fraction: 0.0"),
    ],
)
def test_invalid_ik_config_is_rejected(tmp_path: Path, old: str, new: str) -> None:
    root = find_project_root(Path(__file__).parent)
    text = (root / "configs" / "ik.yaml").read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "ik.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_ik_config(path)


def test_repository_sgs_yaml_is_valid() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_sgs_config(root / "configs" / "sgs.yaml")
    assert cfg.realizations == 100
    assert cfg.nodes_per_block == (2, 2, 1)
    assert cfg.validation.realizations == 10


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("realizations: 100", "realizations: 0"),
        ("nodes_per_block: [2, 2, 1]", "nodes_per_block: [2, 0, 1]"),
        ("upper_tail_factor: 1.2", "upper_tail_factor: 0.9"),
        ("lower_tail: 0.0", "lower_tail: -1.0"),
        ("variance_band: [0.8, 1.2]", "variance_band: [1.1, 1.2]"),
        ("sample_nodes: 20000", "sample_nodes: 5"),
    ],
)
def test_invalid_sgs_config_is_rejected(tmp_path: Path, old: str, new: str) -> None:
    root = find_project_root(Path(__file__).parent)
    text = (root / "configs" / "sgs.yaml").read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "sgs.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_sgs_config(path)


def test_densities_cover_every_estimation_domain() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_densities_config(root / "configs" / "densities.yaml")
    domains = load_domains_config(root / "configs" / "domains.yaml")
    assert set(cfg.densities) == set(domains.estimation_domains)


def test_repository_resources_yaml_is_valid_and_has_the_project_cutoff() -> None:
    root = find_project_root(Path(__file__).parent)
    cfg = load_resources_config(root / "configs" / "resources.yaml")
    assert load_contrast_config(root / "configs" / "contrast.yaml").cutoff_gpt in cfg.cutoffs_gpt
    c = cfg.classification
    assert c.measured.max_error == c.indicated.max_error == 0.15


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("densities", "BX: 2.65", "BX: 0.5"),
        ("densities", "sensitivity: 0.10", "sensitivity: 0.0"),
        ("resources", "max_spacing_m: 25.0", "max_spacing_m: 60.0"),
        ("resources", "search_m: 150.0", "search_m: 40.0"),
        ("resources", "inferred_max_distance_m: 50.0", "inferred_max_distance_m: 200.0"),
        ("resources", "confidence: 0.90", "confidence: 1.0"),
        ("resources", "cutoffs_gpt: [0.0, 0.1,", "cutoffs_gpt: [0.2, 0.1,"),
    ],
)
def test_invalid_resources_configs_are_rejected(
    tmp_path: Path, name: str, old: str, new: str
) -> None:
    root = find_project_root(Path(__file__).parent)
    text = (root / "configs" / f"{name}.yaml").read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / f"{name}.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    load = load_densities_config if name == "densities" else load_resources_config
    with pytest.raises(ValidationError):
        load(path)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("minimum: 0.60", "minimum: 0.95"),
        ("case_by_case_pct: 1.0", "case_by_case_pct: 0.1"),
        ("slope_sensitivity: [0.0, 0.05, 0.10,", "slope_sensitivity: [0.0, 0.05, 0.12,"),
        ("slope_sensitivity: [0.0, 0.05,", "slope_sensitivity: [0.05, 0.0,"),
        ("arsenic_bins_ppm: [0.0,", "arsenic_bins_ppm: [10.0,"),
    ],
)
def test_geomet_yaml_is_valid_and_rejects_inconsistencies(
    tmp_path: Path, old: str, new: str
) -> None:
    source = find_project_root(Path(__file__).parent) / "configs" / "geomet.yaml"
    assert load_geomet_config(source).variable == "as_ppm_cap"
    text = source.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "geomet.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_geomet_config(path)


@pytest.mark.parametrize(
    ("old", "new", "match"),
    [
        ("price_usd_oz: 2750.0", "price_usd_oz: 5.0", "refinación"),
        ("slope_deg: 45.0", "slope_deg: 90.0", "less than 90"),
        ("payable: 0.90", "payable: 1.2", "less than or equal to 1"),
        ("slope_deg: [40.0,", "slope_deg: [45.0,", "incluye el vigente"),
        ("cost_factor: [0.8, 1.2]", "cost_factor: [0.8, 0.8]", "repite un valor"),
    ],
)
def test_economics_yaml_is_valid_and_rejects_inconsistencies(
    tmp_path: Path, old: str, new: str, match: str
) -> None:
    source = find_project_root(Path(__file__).parent) / "configs" / "economics.yaml"
    assert load_economics_config(source).pit.block_factor == (2, 2, 2)
    text = source.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "economics.yaml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(ValidationError, match=match):
        load_economics_config(path)


@pytest.mark.parametrize(
    ("old", "new", "match"),
    [
        ("[0.30, 0.35,", "[0.35, 0.30,", "creciente"),
        ("0.95, 1.00,", "0.95,", "incluir 1"),
        ("[0.0, 2.5,", "[1.0, 2.5,", "partir en 0"),
        ("horizon_years: 5", "horizon_years: 20", "superar horizon_years"),
        ("plant_mt_y: [3.5, 7.0]", "plant_mt_y: [3.5, 5.0]", "repite un valor"),
        ("max_benches_y: [6, 20]", "max_benches_y: [6, 10]", "repite un valor"),
    ],
)
def test_mine_plan_yaml_is_valid_and_rejects_inconsistencies(
    tmp_path: Path, old: str, new: str, match: str
) -> None:
    source = find_project_root(Path(__file__).parent) / "configs" / "mine_plan.yaml"
    assert 1.0 in load_mine_plan_config(source).nested.revenue_factors
    text = source.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "mine_plan.yaml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(ValidationError, match=match):
        load_mine_plan_config(path)


@pytest.mark.parametrize(
    ("old", "new", "match"),
    [
        ("folds: 10", "folds: 1", "folds"),
        ("elements: [ag_ppm_cap,", "elements: [au_ppb_cap,", "target"),
        ("buffers_m: [50.0, 100.0,", "buffers_m: [100.0, 50.0,", "buffers_m"),
        ("rich_blocks: 3", "rich_blocks: 0", "rich_blocks"),
        ("max_logged_probability: 0.1", "max_logged_probability: 0.8", "superar"),
        ("injected_share: 0.01", "injected_share: 0.6", "injected_share"),
        ("[au_ppb, ag_ppm, as_ppm, cu_ppm, zn_ppm]", "[au_ppb, ag_ppm]", "au_ppb, as_ppm y cu_ppm"),
    ],
)
def test_ml_yaml_is_valid_and_rejects_inconsistencies(
    tmp_path: Path, old: str, new: str, match: str
) -> None:
    source = find_project_root(Path(__file__).parent) / "configs" / "ml.yaml"
    assert load_ml_config(source).cv.block_m == 200.0
    text = source.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "ml.yaml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(ValidationError, match=match):
        load_ml_config(path)

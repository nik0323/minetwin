"""Proyecto sintético mínimo para correr el pipeline completo (Dagster y DVC)."""

import shutil
from pathlib import Path

from minetwin.config import load_contrast_config, load_ingest_config
from minetwin.io.manifest import build_manifest, write_manifest
from tests.fixtures.grinding_data import register_fake_grinding
from tests.fixtures.plant_data import register_fake_plant
from tests.fixtures.public_sources import register_fake_sources

ROOT = Path(__file__).resolve().parents[2]
CSV_BY_TABLE = {
    "collar": (
        "HOLE_NUMBER,northsouth_decimal,eastwest_decimal,elevation\n"
        "05QD-179  ,2534802.48,6713823.27,2033.06\n"
        "08QD-200,2534900,6713900,2040\n"
    ),
    "survey": (
        "HOLE_NUMBER,DEPTH,azimuth_decimal,dip_decimal\n"
        "05QD-179,0,228,-60\n08QD-200,0,90,-45\n07QD-459,0,NULL,NULL\n"
    ),
    "assay": (
        "HOLE_NUMBER;depth_from;depth_to;Length;Ag_ppm_Lab;Au_ppb_Lab;As_ppm_Lab;Cu_ppm_Lab;"
        "Zn_ppm_Lab;SAMPLE_NUMBER\n"
        "05QD-179;0;2;2;-99;5;10;3;-99;S1\n"
        "05QD-179;2;4;2;1.5;2500;800;12;40;S2\n"
        "08QD-200;0;2;2;2;120;55;8;9;S3\n"
    ),
    "lithology": (
        "HOLE_NUMBER,depth_from,depth_to,rock_type,short_description,Rock_Domain,Rock_Code,,\n"
        "05QD-179,0,5,MRBX,Marble Breccia,,13,,\n"
        "08QD-200,0,3,QDP,Quartz diorte porphy,QDP,7,,\n"
    ),
    "domain_codification": "short_description,DOMAINS\n,Marble\n",
}


def make_project(root: Path) -> Path:
    """Copia los `configs/` del repo y crea un `data/00_raw` mínimo con su manifiesto."""
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    shutil.copytree(ROOT / "configs", root / "configs")
    ingest = load_ingest_config(root / "configs" / "ingest.yaml")
    raw = root / "data" / "00_raw"
    raw.mkdir(parents=True)
    for table, file in ingest.tables.items():
        (raw / file).write_text(CSV_BY_TABLE[table], encoding="utf-8")
    write_manifest(build_manifest(raw), root / "data" / "raw_manifest.json")
    contrast = load_contrast_config(root / "configs" / "contrast.yaml")
    register_fake_sources(root / "data" / "external", contrast.sources)
    register_fake_plant(root)
    register_fake_grinding(root)
    return root

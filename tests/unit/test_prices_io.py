"""Pruebas de la ingesta de precios: descarga segura, tablas gold, avisos y reporte (tarea 6.4)."""

import json
import shutil
import zlib
from datetime import date
from pathlib import Path
from typing import IO
from xml.etree.ElementTree import ParseError

import pandas as pd
import pytest

from minetwin.config import (
    EconomicsConfig,
    PricesConfig,
    find_project_root,
    load_economics_config,
    load_prices_config,
)
from minetwin.economics import prices_io
from minetwin.economics.prices import read_cochilco
from minetwin.economics.prices_io import (
    REPORT_NAME,
    TABLES,
    PriceResult,
    PriceSourceError,
    build_price_report,
    find_link,
    main,
    price_status,
    read_prices,
    refresh_prices,
    result_frames,
    write_prices,
)
from minetwin.io.external import MANIFEST_NAME, verify_external
from tests.fixtures.public_sources import (
    GOLD_LINK,
    PINK_LINK,
    FakeWeb,
    cochilco_sheet,
    pink_sheet,
    register_fake_prices,
)

REPO = find_project_root(Path(__file__).parent)
CONFIG: PricesConfig = load_prices_config(REPO / "configs" / "prices.yaml")
ECONOMICS: EconomicsConfig = load_economics_config(REPO / "configs" / "economics.yaml")
FIRST, LATER = date(2026, 12, 5), date(2027, 1, 5)
PINK = CONFIG.primary.name


def manifest(external: Path) -> dict[str, dict[str, str]]:
    content: dict[str, dict[str, str]] = json.loads(
        (external / MANIFEST_NAME).read_text(encoding="utf-8")
    )
    return content


def result(web: FakeWeb, external: Path) -> PriceResult:
    refresh_prices(CONFIG, external, web, FIRST)
    return read_prices(CONFIG, external)


def test_find_link_takes_the_current_address() -> None:
    page = '<a href="https://a.org/x?b=1&amp;c=2/monthly.xlsx">'
    assert find_link(page, r'https://a\.org/[^"]*monthly\.xlsx') == (
        "https://a.org/x?b=1&c=2/monthly.xlsx"
    )
    with pytest.raises(ValueError, match="enlace"):
        find_link("<p>sitio en mantención</p>", r"https://a\.org/monthly\.xlsx")


def test_repository_patterns_choose_the_monthly_files(tmp_path: Path) -> None:
    refresh_prices(CONFIG, tmp_path, FakeWeb(CONFIG), FIRST)
    urls = {name: entry["url"] for name, entry in manifest(tmp_path).items()}
    assert urls[PINK] == PINK_LINK
    assert urls[CONFIG.crosscheck["gold"].name] == GOLD_LINK


def test_first_refresh_registers_every_source(tmp_path: Path) -> None:
    updates = refresh_prices(CONFIG, tmp_path, FakeWeb(CONFIG), FIRST)
    assert [u.status for u in updates] == ["updated"] * 3
    assert updates[0].last_month == pd.Timestamp("2026-11-01")
    assert verify_external(tmp_path) == []
    entry = manifest(tmp_path)[PINK]
    assert (entry["downloaded"], entry["checked"]) == ("2026-12-05", "2026-12-05")


def test_same_file_only_moves_the_checked_date(tmp_path: Path) -> None:
    web = FakeWeb(CONFIG)
    refresh_prices(CONFIG, tmp_path, web, FIRST)
    updates = refresh_prices(CONFIG, tmp_path, web, LATER)
    assert [u.status for u in updates] == ["unchanged"] * 3
    entry = manifest(tmp_path)[PINK]
    assert (entry["downloaded"], entry["checked"]) == ("2026-12-05", "2027-01-05")


def test_new_month_replaces_the_file_and_reports_revisions(tmp_path: Path) -> None:
    web = FakeWeb(CONFIG)
    refresh_prices(CONFIG, tmp_path, web, FIRST)
    web.pages[PINK_LINK] = pink_sheet(("2005-01", "2026-12"), silver=31.0)
    update = refresh_prices(CONFIG, tmp_path, web, LATER)[0]
    assert (update.status, update.new_months) == ("updated", 1)
    assert update.revised_months == 263  # la plata cambió en todos los meses ya publicados
    assert manifest(tmp_path)[PINK]["downloaded"] == "2027-01-05"


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"<html>mantencion</html>", "no se pudo leer"),
        (pink_sheet()[:2000], "no se pudo leer"),
        (pink_sheet(("2005-01", "2026-10")), "termina en 2026-10"),
        (pink_sheet(gold=-1.0), "precios"),
        (pink_sheet(gold=float("inf")), "precios"),
        (pink_sheet(("2015-01", "2026-12")), "pierde 120 meses"),
        (pink_sheet(("2005-01", "2026-12"), without_gold=("2010-03",)), "pierde 1 mes"),
        (pink_sheet(("2005-01", "2026-12"), repeated=("2026-12",)), "repetidos"),
        (pink_sheet(("2005-01", "2026-12"), repeated=("2010-03",)), "repetidos"),
    ],
)
def test_bad_primary_never_replaces_the_good_one(
    tmp_path: Path, content: bytes, reason: str
) -> None:
    web = FakeWeb(CONFIG)
    refresh_prices(CONFIG, tmp_path, web, FIRST)
    before = manifest(tmp_path)
    web.pages[PINK_LINK] = content
    with pytest.raises(PriceSourceError, match=reason):
        refresh_prices(CONFIG, tmp_path, web, LATER)
    assert manifest(tmp_path) == before
    assert verify_external(tmp_path) == []


def test_first_download_needs_every_average_window(tmp_path: Path) -> None:
    web = FakeWeb(CONFIG)
    web.pages[PINK_LINK] = pink_sheet(("2020-01", "2026-11"))
    with pytest.raises(PriceSourceError, match="10 años"):
        refresh_prices(CONFIG, tmp_path, web, FIRST)


@pytest.mark.parametrize("error", [ImportError("falta xlrd"), ParseError("xml roto"), zlib.error()])
def test_any_reading_failure_in_the_crosscheck_keeps_its_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    web = FakeWeb(CONFIG)
    refresh_prices(CONFIG, tmp_path, web, FIRST)

    def broken(file: Path | IO[bytes]) -> pd.DataFrame:
        if isinstance(file, Path):
            return read_cochilco(file)
        raise error

    monkeypatch.setattr(prices_io, "read_cochilco", broken)
    statuses = [u.status for u in refresh_prices(CONFIG, tmp_path, web, LATER)]
    assert statuses == ["unchanged", "failed", "failed"]
    assert verify_external(tmp_path) == []


def test_interrupted_download_leaves_the_previous_copy_valid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    web = FakeWeb(CONFIG)
    refresh_prices(CONFIG, tmp_path, web, FIRST)
    web.pages[PINK_LINK] = pink_sheet(("2005-01", "2026-12"))

    def killed(dest: Path, registry: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(prices_io, "write_registry", killed)
        with pytest.raises(KeyboardInterrupt):
            refresh_prices(CONFIG, tmp_path, web, LATER)
    assert verify_external(tmp_path) == []
    assert read_prices(CONFIG, tmp_path).prices["month"].max() == pd.Timestamp("2026-11-01")
    assert refresh_prices(CONFIG, tmp_path, web, LATER)[0].new_months == 1


def test_primary_offline_fails(tmp_path: Path) -> None:
    web = FakeWeb(CONFIG)
    del web.pages[CONFIG.primary.page]
    with pytest.raises(PriceSourceError, match=PINK):
        refresh_prices(CONFIG, tmp_path, web, FIRST)


def test_crosscheck_offline_keeps_its_copy_and_warns(tmp_path: Path) -> None:
    web = FakeWeb(CONFIG)
    refresh_prices(CONFIG, tmp_path, web, FIRST)
    del web.pages[GOLD_LINK]
    web.pages[PINK_LINK] = pink_sheet(("2005-01", "2026-12"))
    updates = {u.name: u for u in refresh_prices(CONFIG, tmp_path, web, LATER)}
    assert updates[PINK].status == "updated"
    failed = updates[CONFIG.crosscheck["gold"].name]
    assert failed.status == "failed"
    assert "sin conexión" in failed.error
    assert failed.last_month == pd.Timestamp("2024-12-01")


def test_crosscheck_offline_without_a_copy_fails(tmp_path: Path) -> None:
    web = FakeWeb(CONFIG)
    del web.pages[GOLD_LINK]
    with pytest.raises(PriceSourceError, match="cochilco"):
        refresh_prices(CONFIG, tmp_path, web, FIRST)


def test_damaged_local_copy_is_replaced(tmp_path: Path) -> None:
    web = FakeWeb(CONFIG)
    refresh_prices(CONFIG, tmp_path, web, FIRST)
    (tmp_path / manifest(tmp_path)[PINK]["filename"]).write_bytes(b"otro")
    assert refresh_prices(CONFIG, tmp_path, web, LATER)[0].status == "updated"
    assert verify_external(tmp_path) == []


def test_status_is_quiet_when_everything_matches(tmp_path: Path) -> None:
    status = price_status(result(FakeWeb(CONFIG), tmp_path), CONFIG, 3000.0, FIRST)
    assert status.months_behind == 1
    assert (status.up_to_date, status.crosscheck_ok, status.base_ok) == (True, True, True)
    assert status.base_gap == pytest.approx(0.0)


def test_status_warns_about_each_problem(tmp_path: Path) -> None:
    web = FakeWeb(CONFIG)
    web.pages[GOLD_LINK] = cochilco_sheet(2800.0)
    status = price_status(result(web, tmp_path), CONFIG, 2400.0, date(2027, 2, 1))
    assert (status.up_to_date, status.crosscheck_ok, status.base_ok) == (False, False, False)
    assert status.months_behind == 3
    assert status.max_difference == pytest.approx(3000 / 2800 - 1)
    assert status.base_gap == pytest.approx(2400 / 3000 - 1)


def test_status_without_common_months_is_not_ok(tmp_path: Path) -> None:
    web = FakeWeb(CONFIG)
    web.pages[GOLD_LINK] = cochilco_sheet(3000.0, ("1990-01", "1991-12"))
    assert not price_status(result(web, tmp_path), CONFIG, 3000.0, FIRST).crosscheck_ok


def test_report_states_sources_base_price_and_limits(tmp_path: Path) -> None:
    prices = result(FakeWeb(CONFIG), tmp_path)
    text = build_price_report(prices, CONFIG, ECONOMICS)
    assert "Ejercicio académico, no es un reporte conforme a JORC / NI 43-101 / CH 20.235" in text
    assert "2 750" in text
    assert "3 000" in text
    assert "nominales" in text
    assert "junio de 2025" in text  # la fuente cambió de fijación de Londres a precio spot
    assert "2024-12" in text
    assert prices.sources["sha256"].iloc[0][:12] in text
    assert text == build_price_report(prices, CONFIG, ECONOMICS)


def test_report_says_when_the_market_is_above_the_sensitivity(tmp_path: Path) -> None:
    prices = ECONOMICS.sensitivity.price_usd_oz
    web = FakeWeb(CONFIG)
    inside = build_price_report(result(web, tmp_path / "a"), CONFIG, ECONOMICS)
    web.pages[PINK_LINK] = pink_sheet(gold=max(prices) + 1)
    above = build_price_report(result(web, tmp_path / "b"), CONFIG, ECONOMICS)
    web.pages[PINK_LINK] = pink_sheet(gold=min(prices) - 1)
    below = build_price_report(result(web, tmp_path / "c"), CONFIG, ECONOMICS)
    assert "dentro del rango" in inside
    assert "sobre el caso más alto" in above
    assert "bajo el caso más bajo" in below


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "pyproject.toml").touch()
    (tmp_path / "configs").mkdir()
    for name in ("project.yaml", "prices.yaml", "economics.yaml"):
        shutil.copy(REPO / "configs" / name, tmp_path / "configs" / name)
    return tmp_path


def test_write_prices_writes_tables_and_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _repo(tmp_path)
    register_fake_prices(root / "data" / "external", CONFIG)
    assert main(["build", "--root", str(root)]) == 0
    assert "2026-11" in capsys.readouterr().out
    frames = result_frames(write_prices(root))
    for name, frame in zip(TABLES, frames, strict=True):
        written = pd.read_parquet(root / "data" / "03_gold" / f"{name}.parquet")
        assert list(written.columns) == list(frame.columns)
    assert (root / "reports" / REPORT_NAME).is_file()


def test_build_without_sources_asks_to_download(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["build", "--root", str(_repo(tmp_path))]) == 1
    assert "make prices" in capsys.readouterr().err


def test_download_command_uses_the_network_function(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root, web = _repo(tmp_path), FakeWeb(CONFIG)
    assert main(["download", "--root", str(root)], fetch=web) == 0
    assert PINK in capsys.readouterr().out
    del web.pages[GOLD_LINK]
    assert main(["download", "--root", str(root)], fetch=web) == 0
    assert "aviso" in capsys.readouterr().err
    del web.pages[PINK_LINK]
    assert main(["download", "--root", str(root)], fetch=web) == 1
    assert "error" in capsys.readouterr().err

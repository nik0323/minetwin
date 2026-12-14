"""Pruebas de los lectores robustos de CSV crudos (tarea 1.2; reglas Q1–Q3, Q15)."""

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from minetwin.io.readers import (
    RawTable,
    clean_cell,
    decode_bytes,
    detect_delimiter,
    normalize_header,
    parse_csv_text,
    read_raw_csv,
)

SENTINELS = frozenset({-99.0})


# --- decode_bytes --------------------------------------------------------------------------------


def test_decode_utf8() -> None:
    assert decode_bytes("Diorita cuarzosa, pórfido".encode()) == (
        "Diorita cuarzosa, pórfido",
        "utf-8",
    )


def test_decode_strips_bom() -> None:
    assert decode_bytes(b"\xef\xbb\xbfA,B\n") == ("A,B\n", "utf-8")


def test_decode_falls_back_to_cp1252() -> None:
    assert decode_bytes("Pórfido €".encode("cp1252")) == ("Pórfido €", "cp1252")


def test_decode_falls_back_to_latin1_for_undefined_cp1252_bytes() -> None:
    assert decode_bytes(b"\x81\xe9") == ("\x81é", "latin-1")


# --- detect_delimiter ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("header", "expected"),
    [("A,B,C", ","), ("A;B;C", ";"), ("A\tB", "\t"), ("A|B", "|"), ("A;B,C;D", ";")],
)
def test_detect_delimiter(header: str, expected: str) -> None:
    assert detect_delimiter(header) == expected


def test_detect_delimiter_fails_without_candidates() -> None:
    with pytest.raises(ValueError, match="separador"):
        detect_delimiter("SOLO_UNA_COLUMNA")


def test_detect_delimiter_fails_on_tie() -> None:
    with pytest.raises(ValueError, match="ambiguo"):
        detect_delimiter("A,B;C")


# --- normalize_header ----------------------------------------------------------------------------


def test_normalize_header_strips_names_blank_and_duplicates() -> None:
    names = [" HOLE_NUMBER ", "DOMAINS", "", "DOMAINS", " ", "DOMAINS"]
    assert normalize_header(names) == (
        "HOLE_NUMBER",
        "DOMAINS",
        "unnamed_2",
        "DOMAINS_2",
        "unnamed_4",
        "DOMAINS_3",
    )


def test_normalize_header_avoids_collision_with_existing_suffix() -> None:
    assert normalize_header(["A", "A_2", "A"]) == ("A", "A_2", "A_3")


# --- clean_cell ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("05QD-202                                          ", "05QD-202"),  # Q1
        ("  2.5 ", "2.5"),
        ("", None),
        ("   ", None),
        ("-99", None),  # Q3
        ("-99.0", None),
        (" -99.00 ", None),
        ("-9.9e1", None),
        ("-990", "-990"),
        ("-99.5", "-99.5"),
        ("05QD-202-037", "05QD-202-037"),
        ("nan", "nan"),
    ],
)
def test_clean_cell(raw: str, expected: str | None) -> None:
    assert clean_cell(raw, SENTINELS) == expected


def test_clean_cell_without_sentinels_keeps_minus_99() -> None:
    assert clean_cell("-99", frozenset()) == "-99"


@given(st.text())
def test_clean_cell_result_is_stripped_or_none(value: str) -> None:
    result = clean_cell(value, SENTINELS)
    assert result is None or (result == result.strip() and result != "")


# --- parse_csv_text ------------------------------------------------------------------------------


ASSAYS = (
    "HOLE_NUMBER;depth_from;depth_to;Ag_ppm_Lab;SAMPLE_NUMBER\r\n"
    "05QD-202     ;69;71;-99;05QD-202-037\r\n"
    "05QD-202     ;71;73;1.5;05QD-202-038\r\n"
)


def test_parse_semicolon_file_with_padding_and_sentinels() -> None:
    table = parse_csv_text(ASSAYS, missing_sentinels=SENTINELS)
    assert table.delimiter == ";"
    assert table.columns == ("HOLE_NUMBER", "depth_from", "depth_to", "Ag_ppm_Lab", "SAMPLE_NUMBER")
    assert table.rows == (
        ("05QD-202", "69", "71", None, "05QD-202-037"),
        ("05QD-202", "71", "73", "1.5", "05QD-202-038"),
    )
    assert table.line_numbers == (2, 3)


def test_parse_keeps_empty_unnamed_columns() -> None:
    text = "A,B,,\n1,2,,\n"
    table = parse_csv_text(text, missing_sentinels=SENTINELS)
    assert table.columns == ("A", "B", "unnamed_2", "unnamed_3")
    assert table.rows == (("1", "2", None, None),)


def test_parse_handles_quoted_delimiters() -> None:
    table = parse_csv_text('A,B\n1,"Brecha, mármol"\n', missing_sentinels=SENTINELS)
    assert table.rows == (("1", "Brecha, mármol"),)


def test_parse_skips_blank_lines_and_tracks_line_numbers() -> None:
    table = parse_csv_text("A,B\n1,2\n\n3,4\n\n", missing_sentinels=SENTINELS)
    assert table.rows == (("1", "2"), ("3", "4"))
    assert table.line_numbers == (2, 4)


def test_parse_rejects_ragged_rows() -> None:
    with pytest.raises(ValueError, match="línea 3"):
        parse_csv_text("A,B\n1,2\n1,2,3\n", missing_sentinels=SENTINELS)


def test_parse_rejects_empty_text() -> None:
    with pytest.raises(ValueError, match="vacío"):
        parse_csv_text("\n\n", missing_sentinels=SENTINELS)


def test_parse_header_only_gives_zero_rows() -> None:
    table = parse_csv_text("A,B\n", missing_sentinels=SENTINELS)
    assert table.rows == ()
    assert table.n_rows == 0


def test_column_accessor() -> None:
    table = parse_csv_text(ASSAYS, missing_sentinels=SENTINELS)
    assert table.column("Ag_ppm_Lab") == (None, "1.5")
    with pytest.raises(KeyError):
        table.column("no_existe")


# --- read_raw_csv --------------------------------------------------------------------------------


def test_read_raw_csv_records_encoding(tmp_path: Path) -> None:
    path = tmp_path / "litho.csv"
    path.write_bytes("A,B\n1,Pórfido\n".encode("cp1252"))
    table = read_raw_csv(path, missing_sentinels=SENTINELS)
    assert isinstance(table, RawTable)
    assert table.encoding == "cp1252"
    assert table.rows == (("1", "Pórfido"),)

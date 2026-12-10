"""Automated tests for the penguin ETL pipeline.

Most tests use tests/fixtures/sample_penguins.csv, an 8-row hand-made file
in which each row exercises one rule:

    row  species    island     body_mass_g  sex   expected outcome
    1    Adelie     Torgersen  3750         male    kept
    2    Adelie     Torgersen  3250         female  kept
    3    Adelie     Torgersen  NA           NA      rejected: missing body_mass_g
    4    Adelie     Dream      2975         NA      kept, sex -> "unknown"
    5    Gentoo     Biscoe     4500         female  kept
    6    Gentoo     Biscoe     5700         male    kept
    7    Chinstrap  Dream      abc          female  rejected: invalid body_mass_g
    8    Emperor    Dream      4000         male    rejected: invalid species

So 8 rows are read, 3 are rejected, 5 are written, and the summary has 3 groups
(see tests/fixtures/expected_summary.csv).
"""

import json
from pathlib import Path

import pandas as pd
import pytest

from penguin_etl.extract import REQUIRED_COLUMNS, extract
from penguin_etl.load import load
from penguin_etl.pipeline import run_pipeline
from penguin_etl.transform import (
    UNKNOWN_SEX,
    add_derived_fields,
    clean_records,
    summarize,
    transform,
)

TESTS_DIR = Path(__file__).parent
FIXTURES = TESTS_DIR / "fixtures"
SAMPLE_CSV = FIXTURES / "sample_penguins.csv"
EXPECTED_SUMMARY_CSV = FIXTURES / "expected_summary.csv"

REPO_ROOT = TESTS_DIR.parent
FULL_SAMPLE_CSV = REPO_ROOT / "data" / "penguins.csv"
FULL_EXPECTED_DIR = REPO_ROOT / "expected_output"

HEADER = ",".join(REQUIRED_COLUMNS)


def write_csv(tmp_path: Path, *rows: str) -> Path:
    """Write a small penguins CSV (standard header plus ``rows``) and return its path."""
    path = tmp_path / "input.csv"
    path.write_text("\n".join([HEADER, *rows]) + "\n")
    return path


# --------------------------------------------------------------------------
# 1. Extraction
# --------------------------------------------------------------------------


def test_extract_reads_all_rows_and_columns_as_raw_text():
    """The 8-row fixture yields 8 records with exactly the 8 expected columns,
    and values (including "NA") are returned unchanged as text."""
    df = extract(SAMPLE_CSV)

    assert len(df) == 8
    assert list(df.columns) == REQUIRED_COLUMNS
    first = df.iloc[0].to_dict()
    assert first == {
        "species": "Adelie",
        "island": "Torgersen",
        "bill_length_mm": "39.1",
        "bill_depth_mm": "18.7",
        "flipper_length_mm": "181",
        "body_mass_g": "3750",
        "sex": "male",
        "year": "2007",
    }
    assert df.loc[2, "body_mass_g"] == "NA"  # not converted to NaN yet


def test_extract_missing_column_raises_clear_error(tmp_path):
    """A file without the body_mass_g column is refused with a ValueError naming it."""
    path = tmp_path / "bad.csv"
    path.write_text("species,island\nAdelie,Dream\n")

    with pytest.raises(ValueError, match="body_mass_g"):
        extract(path)


def test_extract_missing_file_raises_file_not_found(tmp_path):
    """A path that does not exist raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        extract(tmp_path / "does_not_exist.csv")


# --------------------------------------------------------------------------
# 2. Transformation
# --------------------------------------------------------------------------


def test_transform_converts_types_and_grams_to_kilograms():
    """3750 g becomes the float 3750.0 and body_mass_kg 3.75; 2975 g -> 2.975 kg."""
    clean, _ = clean_records(extract(SAMPLE_CSV))
    enriched = add_derived_fields(clean)

    assert enriched["body_mass_g"].dtype == "float64"
    assert enriched["flipper_length_mm"].dtype == "float64"
    assert enriched.loc[0, "body_mass_g"] == 3750.0
    assert enriched.loc[0, "body_mass_kg"] == 3.75
    assert enriched.loc[0, "year"] == 2007
    dream = enriched[enriched["island"] == "Dream"].iloc[0]
    assert dream["body_mass_kg"] == 2.975
    # body_mass_kg is placed right after body_mass_g
    cols = list(enriched.columns)
    assert cols.index("body_mass_kg") == cols.index("body_mass_g") + 1


def test_transform_summary_has_correct_averages_per_group():
    """Adelie/Torgersen (3750 g, 3250 g) averages 3.5 kg; Gentoo/Biscoe
    (4500 g, 5700 g) averages 5.1 kg with flipper mean 220.5 mm."""
    result = transform(extract(SAMPLE_CSV))
    summary = result.summary.set_index(["species", "island"])

    assert list(summary.index) == [
        ("Adelie", "Dream"),
        ("Adelie", "Torgersen"),
        ("Gentoo", "Biscoe"),
    ]
    assert summary.loc[("Adelie", "Torgersen"), "penguin_count"] == 2
    assert summary.loc[("Adelie", "Torgersen"), "avg_body_mass_kg"] == 3.5
    assert summary.loc[("Adelie", "Torgersen"), "avg_flipper_length_mm"] == 188.0
    assert summary.loc[("Gentoo", "Biscoe"), "avg_body_mass_kg"] == 5.1
    assert summary.loc[("Gentoo", "Biscoe"), "avg_flipper_length_mm"] == 220.5
    assert summary.loc[("Gentoo", "Biscoe"), "avg_bill_length_mm"] == 48.0


# --------------------------------------------------------------------------
# 3. Invalid or missing data
# --------------------------------------------------------------------------


def test_missing_and_invalid_rows_are_rejected_with_reasons():
    """Row 3 (NA mass), row 7 (mass "abc") and row 8 (species "Emperor") are
    rejected with a reason each; the other 5 rows are kept."""
    clean, rejected = clean_records(extract(SAMPLE_CSV))

    assert len(clean) == 5
    assert list(rejected["reject_reason"]) == [
        "missing body_mass_g",
        "invalid body_mass_g: 'abc'",
        "invalid species: 'Emperor'",
    ]
    # Rejected rows keep their original text so they can be inspected/fixed.
    assert rejected.loc[1, "body_mass_g"] == "abc"


def test_missing_sex_defaults_to_unknown():
    """The Adelie/Dream penguin with sex "NA" is kept and its sex set to "unknown"."""
    clean, _ = clean_records(extract(SAMPLE_CSV))

    dream = clean[clean["island"] == "Dream"]
    assert len(dream) == 1
    assert dream.iloc[0]["sex"] == UNKNOWN_SEX
    assert set(clean["sex"]) == {"male", "female", UNKNOWN_SEX}


def test_negative_mass_is_rejected_but_missing_bill_is_kept(tmp_path):
    """A mass of -100 g is invalid and rejected; a row missing only its bill
    length is kept, with NaN for the bill and its mass still converted."""
    path = write_csv(
        tmp_path,
        "Gentoo,Biscoe,47.0,15.0,215,-100,male,2008",
        "Gentoo,Biscoe,,15.0,215,5000,female,2008",
    )
    clean, rejected = clean_records(extract(path))

    assert list(rejected["reject_reason"]) == ["invalid body_mass_g: '-100'"]
    assert len(clean) == 1
    assert pd.isna(clean.loc[0, "bill_length_mm"])
    assert clean.loc[0, "body_mass_g"] == 5000.0


def test_all_rows_invalid_gives_empty_outputs_not_a_crash(tmp_path):
    """If every row is rejected, the clean data and summary are empty (with
    the right columns) instead of raising an error."""
    path = write_csv(tmp_path, "Adelie,Dream,NA,NA,NA,NA,NA,2007")
    result = transform(extract(path))

    assert result.clean.empty
    assert result.summary.empty
    assert "avg_body_mass_kg" in result.summary.columns
    assert len(result.rejected) == 1


# --------------------------------------------------------------------------
# 4. Loading
# --------------------------------------------------------------------------


def test_load_writes_csv_files_with_expected_fields_and_values(tmp_path):
    """load() creates the three CSV files; the summary file has the expected
    columns and the Gentoo/Biscoe row reads back as 2 penguins, 5.1 kg."""
    result = transform(extract(SAMPLE_CSV))
    paths = load(result, tmp_path / "out")

    for path in paths.values():
        assert path.is_file()

    summary = pd.read_csv(paths["summary"])
    assert list(summary.columns) == [
        "species",
        "island",
        "penguin_count",
        "avg_body_mass_kg",
        "avg_flipper_length_mm",
        "avg_bill_length_mm",
    ]
    gentoo = summary[summary["species"] == "Gentoo"].iloc[0]
    assert gentoo["penguin_count"] == 2
    assert gentoo["avg_body_mass_kg"] == 5.1

    clean = pd.read_csv(paths["clean"])
    assert len(clean) == 5
    assert "body_mass_kg" in clean.columns
    assert clean.loc[0, "body_mass_kg"] == 3.75

    rejected = pd.read_csv(paths["rejected"])
    assert len(rejected) == 3
    assert "reject_reason" in rejected.columns


# --------------------------------------------------------------------------
# 5. Complete pipeline
# --------------------------------------------------------------------------


def test_complete_pipeline_on_fixture_matches_expected_summary(tmp_path):
    """Extract -> transform -> load on the 8-row fixture writes a summary
    identical to tests/fixtures/expected_summary.csv, and metrics report
    8 read / 3 rejected / 5 written."""
    out_dir = tmp_path / "out"
    metrics = run_pipeline(SAMPLE_CSV, out_dir)

    actual = pd.read_csv(out_dir / "summary_by_species_island.csv")
    expected = pd.read_csv(EXPECTED_SUMMARY_CSV)
    pd.testing.assert_frame_equal(actual, expected)

    assert metrics["records_read"] == 8
    assert metrics["records_rejected"] == 3
    assert metrics["records_written"] == 5
    assert metrics["summary_rows"] == 3
    saved = json.loads((out_dir / "run_metrics.json").read_text())
    assert saved["records_rejected"] == 3


def test_complete_pipeline_on_full_sample_matches_committed_expected_output(tmp_path):
    """Running on data/penguins.csv (344 rows) reproduces the committed files
    in expected_output/: 2 rows rejected, 342 written, 5 summary groups."""
    out_dir = tmp_path / "out"
    metrics = run_pipeline(FULL_SAMPLE_CSV, out_dir)

    assert metrics["records_read"] == 344
    assert metrics["records_rejected"] == 2
    assert metrics["records_written"] == 342

    for name in [
        "summary_by_species_island.csv",
        "penguins_clean.csv",
        "rejected_rows.csv",
    ]:
        actual = pd.read_csv(out_dir / name)
        expected = pd.read_csv(FULL_EXPECTED_DIR / name)
        pd.testing.assert_frame_equal(actual, expected, check_exact=False)

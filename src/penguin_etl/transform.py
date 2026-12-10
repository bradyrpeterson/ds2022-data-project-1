"""Transform stage: validate, clean, enrich, and summarize penguin records.

The stage is split into small functions so each rule can be tested alone:

1. ``clean_records``   - convert types, handle missing values, reject invalid rows.
2. ``add_derived_fields`` - add ``body_mass_kg`` (grams -> kilograms).
3. ``summarize``       - average measurements per species and island.

``transform`` runs all three in order and is what the pipeline calls.
"""

from dataclasses import dataclass

import pandas as pd

NUMERIC_COLUMNS = ["bill_length_mm", "bill_depth_mm", "flipper_length_mm", "body_mass_g"]
VALID_SPECIES = {"Adelie", "Chinstrap", "Gentoo"}
VALID_ISLANDS = {"Biscoe", "Dream", "Torgersen"}
VALID_SEXES = {"male", "female"}

# Text the source uses (or might use) to mean "no value".
MISSING_TOKENS = {"", "NA", "N/A", "NAN", "NULL", "NONE", "."}

# Default for a penguin whose sex was not recorded. The row is kept because
# sex is not needed for the species/island body-mass summary.
UNKNOWN_SEX = "unknown"

SUMMARY_COLUMNS = [
    "species",
    "island",
    "penguin_count",
    "avg_body_mass_kg",
    "avg_flipper_length_mm",
    "avg_bill_length_mm",
]


@dataclass
class TransformResult:
    """Everything the transform stage produces, handed to the load stage."""

    clean: pd.DataFrame  # one row per valid penguin, typed, with derived fields
    rejected: pd.DataFrame  # original raw rows plus a ``reject_reason`` column
    summary: pd.DataFrame  # one row per (species, island)


def _is_missing(value: str) -> bool:
    """Return True if a raw text value represents a missing measurement."""
    return str(value).strip().upper() in MISSING_TOKENS


def _to_number(value: str) -> float | None:
    """Parse a raw text value as a float; return None if missing or not numeric."""
    if _is_missing(value):
        return None
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def _rejection_reason(row: pd.Series) -> str | None:
    """Return why a raw row must be rejected, or None if it is usable.

    Rules, checked in order (the first failure is reported):
      * species and island must be one of the known values;
      * body_mass_g, the measurement being summarized, must be present,
        numeric, and greater than zero;
      * any other measurement that is present must be numeric and > 0.
        (A *missing* bill or flipper value is allowed; it is left as NaN and
        simply ignored by the averages.)
    """
    species = str(row["species"]).strip()
    island = str(row["island"]).strip()
    if species not in VALID_SPECIES:
        return f"invalid species: {species!r}"
    if island not in VALID_ISLANDS:
        return f"invalid island: {island!r}"

    mass_raw = row["body_mass_g"]
    if _is_missing(mass_raw):
        return "missing body_mass_g"
    mass = _to_number(mass_raw)
    if mass is None or mass <= 0:
        return f"invalid body_mass_g: {str(mass_raw).strip()!r}"

    for col in ["bill_length_mm", "bill_depth_mm", "flipper_length_mm"]:
        raw = row[col]
        if _is_missing(raw):
            continue
        number = _to_number(raw)
        if number is None or number <= 0:
            return f"invalid {col}: {str(raw).strip()!r}"

    return None


def clean_records(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split raw rows into typed clean rows and rejected rows.

    Clean rows get:
      * whitespace stripped from species and island;
      * numeric measurement columns converted to floats (missing -> NaN);
      * ``year`` converted to a nullable integer;
      * ``sex`` lower-cased, with a missing or unrecognized value set to
        ``"unknown"``.

    Rejected rows keep their original text values and gain a
    ``reject_reason`` column explaining why they were dropped.

    Returns:
        ``(clean, rejected)``. Both have a fresh 0..n-1 index.
    """
    reasons = raw.apply(_rejection_reason, axis=1)
    # apply() on an empty frame returns a DataFrame, not a Series; normalize.
    if not isinstance(reasons, pd.Series):
        reasons = pd.Series([None] * len(raw), index=raw.index, dtype=object)

    rejected = raw[reasons.notna()].copy()
    rejected["reject_reason"] = reasons[reasons.notna()]

    clean = raw[reasons.isna()].copy()
    clean["species"] = clean["species"].str.strip()
    clean["island"] = clean["island"].str.strip()
    for col in NUMERIC_COLUMNS:
        clean[col] = clean[col].map(_to_number).astype("float64")
    clean["year"] = pd.to_numeric(clean["year"].map(_to_number), errors="coerce").astype("Int64")

    sex = clean["sex"].str.strip().str.lower()
    clean["sex"] = sex.where(sex.isin(VALID_SEXES), UNKNOWN_SEX)

    return clean.reset_index(drop=True), rejected.reset_index(drop=True)


def add_derived_fields(clean: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of ``clean`` with ``body_mass_kg`` (body_mass_g / 1000, 3 dp) added.

    The new column is placed right after ``body_mass_g`` so related values sit
    together in the output file.
    """
    result = clean.copy()
    position = result.columns.get_loc("body_mass_g") + 1
    result.insert(position, "body_mass_kg", (result["body_mass_g"] / 1000).round(3))
    return result


def summarize(clean: pd.DataFrame) -> pd.DataFrame:
    """Average key measurements for each (species, island) group.

    Output columns: species, island, penguin_count, avg_body_mass_kg (3 dp),
    avg_flipper_length_mm (1 dp), avg_bill_length_mm (1 dp). Missing values are
    skipped in the averages. Rows are sorted by species, then island.
    """
    if clean.empty:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)

    summary = (
        clean.groupby(["species", "island"], as_index=False)
        .agg(
            penguin_count=("body_mass_kg", "size"),
            avg_body_mass_kg=("body_mass_kg", "mean"),
            avg_flipper_length_mm=("flipper_length_mm", "mean"),
            avg_bill_length_mm=("bill_length_mm", "mean"),
        )
        .sort_values(["species", "island"])
        .reset_index(drop=True)
    )
    summary["avg_body_mass_kg"] = summary["avg_body_mass_kg"].round(3)
    summary["avg_flipper_length_mm"] = summary["avg_flipper_length_mm"].round(1)
    summary["avg_bill_length_mm"] = summary["avg_bill_length_mm"].round(1)
    return summary[SUMMARY_COLUMNS]


def transform(raw: pd.DataFrame) -> TransformResult:
    """Run the full transform stage: clean -> add derived fields -> summarize."""
    clean, rejected = clean_records(raw)
    clean = add_derived_fields(clean)
    summary = summarize(clean)
    return TransformResult(clean=clean, rejected=rejected, summary=summary)

"""Extract stage: read the raw penguins CSV"""

from pathlib import Path

import pandas as pd

# Columns the rest of the pipeline relies on
REQUIRED_COLUMNS = [
    "species",
    "island",
    "bill_length_mm",
    "bill_depth_mm",
    "flipper_length_mm",
    "body_mass_g",
    "sex",
    "year",
]


def extract(path: str | Path) -> pd.DataFrame:
    """Read the penguins CSV at ``path`` and return its rows as raw strings.

    Every column is read as text (``dtype=str``) and pandas' automatic
    missing-value detection is switched off, so ``"NA"`` and empty fields
    arrive exactly as written in the file. Type conversion and missing-value
    handling are the transform stage's job, which keeps each stage testable
    on its own.

    Raises:
        FileNotFoundError: if ``path`` does not exist.
        ValueError: if any column in ``REQUIRED_COLUMNS`` is absent.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {path}")

    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df.columns = df.columns.str.strip()

    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Input file {path} is missing required columns: {missing}")

    return df

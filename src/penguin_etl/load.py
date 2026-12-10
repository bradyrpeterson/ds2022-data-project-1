"""Load stage: write the transform results to CSV files in the output directory."""

import json
from pathlib import Path

from penguin_etl.transform import TransformResult

# File names written inside the output directory.
CLEAN_FILE = "penguins_clean.csv"
SUMMARY_FILE = "summary_by_species_island.csv"
REJECTED_FILE = "rejected_rows.csv"
METRICS_FILE = "run_metrics.json"


def load(result: TransformResult, output_dir: str | Path) -> dict[str, Path]:
    """Save the clean rows, the summary, and the rejected rows as CSV files.

    The directory is created if needed. Missing values are written as empty
    fields.

    Returns:
        A mapping of ``"clean"``, ``"summary"`` and ``"rejected"`` to the path
        of each file written.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = {
        "clean": output_dir / CLEAN_FILE,
        "summary": output_dir / SUMMARY_FILE,
        "rejected": output_dir / REJECTED_FILE,
    }
    result.clean.to_csv(paths["clean"], index=False)
    result.summary.to_csv(paths["summary"], index=False)
    result.rejected.to_csv(paths["rejected"], index=False)
    return paths


def write_metrics(metrics: dict, output_dir: str | Path) -> Path:
    """Write run metrics (record counts, elapsed time) as pretty-printed JSON."""
    path = Path(output_dir) / METRICS_FILE
    path.write_text(json.dumps(metrics, indent=2) + "\n")
    return path

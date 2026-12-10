"""Pipeline entry point: run extract -> transform -> load and report metrics.

Usage (inside the container the defaults point at the mounted folders):

    python -m penguin_etl.pipeline --input /data/penguins.csv --output /output
"""

import argparse
import logging
import os
import sys
import time
from pathlib import Path

from penguin_etl.extract import extract
from penguin_etl.load import load, write_metrics
from penguin_etl.transform import transform

DEFAULT_INPUT = os.environ.get("INPUT_PATH", "/data/penguins.csv")
DEFAULT_OUTPUT = os.environ.get("OUTPUT_DIR", "/output")

logger = logging.getLogger("penguin_etl")


def run_pipeline(input_path: str | Path, output_dir: str | Path) -> dict:
    """Run all three ETL stages and return the run metrics.

    Metrics: records_read, records_rejected, records_written (clean rows),
    summary_rows, rejection reason counts, and elapsed_seconds. They are also
    saved to ``run_metrics.json`` in the output directory.
    """
    start = time.perf_counter()

    raw = extract(input_path)
    logger.info("Extract: read %d rows from %s", len(raw), input_path)

    result = transform(raw)
    logger.info(
        "Transform: %d clean rows, %d rejected, %d summary groups",
        len(result.clean),
        len(result.rejected),
        len(result.summary),
    )
    for _, row in result.rejected.iterrows():
        logger.info("  rejected: %s %s (%s)", row["species"], row["island"], row["reject_reason"])

    paths = load(result, output_dir)
    for name, path in paths.items():
        logger.info("Load: wrote %s -> %s", name, path)

    metrics = {
        "input_file": str(input_path),
        "records_read": len(raw),
        "records_rejected": len(result.rejected),
        "records_written": len(result.clean),
        "summary_rows": len(result.summary),
        "rejection_reasons": result.rejected["reject_reason"].value_counts().to_dict()
        if not result.rejected.empty
        else {},
        "elapsed_seconds": round(time.perf_counter() - start, 4),
    }
    metrics_path = write_metrics(metrics, output_dir)
    logger.info(
        "Done: read=%d rejected=%d written=%d summary_rows=%d elapsed=%.4fs (metrics -> %s)",
        metrics["records_read"],
        metrics["records_rejected"],
        metrics["records_written"],
        metrics["summary_rows"],
        metrics["elapsed_seconds"],
        metrics_path,
    )
    return metrics


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point. Returns a process exit code."""
    parser = argparse.ArgumentParser(description="Run the Palmer Penguins ETL pipeline.")
    parser.add_argument(
        "--input", default=DEFAULT_INPUT, help=f"input CSV path (default: {DEFAULT_INPUT})"
    )
    parser.add_argument(
        "--output", default=DEFAULT_OUTPUT, help=f"output directory (default: {DEFAULT_OUTPUT})"
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        run_pipeline(args.input, args.output)
    except (FileNotFoundError, ValueError) as exc:
        logger.error("Pipeline failed: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

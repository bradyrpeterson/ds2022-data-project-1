# Palmer Penguins ETL Pipeline

An extract–transform–load pipeline that is reproducible via Docker. It reads the Palmer Penguins CSV, cleans and checks each record, converts body mass from grams to kilograms, and saves the average body mass, flipper length and bill length for each species on each island. Everything runs inside one Docker container. Results are written to a host folder, so they are still there after the container exits.

## Extra credit completed

| Item | Evidence |
|---|---|
| **Run metrics** | Every run logs and saves the records read, rejected and written, plus the elapsed time, to `output/run_metrics.json`. See the example log under [Output](#output) and the committed example [`expected_output/run_metrics.json`](expected_output/run_metrics.json). |
| **Image published to GitHub Container Registry with a version tag** | [`ghcr.io/bradyrpeterson/penguin-etl:v1.0.0`](https://github.com/users/bradyrpeterson/packages/container/package/penguin-etl) is public and runs on Intel/AMD and Apple Silicon. To run it without cloning or building, see [Run the published image](#run-the-published-image-no-clone-or-build-needed). |
| **Cloud execution on AWS EC2**| The published image was run on an EC2 instance (`t3.micro`, Amazon Linux 2023), and the output was saved to a mounted folder on the instance. See [Cloud run (EC2)](#cloud-run-ec2) for the commands and screenshots. |

## Architecture

![Architecture diagram](assets/architecture.png)

| Stage | Code | What it does |
|---|---|---|
| Extract | `src/penguin_etl/extract.py` → `extract()` | Reads the CSV with every column as raw text and checks that the 8 required columns are present. If the file or a column is missing, it stops with a clear error. |
| Transform | `src/penguin_etl/transform.py` → `transform()` | `clean_records()` rejects invalid rows (with a reason), converts text to numbers and sets a missing sex to `"unknown"`. `add_derived_fields()` adds `body_mass_kg`. `summarize()` computes averages for each species and island. |
| Load | `src/penguin_etl/load.py` → `load()`, `write_metrics()` | Writes three CSV files and a JSON file of run metrics to the output folder. |
| Orchestration | `src/penguin_etl/pipeline.py` → `run_pipeline()`, `main()` | Runs the stages in order, logs counts, times the run, and handles the command-line arguments. |

## Data source

[Palmer Penguins](https://allisonhorst.github.io/palmerpenguins/) (`penguins.csv`): 344 penguins observed in the Palmer Archipelago, Antarctica, from 2007 to 2009. There are 8 columns: `species, island, bill_length_mm, bill_depth_mm, flipper_length_mm, body_mass_g, sex, year`. Missing values are written as `NA`. The full file, 344 rows and about 13 KB, is included as [`data/penguins.csv`](data/penguins.csv). No account or network access is needed.

- Downloaded from: <https://raw.githubusercontent.com/allisonhorst/palmerpenguins/main/inst/extdata/penguins.csv>
- Missing data in the file: 2 rows have no measurements at all and 9 rows have no `sex`.

## Requirements and configuration

- Docker. Nothing else needs to be installed on the host.
- No environment variables, API keys or `.env` file are required. You can change these settings if you want to:

| Setting | Default inside the container | How to change it |
|---|---|---|
| Input CSV | `/data/penguins.csv` | `INPUT_PATH` env var or `--input` |
| Output folder | `/output` | `OUTPUT_DIR` env var or `--output` |

## Build, run, test

Run these commands from the repository root.

**1. Build the image**

```bash
docker build -t penguin-etl .
```

**2. Run the full pipeline on the sample data** (one command)

```bash
docker run --rm -v "$(pwd)/data:/data:ro" -v "$(pwd)/output:/output" penguin-etl
```

The command mounts `./data` read-only at `/data` and `./output` at `/output`. On Windows PowerShell, replace `$(pwd)` with `${PWD}`.

**3. Run the automated tests inside the container**

```bash
docker run --rm penguin-etl pytest -v
```

This prints PASSED or FAILED for each test. The command exits with status `0` if every test passes and `1` if any test fails. The tests need no mounts because their fixtures are built into the image.

> **Linux note:** Docker runs as root by default, so on Linux the files in `output/` will be owned by root. To have them owned by your own user, add `--user "$(id -u):$(id -g)"` to the run command.

### Run the published image (no clone or build needed)

The image is published to GitHub Container Registry as [`ghcr.io/bradyrpeterson/penguin-etl`](https://github.com/users/bradyrpeterson/packages/container/package/penguin-etl). Version `v1.0.0` runs on both Intel/AMD (`linux/amd64`) and Apple Silicon (`linux/arm64`). Run this from any empty folder:

```bash
docker run --rm -v "$(pwd)/output:/output" -e INPUT_PATH=/app/data/penguins.csv ghcr.io/bradyrpeterson/penguin-etl:v1.0.0
```

Docker downloads the image on the first run. The sample data is built into the image at `/app/data/penguins.csv`, so only `./output` needs to be mounted. The results appear in `./output/`, as described below. To run the tests from the published image:

```bash
docker run --rm ghcr.io/bradyrpeterson/penguin-etl:v1.0.0 pytest -v
```

### Cloud run (EC2)

The published image was run on an AWS EC2 instance (`t3.micro`, Amazon Linux 2023, us-east-1) from the AWS Academy Learner Lab. No code was copied to the instance: it only installed Docker and pulled the image from GHCR.

```bash
sudo dnf install -y docker
sudo systemctl start docker
mkdir penguin-run && cd penguin-run
sudo docker run --rm -v "$(pwd)/output:/output" -e INPUT_PATH=/app/data/penguins.csv ghcr.io/bradyrpeterson/penguin-etl:v1.0.0
ec2-metadata -i -t                      # shows this is EC2 instance i-0ff474ef8fd69e364 (t3.micro)
ls -l output                            # output saved on the instance after the container exited
cat output/summary_by_species_island.csv
cat output/run_metrics.json
```

**1. Docker installed and the image pulled from GHCR**

![EC2: Docker installed and image pulled](assets/ec2_run_1_install_and_pull.png)

**2. Pipeline log, instance ID and saved output.** The summary and metrics match [`expected_output/`](expected_output/).

![EC2: pipeline run and saved output](assets/ec2_run_2_pipeline_output.png)

### Run without Docker (optional, for development)

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m penguin_etl.pipeline --input data/penguins.csv --output output
PYTHONPATH=src pytest -v
```

## Output

After a run, these files are in `./output/` on the host:

| File | Contents |
|---|---|
| `summary_by_species_island.csv` | **Main result.** One row per species and island: `penguin_count`, `avg_body_mass_kg`, `avg_flipper_length_mm`, `avg_bill_length_mm` |
| `penguins_clean.csv` | All 342 valid penguins with typed values and the new `body_mass_kg` column |
| `rejected_rows.csv` | The rows that were dropped, with their original values and a `reject_reason` |
| `run_metrics.json` | Records read, rejected and written, the count for each rejection reason, and elapsed seconds |

The expected output for the sample is committed in [`expected_output/`](expected_output/). A test checks that a fresh run reproduces it. Only `elapsed_seconds` in `run_metrics.json` changes from run to run.

`summary_by_species_island.csv`:

| species | island | penguin_count | avg_body_mass_kg | avg_flipper_length_mm | avg_bill_length_mm |
|---|---|---|---|---|---|
| Adelie | Biscoe | 44 | 3.71 | 188.8 | 39.0 |
| Adelie | Dream | 56 | 3.688 | 189.7 | 38.5 |
| Adelie | Torgersen | 51 | 3.706 | 191.2 | 39.0 |
| Chinstrap | Dream | 68 | 3.733 | 195.8 | 48.8 |
| Gentoo | Biscoe | 123 | 5.076 | 217.2 | 47.5 |

Example log from a run:

```
INFO Extract: read 344 rows from /data/penguins.csv
INFO Transform: 342 clean rows, 2 rejected, 5 summary groups
INFO   rejected: Adelie Torgersen (missing body_mass_g)
INFO   rejected: Gentoo Biscoe (missing body_mass_g)
INFO Load: wrote clean -> /output/penguins_clean.csv
INFO Load: wrote summary -> /output/summary_by_species_island.csv
INFO Load: wrote rejected -> /output/rejected_rows.csv
INFO Done: read=344 rejected=2 written=342 summary_rows=5 elapsed=0.0243s (metrics -> /output/run_metrics.json)
```

## Transformations and data rules

1. **Validation and rejection.** A row is rejected, and saved to `rejected_rows.csv` with its reason, if any of these is true:
   - `species` is not Adelie, Chinstrap or Gentoo, or `island` is not Biscoe, Dream or Torgersen.
   - `body_mass_g` is missing, not a number, or ≤ 0. Body mass is the value being summarized.
   - A bill or flipper measurement is present but not a positive number.
2. **Type conversion and missing values.** Measurements are converted from text to floats and `year` to an integer. A *missing* bill or flipper value is kept as empty (NaN) and left out of that average. The row is not dropped. If `sex` is missing or unrecognized, it is set to `"unknown"`.
3. **Derived field.** `body_mass_kg = body_mass_g / 1000`, rounded to 3 decimal places.
4. **Summary.** The clean rows are grouped by species and island. The pipeline counts the penguins and averages body mass (kg, 3 dp), flipper length (mm, 1 dp) and bill length (mm, 1 dp).

## Tests

[`tests/test_pipeline.py`](tests/test_pipeline.py) has 12 pytest tests. Most use [`tests/fixtures/sample_penguins.csv`](tests/fixtures/sample_penguins.csv), an 8-row file in which each row exercises one rule. These include a row with every value `NA`, a body mass of `"abc"`, an `"Emperor"` penguin and a missing sex.

| Required case | Tests |
|---|---|
| Extraction | `test_extract_reads_all_rows_and_columns_as_raw_text`, `test_extract_missing_column_raises_clear_error`, `test_extract_missing_file_raises_file_not_found` |
| Transformation | `test_transform_converts_types_and_grams_to_kilograms`, `test_transform_summary_has_correct_averages_per_group` |
| Invalid / missing data | `test_missing_and_invalid_rows_are_rejected_with_reasons`, `test_missing_sex_defaults_to_unknown`, `test_negative_mass_is_rejected_but_missing_bill_is_kept`, `test_all_rows_invalid_gives_empty_outputs_not_a_crash` |
| Loading | `test_load_writes_csv_files_with_expected_fields_and_values` |
| Complete pipeline | `test_complete_pipeline_on_fixture_matches_expected_summary`, `test_complete_pipeline_on_full_sample_matches_committed_expected_output` |

## Repository layout

```
├── Dockerfile, .dockerignore
├── requirements.txt       # pinned dependencies (pandas, pytest)
├── src/penguin_etl/        # extract.py, transform.py, load.py, pipeline.py
├── data/penguins.csv       # sample input (full dataset, 344 rows)
├── expected_output/        # committed result of running on data/penguins.csv
├── output/                 # written by each run (git-ignored)
├── tests/                  # test_pipeline.py + fixtures/
└── assets/                 # architecture.png (diagram) and EC2 run screenshots
```

## Credits

- **Data:** Palmer Penguins dataset by Allison Horst, Alison Hill and Kristen Gorman, collected at Palmer Station, Antarctica (CC0). <https://allisonhorst.github.io/palmerpenguins/>
- **Code:** Uses pandas and pytest.
- **License:** MIT. See [LICENSE](LICENSE).

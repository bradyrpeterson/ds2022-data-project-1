# Palmer Penguins ETL pipeline image.
# Build:  docker build -t penguin-etl .
# Run:    docker run --rm -v "$(pwd)/data:/data:ro" -v "$(pwd)/output:/output" penguin-etl
# Test:   docker run --rm penguin-etl pytest -v

FROM python:3.12-slim

# uv installs the exact dependency versions recorded in uv.lock.
COPY --from=ghcr.io/astral-sh/uv:0.12.15 /uv /uvx /bin/

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PATH="/app/.venv/bin:$PATH"

# 1) Dependencies only: this layer is cached until pyproject.toml or uv.lock changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen

# 2) Project code, tests, and the bundled sample/expected output used by the tests.
#    The code runs directly from /app/src (PYTHONPATH above), so nothing else is installed.
COPY src ./src
COPY tests ./tests
COPY data ./data
COPY expected_output ./expected_output

# Default paths: /data and /output are meant to be mounted from the host.
ENV INPUT_PATH=/data/penguins.csv \
    OUTPUT_DIR=/output

CMD ["python", "-m", "penguin_etl.pipeline"]

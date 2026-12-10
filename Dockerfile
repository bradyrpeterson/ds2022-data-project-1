# Palmer Penguins ETL pipeline image.
# Build:  docker build -t penguin-etl .
# Run:    docker run --rm -v "$(pwd)/data:/data:ro" -v "$(pwd)/output:/output" penguin-etl
# Test:   docker run --rm penguin-etl pytest -v

FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

# Install dependencies first so this layer is cached until requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Pipeline code, tests, and the sample/expected output the tests use.
COPY src ./src
COPY tests ./tests
COPY data ./data
COPY expected_output ./expected_output

# Default paths: /data and /output are meant to be mounted from the host.
ENV INPUT_PATH=/data/penguins.csv \
    OUTPUT_DIR=/output

CMD ["python", "-m", "penguin_etl.pipeline"]

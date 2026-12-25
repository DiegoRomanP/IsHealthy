FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    OMP_NUM_THREADS=4 \
    PYTHONPATH=/app/apps/api/src

RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libgl1 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY apps/api/src/isfitness/__init__.py /app/apps/api/src/isfitness/__init__.py
COPY apps/api/src/isfitness/domain /app/apps/api/src/isfitness/domain
COPY apps/ocr-worker/pyproject.toml /app/apps/ocr-worker/pyproject.toml
COPY apps/ocr-worker/src /app/apps/ocr-worker/src

RUN pip install --upgrade pip && \
    pip install "/app/apps/ocr-worker[onnx]"

CMD ["python", "-m", "ocr_worker.worker"]

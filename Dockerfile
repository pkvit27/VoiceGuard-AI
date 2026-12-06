FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    DATABASE_URL=sqlite:///./voiceguard_eval.db \
    CELERY_TASK_ALWAYS_EAGER=true \
    LLM_MODE=demo

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.lock /app/requirements.lock
RUN pip install --no-cache-dir -r /app/requirements.lock

COPY pyproject.toml alembic.ini /app/
COPY migrations /app/migrations
COPY src /app/src
COPY tests /app/tests
COPY scripts /app/scripts
COPY seed /app/seed

EXPOSE 8000

# One-command container execution: verifies migrations, runs labelled evaluation suite,
# and executes the full automated invariant & adversarial pytest suite.
CMD ["sh", "-c", "alembic upgrade head && python scripts/run_eval.py && pytest -v"]

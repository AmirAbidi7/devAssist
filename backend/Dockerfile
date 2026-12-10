FROM python:3.12-slim

RUN pip install --no-cache-dir uv==0.13.15

WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" \
    FASTEMBED_CACHE_PATH=/data/fastembed \
    PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY app ./app
COPY docs ./docs
COPY seed ./seed

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

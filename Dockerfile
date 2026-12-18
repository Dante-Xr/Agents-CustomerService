# syntax=docker/dockerfile:1

FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1     PYTHONUNBUFFERED=1     PIP_NO_CACHE_DIR=1     CUSTOMER_SERVICE_CONFIG_FILE=/app/config.yaml

WORKDIR /app

COPY pyproject.toml README.md ./
COPY app ./app
COPY src ./src
COPY config.yaml.example ./config.yaml

RUN python -m pip install --upgrade pip     && python -m pip install .

EXPOSE 8001

CMD ["uvicorn", "src.customer_service.production:app", "--host", "0.0.0.0", "--port", "8001"]

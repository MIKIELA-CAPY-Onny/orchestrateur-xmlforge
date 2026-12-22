FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir fastapi uvicorn pydantic
COPY ms_catalog/ /app/ms_catalog/
EXPOSE 8082
CMD ["uvicorn", "ms_catalog.main:app", "--host", "0.0.0.0", "--port", "8082"]

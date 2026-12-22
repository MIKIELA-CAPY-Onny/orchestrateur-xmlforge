# ==============================================================================
# mock_microservices/Dockerfile
# Image Docker pour l'exécution des 3 microservices de démonstration
# ==============================================================================

FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libxml2 \
    libxslt1.1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY mock_microservices/ mock_microservices/

EXPOSE 8081 8082 8083

CMD ["python", "mock_microservices/main.py"]
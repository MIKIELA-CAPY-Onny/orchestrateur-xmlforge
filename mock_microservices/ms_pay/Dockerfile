FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libxml2 \
    libxslt1.1 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir fastapi uvicorn pydantic lxml
COPY ms_pay/ /app/ms_pay/
EXPOSE 8083
CMD ["uvicorn", "ms_pay.main:app", "--host", "0.0.0.0", "--port", "8083"]

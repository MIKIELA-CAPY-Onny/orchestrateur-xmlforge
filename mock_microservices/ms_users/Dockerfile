FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir fastapi uvicorn pydantic
COPY ms_users/ /app/ms_users/
EXPOSE 8081
CMD ["uvicorn", "ms_users.main:app", "--host", "0.0.0.0", "--port", "8081"]

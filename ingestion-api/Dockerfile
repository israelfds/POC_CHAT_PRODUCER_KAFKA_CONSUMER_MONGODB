FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*

ARG AZURE_PAT
RUN if [ -n "$AZURE_PAT" ]; then \
    git config --global url."https://${AZURE_PAT}@dev.azure.com".insteadOf "https://dev.azure.com"; \
    fi

RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/

ENV PYTHONPATH=/app

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]

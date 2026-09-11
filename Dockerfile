FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p data web

EXPOSE 8000

ENV PYTHONPATH=/app
ENV DB_PATH=/app/data/alpha.db

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]

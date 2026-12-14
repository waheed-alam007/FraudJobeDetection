FROM python:3.13-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY backend/ /app/

RUN pip install --no-cache-dir -r requirements.txt -r requirements-ml.txt

EXPOSE 7860

ENV ENVIRONMENT=production

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]
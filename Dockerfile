# Imagem para teste local da função. A implantação no Cloud Functions não usa este arquivo.
FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py ./
COPY src/ ./src/

RUN useradd --system --uid 10001 functions
USER functions

EXPOSE 8080
CMD ["sh", "-c", "exec python -m functions_framework --target auth_customer --port ${PORT}"]

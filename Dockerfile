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
# FUNCTION_TARGET escolhe a função servida pelo container (auth_customer ou auth_employee).
ENV FUNCTION_TARGET=auth_customer
CMD ["sh", "-c", "exec python -m functions_framework --target ${FUNCTION_TARGET} --port ${PORT}"]

FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/servico ./src/servico
COPY saida_4b/pms_modelo.joblib ./saida_4b/pms_modelo.joblib

EXPOSE 8000

CMD ["uvicorn", "src.servico.api:app", "--host", "0.0.0.0", "--port", "8000"]
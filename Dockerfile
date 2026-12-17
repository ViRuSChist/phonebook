FROM python:3.12-slim AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM base AS reports
COPY reports.py .
CMD ["uvicorn", "reports:app", "--host", "0.0.0.0", "--port", "8001"]

FROM base AS main
COPY main.py schema.sql index.html app.js style.css ./
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production PORT=8000 DATABASE_URL=sqlite:////data/ground_truth.db
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir -p /data && chown 10001 /data
COPY backend ./backend
COPY frontend ./frontend
USER 10001
VOLUME ["/data"]
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn backend.main:app --host 0.0.0.0 --port $PORT"]

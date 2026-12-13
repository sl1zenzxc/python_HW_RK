FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd -g 10001 bank && useradd -u 10001 -g 10001 -M bank \
    && mkdir /data && chown 10001:10001 /data
COPY common ./common
COPY notification_service ./notification_service
USER 10001:10001
CMD ["sh", "-c", "exec python -m uvicorn notification_service.api:app --host 0.0.0.0 --port ${PORT:?PORT is required}"]

FROM python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
RUN groupadd --gid 10001 bank && useradd --uid 10001 --gid 10001 --no-create-home bank && install -d -m 0700 -o bank -g bank /data
COPY --chown=10001:10001 main.py /app/main.py
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 BANK_DB=/data/bank.sqlite3 BANK_HOST=0.0.0.0
USER 10001:10001
EXPOSE 9999
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 CMD ["python", "-c", "import socket; s=socket.create_connection(('127.0.0.1',9999),2); s.close()"]
CMD ["python", "main.py"]

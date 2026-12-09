FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data

RUN useradd --system --uid 10001 --home-dir /nonexistent --shell /usr/sbin/nologin nodeatlas \
    && mkdir -p /data /srv \
    && chown nodeatlas /data

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The application: every folder that is there (the optional features too, where present; see config/features.py).
# What the image does not need (tests, docs, the agents' programs...) is left out by .dockerignore.
COPY . .
# On Windows the script may arrive with CRLF line endings (or without execute permission): normalise it.
RUN sed -i 's/\r$//' docker-entrypoint.sh && chmod 755 docker-entrypoint.sh

# Static files are collected at build time (only a dummy key and data folder are needed).
RUN DATA_DIR=/tmp/build DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput \
    && rm -rf /tmp/build

USER nodeatlas
VOLUME /data
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=2).status == 200 else 1)"

ENTRYPOINT ["./docker-entrypoint.sh"]
# ASGI (Uvicorn workers): HTTP, plus the WebSocket of the dashboard and of the office screen where that feature is on.
CMD ["gunicorn", "config.asgi:application", "-k", "uvicorn_worker.UvicornWorker", "--bind", "0.0.0.0:8080", "--workers", "3", "--access-logfile", "-"]

#!/usr/bin/env bash
# Render free web service: migrate, then run the API. With QUEUE_BACKEND=inline (the
# default here) the API runs jobs itself in a background thread, so there is no Celery
# worker and no Redis. With QUEUE_BACKEND=celery a worker is started alongside.
set -euo pipefail

cd apps/api
echo "[start] alembic upgrade head"
alembic upgrade head
cd ../..

if [ "${QUEUE_BACKEND:-inline}" = "celery" ]; then
  echo "[start] celery worker (concurrency 1)"
  celery -A worker.celery_app:celery worker --loglevel=INFO --concurrency=1 \
    --without-gossip --without-mingle --without-heartbeat &
fi




echo "[start] uvicorn on :${PORT:-8000}"
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers

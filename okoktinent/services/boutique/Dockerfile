FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/shared:/app/service

WORKDIR /app/service

RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser

COPY shared /app/shared
COPY services/boutique/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt

COPY services/boutique /app/service
# /app/media : point de montage du volume d'images, cree ici pour appartenir a appuser.
RUN mkdir -p /app/media && chown -R appuser:appgroup /app
USER appuser

EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--timeout", "30"]

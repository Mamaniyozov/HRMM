# HRMM — Django (gunicorn) also serves the vanilla-JS frontend
# (config/frontend_views.py looks for ../hrmm_frontend), so both folders ship
# in one image. Used by docker-compose.selfhost.yml.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=config.settings.production

WORKDIR /app/hrmm_backend

COPY hrmm_backend/requirements.txt .
RUN pip install -r requirements.txt

COPY hrmm_backend/ /app/hrmm_backend/
COPY hrmm_frontend/ /app/hrmm_frontend/
COPY hrmm_telegram_bot/ /app/hrmm_telegram_bot/

# production.py refuses to import without these; collectstatic touches
# neither the database nor the AI provider, so throwaway values are enough.
RUN SECRET_KEY=build-only ALLOWED_HOSTS=build AI_PROVIDER=groq GROQ_API_KEY=build-only \
    DATABASE_URL=sqlite:////tmp/build.sqlite3 \
    python manage.py collectstatic --noinput

# A writable home: gunicorn's control server puts its socket in ~/.gunicorn.
RUN useradd --system --uid 10001 --create-home --home-dir /home/app app \
    && mkdir -p /app/hrmm_backend/media /app/hrmm_backend/logs /app/hrmm_telegram_bot/state \
    && chown -R app:app /app/hrmm_backend/media /app/hrmm_backend/logs /app/hrmm_telegram_bot/state
USER app

EXPOSE 8000

CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py ensure_admin && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers ${WEB_CONCURRENCY:-3} --timeout ${GUNICORN_TIMEOUT:-60} --graceful-timeout 30 --keep-alive 5 --forwarded-allow-ips='*' --access-logfile -"]

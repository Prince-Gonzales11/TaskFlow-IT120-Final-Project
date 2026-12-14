# =============================================================================
# TaskFlow — Dockerfile
# Builds the image for the WEB APPLICATION service (Django + Gunicorn).
# The database runs in a separate container (see docker-compose.yml).
# =============================================================================

# 1. Base image: official slim Python image (small Debian Linux + Python 3.12)
FROM python:3.12-slim

# 2. Python runtime settings
#    - PYTHONDONTWRITEBYTECODE: don't create .pyc files inside the container
#    - PYTHONUNBUFFERED: print logs immediately so `docker logs` shows them live
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 3. Working directory inside the container
WORKDIR /app

# 4. Install Python dependencies FIRST.
#    Docker caches this layer, so rebuilding after a code change does not
#    reinstall every package (much faster builds).
COPY requirements.txt .
RUN pip install -r requirements.txt

# 5. Copy the application source code into the image
COPY . .

# 6. Prepare the image:
#    - collect static files (CSS, icons, admin assets) so WhiteNoise can serve them
#    - create the folder used by the SQLite fallback
#    - fix Windows line endings in the entrypoint script and make it executable
#    - create a non-root user: the app should not run as root inside the container
RUN DJANGO_SECRET_KEY=build-time-only-not-secret python manage.py collectstatic --noinput \
    && mkdir -p /app/data \
    && sed -i 's/\r$//' /app/entrypoint.sh \
    && chmod +x /app/entrypoint.sh \
    && useradd --create-home --uid 1000 appuser \
    && chown -R appuser:appuser /app

USER appuser

# 7. Document the port the application listens on inside the container.
#    The real host-to-container mapping is done with -p or in docker-compose.yml.
EXPOSE 8000

# 8. Docker checks this URL to decide if the container is "healthy"
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/', timeout=4).status == 200 else 1)"

# 9. Startup: entrypoint.sh waits for the database, runs migrations and creates
#    the admin/demo accounts, then runs CMD (the Gunicorn production web server).
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]

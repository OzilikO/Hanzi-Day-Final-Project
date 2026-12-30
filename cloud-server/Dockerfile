# Container image of the cloud server (Django + gunicorn).
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATA_DIR=/data

WORKDIR /app

# Dependencies first: this layer is rebuilt only when requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# The CSS files of the admin site. The key is only for this command.
RUN DJANGO_SECRET_KEY=build DATA_DIR=/tmp python manage.py collectstatic --noinput

# Run as a normal user. /data (database and photos) is a volume, so it survives
# when the container is replaced by a new version.
RUN useradd --create-home appuser && mkdir /data && chown appuser /data
USER appuser
VOLUME /data

ARG APP_VERSION=unknown
ENV APP_VERSION=$APP_VERSION

EXPOSE 8000

# Update the database tables, then start gunicorn (exec: it gets the stop signal).
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn hanziday.wsgi:application --bind 0.0.0.0:8000 --workers 2 --access-logfile -"]

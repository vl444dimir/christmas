#!/bin/sh
set -eu
python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec waitress-serve --url-scheme=https --listen="0.0.0.0:${PORT:-10000}" config.wsgi:application

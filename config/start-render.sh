#!/bin/sh
set -eu
python manage.py migrate --noinput
python manage.py collectstatic --noinput
export PORT="${PORT:-10000}"
exec python -m config.serve

#!/bin/sh
# Production entrypoint.
#
# Render's "Docker Command" field passes the string without a shell, so a
# `sh -c "migrate && collectstatic && gunicorn"` value fails with status 127.
# Leave that field EMPTY: the image runs this script instead.
set -eu

# The official python image ships both `python` and `python3`; local shells often
# only have `python3`, so resolve it once instead of assuming either name.
PY_BIN="${PYTHON_BIN:-python3}"
command -v "$PY_BIN" >/dev/null 2>&1 || PY_BIN="python"
command -v "$PY_BIN" >/dev/null 2>&1 || { echo "no python interpreter on PATH" >&2; exit 127; }

echo "==> applying migrations ($PY_BIN)"
"$PY_BIN" manage.py migrate --noinput

echo "==> collecting static files"
"$PY_BIN" manage.py collectstatic --noinput

echo "==> starting gunicorn on :${PORT:-8000}"
# `python -m gunicorn` works whether or not the console script is on PATH.
exec "$PY_BIN" -m gunicorn config.asgi:application --config gunicorn.conf.py

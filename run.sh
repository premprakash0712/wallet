#!/usr/bin/env bash
# One command to set up and run the wallet service.
#   ./run.sh         install, migrate, start the API on http://127.0.0.1:8000
#   ./run.sh test    install, then run the test suite with pytest (extra args go to pytest)
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
if [ ! -d .venv ]; then
  "$PYTHON" -m venv .venv
fi
# shellcheck disable=SC1091
. .venv/bin/activate
pip install --quiet --disable-pip-version-check -r requirements.txt

if [ "${1:-}" = "test" ]; then
  exec python -m pytest -v "${@:2}"
fi

python manage.py migrate --noinput -v 0
echo "Wallet API on http://127.0.0.1:${PORT:-8000}  (Ctrl+C to stop; data is kept in db.sqlite3)"
exec python manage.py runserver "127.0.0.1:${PORT:-8000}"

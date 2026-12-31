#!/usr/bin/env bash
set -euo pipefail
python manage.py check --deploy --fail-level WARNING
python manage.py migrate --noinput
python manage.py staff_setup
python manage.py prepare_pages

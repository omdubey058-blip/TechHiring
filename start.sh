#!/usr/bin/env bash
# One web instance. Maintenance runs outside the request workers.
set -eu
gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:?}" --workers 2 --timeout 45 --no-control-socket &
web=$!

maintain() {
  task=""
  trap 'if [[ -n "$task" ]]; then kill "$task" 2>/dev/null || true; fi; exit 0' TERM INT
  while true; do
    python manage.py run_schedule &
    task=$!
    if ! wait "$task"; then
      echo "Maintenance failed. Check the logs. Retrying in 15 minutes." >&2
    fi
    sleep 900 &
    task=$!
    wait "$task"
  done
}
maintain &
maintenance=$!

shutdown() {
  trap - TERM INT EXIT
  kill "$maintenance" "$web" 2>/dev/null || true
  wait "$maintenance" 2>/dev/null || true
  wait "$web" 2>/dev/null || true
}
trap shutdown EXIT
trap 'exit 0' TERM INT
# If either process exits unexpectedly, let the host restart the service.
wait -n "$web" "$maintenance"
exit 1

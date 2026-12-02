#!/bin/sh
set -e
# Migrate, then seed reference data (roles, permissions, settings, email templates) and the admin account.
# SEED_DEMO=true also loads the demo employees, attendance, leave and payroll (only into an empty database).
if [ "${SEED_DEMO:-false}" = "true" ]; then
  python -m app.seed
else
  if [ -z "$ADMIN_INITIAL_PASSWORD" ]; then
    echo "ADMIN_INITIAL_PASSWORD must be set when SEED_DEMO is not true" >&2
    exit 1
  fi
  python -m app.seed --base
fi
# Only nginx can reach this container, and it overwrites X-Forwarded-For with the real client IP.
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"

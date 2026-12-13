#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
if [[ -e terraform/local.auto.tfvars || -e .staff-env ]]; then
  echo 'Existing secret file found. Keep both files together; do not regenerate after deploying.' >&2
  exit 1
fi
staff=$(openssl rand -hex 24)
printf 'db_password = "%s"\nstaff_password = "%s"\n' "$(openssl rand -hex 24)" "$staff" > terraform/local.auto.tfvars
printf 'export POPUP_STAFF_PASSWORD=%s\n' "$staff" > .staff-env
echo 'Local secret files created.'

#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
for attempt in {1..12}; do
  if apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=2 update; then break; fi
  if [[ $attempt == 12 ]]; then exit 1; fi
  sleep 5
done
apt-get -o Acquire::Retries=5 install -y gunicorn python3-flask python3-psycopg2 python3-prometheus-client python3-redis ufw
source /etc/popup-network.env
ufw allow from "$EDGE_IP" to any port 22 proto tcp
ufw allow from "$EDGE_IP" to any port 8000 proto tcp
ufw default deny incoming
ufw --force enable
systemctl daemon-reload
systemctl enable --now popup

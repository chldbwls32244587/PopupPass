#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
for attempt in {1..12}; do
  if apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=2 update; then break; fi
  if [[ $attempt == 12 ]]; then exit 1; fi
  sleep 5
done
install -d -m 0750 -o www-data -g www-data /var/cache/nginx/popup
apt-get -o Acquire::Retries=5 -o Dpkg::Options::=--force-confold install -y nginx prometheus
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl enable --now nginx prometheus
systemctl restart nginx prometheus

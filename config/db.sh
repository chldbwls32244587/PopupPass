#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
for attempt in {1..12}; do
  if apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=2 update; then break; fi
  if [[ $attempt == 12 ]]; then exit 1; fi
  sleep 5
done
apt-get -o Acquire::Retries=5 install -y postgresql ufw
source /etc/popup-db.env
systemctl enable --now postgresql
read -r version cluster _ < <(pg_lsclusters --no-header)
conf="/etc/postgresql/$version/$cluster"
printf "\nlisten_addresses = '*'
" >> "$conf/postgresql.conf"
for ip in $APP_IPS; do
  printf 'host popup popup %s/32 scram-sha-256\n' "$ip" >> "$conf/pg_hba.conf"
  ufw allow from "$ip" to any port 5432 proto tcp
done
ufw allow from "$EDGE_IP" to any port 22 proto tcp
ufw default deny incoming
ufw --force enable
sudo -u postgres psql -v ON_ERROR_STOP=1 -v pass="$DB_PASSWORD" <<'SQL'
CREATE ROLE popup LOGIN PASSWORD :'pass';
CREATE DATABASE popup;
SQL
sudo -u postgres psql -v ON_ERROR_STOP=1 popup <<'SQL'
CREATE TABLE vouchers (code text PRIMARY KEY, redeemed_at timestamptz);
INSERT INTO vouchers(code)
SELECT prefix || '-' || lpad(i::text,6,'0')
FROM unnest(ARRAY['smoke','base','peak','fault','seed']) AS prefix
CROSS JOIN generate_series(1,20000) AS i;
GRANT SELECT, UPDATE ON vouchers TO popup;
SQL
systemctl restart postgresql

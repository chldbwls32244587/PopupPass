#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
url=http://127.0.0.1:18081

cache_header() {
  curl --fail --silent --show-error --max-time 5 --dump-header - --output /dev/null "$url/" |
    awk 'tolower($1) == "x-cache:" { sub(/\r$/, "", $2); print $2 }'
}

check_cache() {
  local stage=$1
  local expected=$2
  local actual
  actual=$(cache_header)
  printf '%s: %s\n' "$stage" "$actual"
  [[ "$actual" == "$expected" ]]
}

docker compose exec -T redis redis-cli del popup:public-event-page:v1 >/dev/null
check_cache '첫 요청' MISS
check_cache '두 번째 요청' HIT
trap 'docker compose start redis' EXIT
docker compose stop redis
check_cache 'Redis 중단 후 요청' BYPASS
curl --fail --silent --show-error --max-time 5 "$url/healthz"
printf '\n'
docker compose start redis
trap - EXIT

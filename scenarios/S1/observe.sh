#!/usr/bin/env bash
# Reconstructed observer for an isolated S1 trial. Run on the cluster management host.
set -euo pipefail
umask 077
output=$(mktemp -d ./s1-observation.XXXXXX)
ip=$(kubectl -n default get svc popup-qr -o jsonpath='{.spec.clusterIP}')
printf 'Logs: %s\n' "$output"
(
  while true; do
    date -u +%FT%TZ
    kubectl get nodes
    kubectl -n default get pods -l app=popup-qr -o wide
    sleep 5
  done
) > "$output/state.log" 2>&1 &
observer=$!
trap 'kill "$observer" 2>/dev/null || true' EXIT
for ((i=1; i<=331; i++)); do
  kill -0 "$observer" || exit 1
  date -u '+%FT%TZ ' | tr -d '\n'
  curl --noproxy '*' --silent --show-error --max-time 2 --output /dev/null \
    --write-out 'HTTP %{http_code} | %{time_total}s\n' "http://$ip:8000/healthz" || true
  sleep 2
done > "$output/health.log" 2> "$output/errors.log"
awk '$2=="HTTP" {count++; if ($3==200) ok++} END {print "HTTP 200:", ok+0, "/", count}' "$output/health.log"

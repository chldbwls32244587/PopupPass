#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

kubectl -n default create configmap popup-k6-load-script \
  --from-file=redeem.js --dry-run=client -o yaml |
  kubectl apply -f -

job=$(kubectl create -f job.yaml -o jsonpath='{.metadata.name}')
printf 'Job: %s\n' "$job"
(
  while true; do
    date -u '+%FT%TZ'
    kubectl -n default top pods -l app=popup-qr
    kubectl -n default top pods -l "job-name=$job" || true
    kubectl top nodes || true
    kubectl -n default get hpa popup-qr --ignore-not-found
    sleep 10
  done
) > "$job-cpu.log" 2>&1 &
sampler=$!
trap 'kill "$sampler" 2>/dev/null || true' EXIT

if ! kubectl -n default wait --for=condition=complete "job/$job" --timeout=280s; then
  kubectl -n default get pods -l "job-name=$job" -o wide
  kubectl -n default logs "job/$job" | tee "$job-result.log"
  exit 1
fi
kubectl -n default logs "job/$job" | tee "$job-result.log"

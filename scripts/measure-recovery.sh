#!/usr/bin/env bash
set -euo pipefail
umask 077

project="${1:-$HOME/popup-qr-recovery.f2q0qs}"
ssh_config="$project/ssh-recreated.conf"
terraform_dir="$project/terraform"
[[ -r "$ssh_config" ]] || { printf '테스트 SSH 설정 파일이 없습니다.\n' >&2; exit 1; }

database_host="$(terraform -chdir="$terraform_dir" state show 'cloudstack_instance.vm["db"]' |
  awk '$1 == "name" && $2 == "=" && !found {gsub(/"/, "", $3); print $3; found=1}')"
if [[ ! "$database_host" =~ ^recovery-[0-9]+-db$ ]]; then
  printf 'Terraform 상태에서 복구 테스트 DB 호스트를 확인하지 못했습니다.\n' >&2
  exit 1
fi

evidence_dir="$project/evidence"
mkdir -p "$evidence_dir"
evidence="$evidence_dir/db-rto-rpo-$(date -u +%Y%m%dT%H%M%SZ).txt"

ssh -F "$ssh_config" popup-recreated-db "bash -s -- '$database_host'" <<'REMOTE' | tee "$evidence"
set -euo pipefail
umask 077
if [[ "$(hostname -s)" != "$1" ]]; then
  printf '접속한 호스트가 Terraform 상태의 테스트 DB와 다릅니다.\n' >&2
  exit 1
fi

run_id="$(date -u +%Y%m%d%H%M%S)_$$"
source_db="popup_rpo_source_$run_id"
restore_db="popup_rpo_restore_$run_id"
source_created=0
restore_created=0
archive="$(mktemp)"

cleanup() {
  if [[ "$restore_created" == 1 ]]; then sudo -n -u postgres dropdb "$restore_db" >&2 || true; fi
  if [[ "$source_created" == 1 ]]; then sudo -n -u postgres dropdb "$source_db" >&2 || true; fi
  rm -f "$archive"
}
trap cleanup EXIT

sql() {
  sudo -n -u postgres psql -XqAt -v ON_ERROR_STOP=1 -d "$1" -c "$2"
}
clock() {
  sql postgres 'SELECT extract(epoch FROM clock_timestamp());'
}
log_time() {
  sql postgres "SELECT to_char(to_timestamp($2::double precision) AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.US')" |
    awk -v label="$1" '{print label ": " $0 " UTC"}'
}

sudo -n -u postgres createdb "$source_db"
source_created=1
sudo -n -u postgres pg_dump -Fc -d popup |
  sudo -n -u postgres pg_restore --exit-on-error --no-owner -d "$source_db"

sql "$source_db" 'CREATE TABLE recovery_marker (name text PRIMARY KEY, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp());'
before="$(sql "$source_db" "INSERT INTO recovery_marker(name) VALUES ('before_backup') RETURNING extract(epoch FROM recorded_at);")"
sudo -n -u postgres pg_dump -Fc -d "$source_db" > "$archive"
backup_done="$(clock)"
after="$(sql "$source_db" "INSERT INTO recovery_marker(name) VALUES ('after_backup') RETURNING extract(epoch FROM recorded_at);")"
sleep 2

incident="$(clock)"
sudo -n -u postgres createdb "$restore_db"
restore_created=1
sudo -n -u postgres pg_restore --exit-on-error --no-owner -d "$restore_db" < "$archive"
restored_marker="$(sql "$restore_db" "SELECT extract(epoch FROM recorded_at) FROM recovery_marker WHERE name='before_backup';")"
lost_count="$(sql "$restore_db" "SELECT count(*) FROM recovery_marker WHERE name='after_backup';")"
voucher="$(sql "$restore_db" "SELECT to_jsonb(v) FROM vouchers v WHERE code='smoke-000001';")"
[[ "$restored_marker" == "$before" && "$lost_count" == 0 && "$voucher" == *2026-12-12T11:23:10.606703+00:00* ]]
end="$(clock)"

printf '범위: 동일 테스트 VM의 별도 PostgreSQL DB 복구 리허설\n'
log_time '백업에 포함된 실험 표식 시각' "$restored_marker"
log_time '백업 완료' "$backup_done"
log_time '백업 이후 삽입된 실험 표식 시각' "$after"
log_time '모의 장애 및 복구 시작' "$incident"
log_time '복원 검증 완료' "$end"
awk -v start="$incident" -v stop="$end" -v marker="$restored_marker" 'BEGIN {
  printf "관측 RTO (새 DB 생성부터 복원 및 조회 검증): %.3f초\n", stop - start
  printf "관측 RPO (장애 시점과 복원된 마지막 실험 표식의 차이): %.3f초\n", start - marker
}'
printf '백업 이후 표식 중 복원본에 없는 건수: 1\n'
printf '복원된 교환 기록: %s\n' "$voucher"
REMOTE

printf '증빙 저장: %s\n' "$evidence"

# 팝업패스 · PopupPass

공개 저장소  <https://github.com/chldbwls32244587/PopupPass>

팝업스토어 직원이 교환권을 확인하면 PostgreSQL에서 미사용 행에만 교환 시각을 기록한다. 여러 교환대에서 같은 코드를 제출해도 최초 한 건만 승인한다.

[시연 영상](docs/demo.mp4) · 약 48초, 무음. 방문객의 QR 교환권을 확인한 뒤 직원 화면에서 최초 교환 성공, 중복 교환 차단, 유효하지 않은 교환권 거절을 차례로 보여준다.

[보고서 PDF](docs/REPORT.pdf) · [보고서 Markdown](docs/REPORT.md) · [워커 장애](scenarios/S1/README.md) · [부하 시험](scenarios/S2/README.md) · [도구와 라이선스](THIRD_PARTY.md) · [AI 활용 기록](ai-log.md)

![Kubernetes 구성](docs/popup-pass-images/diagram-02.png)

| 시험 | 관측 결과 |
|---|---|
| 375 RPS, 60초 | 연결 풀 적용 전후 p95 500.98 → 11.995 ms, 미실행 144 → 6건 |
| 워커 장애 동시 재시험 | 기존 경로 305/331, 정상 Pod 선택 경로 331/331 |
| CloudStack 테스트 DB 교체 | RTO 122.632초, 교체 시작 시점의 백업 파일 나이 336.010초 |

[시험별 로그와 집계 방법](evidence/README.md) · 저장소 최상위에서 `python3 scripts/verify-evidence.py`를 실행하면 장애와 부하 시험 기록을 확인할 수 있다.

## 저장소 구성

| 확인할 내용 | 위치 |
|---|---|
| 보고서와 그림 | [PDF](docs/REPORT.pdf) · [Markdown](docs/REPORT.md) · [캡처와 구성도](docs/popup-pass-images/) |
| 앱과 서버 설정 | [앱](app/) · [서버 초기 설정](config/) · [Terraform과 정책 검사](terraform/) |
| 컨테이너와 배포 | [로컬 시연](compose/) · [이미지 빌드](containers/) · [Helm 차트](charts/popup-qr/) |
| 관측과 시험 | [Grafana와 경보](monitoring/) · [k6](tests/k6/) · [워커 장애](scenarios/S1/) · [요청 급증](scenarios/S2/) |
| 실험 기록과 검증 | [로그와 확인 방법](evidence/README.md) · [검증 스크립트](scripts/) |

Terraform은 `app/app.py`를 읽고, Docker는 각 빌드 폴더의 소스를 사용한다. Compose에는 연결 풀 적용 전 소스가 들어 있다. k6의 각 시험 폴더에는 함께 실행하는 Job 설정과 요청 코드, 실행 스크립트를 모았다. 같은 이름의 폴더에서 [측정 로그](evidence/logs/popup-k6/)를 찾을 수 있다.

## 로컬에서 시작하기

Docker Compose 실험은 자체 PostgreSQL과 Redis를 사용한다. [실험 안내](compose/README.md)에 따라 저장소 루트에서 실행한다.

```bash
bash compose/setup-env.sh
docker compose -f compose/compose.yaml up -d --build --wait
bash compose/check-cache.sh
```

브라우저에서 http://127.0.0.1:18081/ 을 연다. 캐시 확인은 Redis를 일시 중지한 뒤 재시작한다.

## CloudStack 테스트 환경

DKU VPN과 API 권한, Ubuntu 24.04 템플릿, SSH 공개 키가 필요하다. CLOUDSTACK_API_KEY와 CLOUDSTACK_SECRET_KEY는 실행 셸에서 설정한다. 새 작업 폴더에서 입력 예시를 terraform/terraform.tfvars로 복사해 name_prefix와 승인된 admin_cidr을 지정한다. scripts/secrets.sh는 최초 한 번 실행해 로컬 비밀번호를 생성한다.

```bash
bash scripts/secrets.sh
terraform -chdir=terraform init
terraform -chdir=terraform fmt -check
terraform -chdir=terraform validate
python3 terraform/policies/check_plan.py --self-test
terraform -chdir=terraform plan -out=deploy.tfplan
terraform -chdir=terraform show -json deploy.tfplan | python3 terraform/policies/check_plan.py
```

변경 대상을 검토한 뒤 테스트 계정에 적용할 때는 `terraform -chdir=terraform apply deploy.tfplan`을 사용한다. edge의 Nginx는 루프백 8080에서 app1에 전달한다. `terraform -chdir=terraform output -raw entry_ip`의 결과를 ENTRY_IP에 설정하고 `ssh -N -p 2201 -L 18080:127.0.0.1:8080 ubuntu@"$ENTRY_IP"`로 연결한다. http://127.0.0.1:18080/healthz 에서 응답을 확인한다.

## Kubernetes 배포

별도 Kubernetes 클러스터에서 동작한다. default 네임스페이스와 두 워커, 앱이 접근 가능한 PostgreSQL의 popup DB 및 popup 역할, DB_PASSWORD와 STAFF_PASSWORD 키가 있는 popup-credentials Secret을 준비한다. DB_HOST에는 DB 호스트를 지정한다. 테스트 DB의 관리 권한으로 `psql -X -v ON_ERROR_STOP=1 -h "$DB_HOST" -d popup -f tests/k6/seed.sql`을 실행한다. SQL은 이전 사용 기록을 보존하므로 반복 실험에는 미사용 코드 범위가 필요하다.

```bash
helm lint charts/popup-qr --set-string databaseHost="$DB_HOST"
helm upgrade --install popup-qr charts/popup-qr -n default --set-string databaseHost="$DB_HOST" --set demoVouchersEnabled=true
kubectl -n default rollout status deployment/popup-qr
kubectl -n default port-forward svc/popup-qr 18000:8000
```

시연 옵션을 켰을 때 http://127.0.0.1:18000/demo/vouchers/guest-a 와 /staff를 사용한다. 직원 인증 ID는 staff다. 실험별 이미지 태그는 Helm의 image.tag로 지정한다. Dockerfile은 base-source → dbpool → os-patch 순으로 연결되며 상위 이미지 이름과 태그를 확인한다. 마지막 빌드에는 `--build-arg RUNTIME_USER=10001:10001`을 전달한다.

모니터링 구성은 monitoring/에 있다. Grafana에서 popup-qr-dashboard.json을 가져오거나 대시보드 사이드카가 있는 환경에서 해당 resource.json을 사용한다. Prometheus Operator의 kps 릴리스에는 popup-qr-alerts.yaml을 사용한다. 앱 /metrics 수집 대상이 없으면 재현용으로 작성한 monitoring/service-monitor.example.yaml의 라벨과 네임스페이스를 설치 환경에 맞춘다. 기존 수집 설정과 중복 적용하지 않는다.

## 복구 기록과 재현 범위

- `python3 scripts/check-w14.py`로 W14의 실제 기록에서 두 시간 차를 재계산한다. 당시 DB VM 교체 명령 원본은 포함되지 않았다. 복구 시점 목표의 관측값은 백업 저장 시각을 기준으로 한다.
- scripts/measure-recovery.sh는 동일 VM에서 임시 DB를 만드는 별도 리허설의 당시 코드다. 당시 SSH 별칭과 Terraform 상태, 호스트 이름, 기존 교환 시각에 의존한다. 새 환경에서는 해당 조건을 먼저 검토한다.
- tests/k6/seed.sql, tests/k6/hpa-values.yaml, scenarios/S1/observe.sh와 시간 계산 코드는 제출 준비 중 재구성했다. 최초 장애 관측용 observe.sh는 관리 호스트에서 실행하며 상태 로그에 내부 주소가 포함될 수 있다. S1 동시 재시험의 원본 스크립트와 캡처는 각각 scenarios/S1/과 보고서 그림 28에 있다. 재시험 JSONL과 최초 관측 로그는 [시험 기록](evidence/README.md)에 연결했다.
- evidence/의 검사 결과는 당시 실행 기록이다. 보고서의 캡처와 구성도는 docs/popup-pass-images/에 있다.

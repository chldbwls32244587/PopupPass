---
title: "팝업패스 (PopupPass)"
subtitle: "팝업스토어 사은품 교환 시스템 · 인프라 설계 및 구축"
lang: ko-KR
---

# 1. 기획 | 현장 교환에서 해결할 문제

## 1.1 서비스 개요

팝업스토어 방문객은 교환권을 제시하고, 현장 직원은 코드를 입력해 사은품 지급 가능 여부를 확인한다. 팝업패스는 교환권의 **최초 사용을 기록하고 재사용을 차단하는 서비스**다. 미사용 교환권에는 PostgreSQL에 교환 시각을 기록하고, 이미 사용한 교환권에는 직원 화면에 ‘이미 교환됨’을 표시한다.

요청이 몰릴 때 교환 API가 버티는 범위와 워커 장애 시 서비스 영향은 Kubernetes에서 시험했다. 인프라 교체와 교환 기록 복원은 Terraform으로 구축한 별도 CloudStack 환경에서 검증했다. 워커 장애 재시험에서는 같은 조건에서 기존 Service 경로의 상태 확인 성공률이 92.15%, 정상 응답하는 Pod를 골라 요청을 보내는 개선 경로가 100%였다.

<!-- proof  -->
<a id="figure-1"></a>

**그림 1. 방문객용 안내와 시연용 QR 교환권**

![방문객용 안내와 시연용 QR 교환권](popup-pass-images/figure-01.png)
<!-- /proof -->

## 1.2 사용자와 요구사항

교환대가 여러 곳이면 직원 한 명이 다른 교환대에서 처리한 내역을 바로 알기 어렵다. QR 이미지를 복사하거나 같은 화면을 다시 보여줘도, 서버가 교환권 사용 상태를 한 곳에서 확인하면 동일 코드의 추가 지급을 막을 수 있다. 서버가 답을 늦게 주면 현장 대기열이 늘고, 장애로 기록을 잃으면 이미 지급한 교환권을 다시 받을 위험이 생긴다. 이 프로젝트는 **같은 코드의 두 번째 교환을 막으면서, 요청이 몰리거나 워커 한 대가 멈췄을 때 현장 접수가 얼마나 영향을 받는지 수치로 확인하는 것**을 목표로 한다.

| 사용자 | 필요한 기능 | 검증 방법 |
|---|---|---|
| 방문객 | 행사 안내와 교환권 확인 | 안내 페이지, 시연용 교환권 화면 확인 |
| 현장 직원 | 코드 입력 후 지급 승인·재사용 거절 구분 | 같은 테스트 코드를 두 번 제출해 결과 확인 |
| 행사 운영자 | 부하가 늘거나 장애가 났을 때 영향 파악 | k6 부하 시험, Grafana·Prometheus 및 상태 확인 로그 |
| 인프라 운영자 | 환경 재배포 및 교환 기록 복구 | Terraform 삭제·재생성, PostgreSQL 백업·복원 |

설계 우선순위는 성능·확장, 가용성 순서로 정했다. 교환 API는 시험 구간에서 p95 1초 이하와 HTTP 요청 실패율 1% 미만을 목표로 삼았다. 워커 장애 시험에서는 상태 확인 요청의 성공률이 99.5% 이상인지 확인했다.

## 1.3 교환 데이터와 집계

| 데이터 | 저장 또는 조회 방식 | 현장에서 쓰는 이유 |
|---|---|---|
| 교환권 코드 `vouchers.code` | 교환권마다 유일한 기본 키 | 직원이 입력한 코드로 교환권 한 건을 찾는다. |
| 교환 시각 `vouchers.redeemed_at` | 미사용은 NULL, 최초 교환 시 DB가 시각을 기록 | 이미 사용했는지 판정하고 복원 전후를 대조한다. |
| 등록 교환권 수 `total` | 교환권 전체 행 수 | 발급해 둔 교환권 규모를 본다. |
| 사용 교환권 수 `redeemed` | 교환 시각이 있는 행의 수 | 실제로 처리된 교환 건수를 확인한다. |
| 미사용 교환권 수 | 필요 시 전체 수에서 사용 수를 빼서 계산 | 아직 사용되지 않은 교환권이 어느 정도 남았는지 파악한다. |

직원용 요약 API는 `COUNT(*)`와 `COUNT(*) FILTER (WHERE redeemed_at IS NOT NULL)`로 전체·사용 건수를 집계한다. 현장 운영자는 두 수치를 보고 교환 진행 정도를 파악할 수 있다. 이 데이터 모델은 교환권 사용 상태를 중심으로 구성했다. 상품별 재고를 관리하려면 상품 식별자, 입고·출고 기록과 재고 감소 규칙을 별도로 설계해야 한다.

<!-- proof  -->
<a id="figure-2"></a>

**그림 2. 교환권 스키마와 전체·사용 건수 집계 코드**

![교환권 스키마와 전체·사용 건수 집계 코드](popup-pass-images/figure-02.png)
<!-- /proof -->

## 1.4 행사 규모와 요청량

2024년 ‘가비지타임’ 팝업에는 약 2주간 2만 명, 용산 아이파크몰 ‘치이카와’ 팝업에는 열흘간 약 3만 명이 방문했다. 2026년 더현대 서울 ‘치이카와 클리닉’은 사전예약 오픈 직후 대기열이 생기고 개장 첫 4일의 입장 회차가 매진됐다.[^gabitime][^chiikawa][^clinic]

행사 한 곳에서 하루 1,500건, 월 14일 운영으로 21,000방문을 가정했다. 방문 1건에 안내 조회, 교환권 조회, 직원의 교환 처리까지 HTTP 요청 3건을 배정했다.

| 시나리오 | 계산 | 활용 |
|---|---:|---|
| 평상시 중 가장 붐비는 시간 | 하루 방문의 40%인 600건 × 요청 3건 ÷ 30분 = 1 RPS | 현장 운영 규모를 설명하는 평균 피크 |
| 오픈 직후 집중 | 10초 동안 이용 흐름 100건 × 요청 3건 ÷ 10초 = 30 RPS | 순간 요청 집중을 가정한 시험 기준 |
| 성장 시험 | 30 RPS × 10 = 300 RPS | 요청량이 열 배로 늘어나는 상황 재현 |
| 확장과 병목 시험 | 150 RPS에서 HPA, 375 RPS에서 DB 연결 풀 | 확장 동작과 고부하 병목을 따로 확인 |

1 RPS와 30 RPS의 산식에는 조회와 교환 요청이 함께 들어 있다. 실제 k6 시험은 한 단계 더 까다로운 조건으로 구성했다. 요청을 조회 화면에 분산시키면 일부는 DB 쓰기 없이 끝난다. 대신 각 요청이 교환권 상태를 조회하고 사용할 수 있으면 기록을 남기는 `POST /api/redeem`으로 집중시켰다. 예를 들어 300 RPS 시험은 초당 300건을 교환 처리에 보낸다는 의미다. 이 입력값은 팝업 전체 서비스의 실제 방문 실적과 구분해 해석했다.

# 2. 설계 | 교환 처리와 인프라 구성

## 2.1 교환 요청 처리

직원 인증을 통과하면 서버는 입력 코드의 형식을 확인한다. 같은 교환권이 여러 교환대에서 비슷한 시각에 들어와도, PostgreSQL은 **교환 시각이 비어 있는 행만** 바꾼다. 처리에 성공한 요청에는 지급 안내를 띄우고, 갱신할 행이 없으면 코드를 조회해 이미 교환한 경우와 잘못된 코드를 구분한다.

<!-- diagram -->

![교환 처리 흐름](popup-pass-images/diagram-01.png)

<!-- /diagram -->

```sql
UPDATE vouchers
SET redeemed_at = clock_timestamp()
WHERE code = %s AND redeemed_at IS NULL
RETURNING code;
```

이 SQL의 핵심은 ‘사용 여부 확인’과 ‘사용 시각 기록’을 한 명령 안에서 처리한다는 점이다. 서버가 교환 가능 여부를 먼저 읽어 둔 뒤 별도로 쓰면, 두 직원의 요청이 같은 미사용 상태를 읽을 수 있다. 조건을 DB 갱신문에 넣으면 먼저 처리된 요청이 사용 시각을 남기고 뒤 요청은 조건을 만족하지 못한다. DB 오류가 발생하면 서버는 503을 반환하고 교환을 실패로 처리한다.

<!-- proof  -->
<a id="figure-3"></a>

**그림 3. 미사용 교환권 갱신과 중복 교환 분기**

![미사용 교환권 갱신과 중복 교환 분기](popup-pass-images/figure-03.png)
<!-- /proof -->

## 2.2 Kubernetes 구성과 워커 분산

Helm 차트는 앱 Deployment, Service, HPA와 PDB를 관리한다. Pod은 앱이 실행되는 단위이고, 워커는 Pod를 실행하는 서버다. 평소에는 두 워커에 앱 Pod를 하나씩 배치했다. 워커 A가 멈춰도 워커 B에서 실행 중인 앱은 요청을 처리할 수 있고, Kubernetes는 사용할 수 있는 워커에 대체 Pod를 띄워 필요한 개수를 다시 맞춘다. 장애 직후의 실제 요청 영향은 S1에서 별도로 확인했다.

<!-- diagram -->

![Kubernetes 배포와 관측 구성](popup-pass-images/diagram-02.png)

<!-- /diagram -->

Service는 앱 Pod의 주소가 바뀌어도 일정한 접점을 제공한다. 준비 상태 검사는 `/healthz` 응답으로 트래픽을 받을 수 있는지를 확인한다. PDB는 계획된 유지보수에서 앱 Pod를 한꺼번에 내리는 상황을 줄이기 위한 설정이다. 워커가 갑자기 꺼졌을 때의 요청 손실은 S1 결과로 확인했다. 시연은 `kubectl port-forward`를 사용했고, k6는 클러스터 안의 Service 주소로 요청했다.

<!-- proof  -->
<a id="figure-4"></a>

**그림 4. 서로 다른 두 워커에 배치된 정상 앱 Pod**

![서로 다른 두 워커에 배치된 정상 앱 Pod](popup-pass-images/figure-04.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-5"></a>

**그림 5. 앱 Pod 분산, 준비 상태 검사와 Service 선택 조건**

![앱 Pod 분산, 준비 상태 검사와 Service 선택 조건](popup-pass-images/figure-05.png)
<!-- /proof -->

## 2.3 CloudStack 네트워크와 검증 환경

CloudStack 복구 환경은 앱 기능 시험과 데이터 복원을 반복할 수 있도록 별도 VM과 네트워크로 구성했다. Terraform은 격리 네트워크에 edge, 앱 VM 두 대, PostgreSQL VM을 만든다. 이 환경의 DB에는 테스트 교환권만 저장한다. 기존 Kubernetes 앱이 사용하던 DB와 복구 시험의 DB를 분리해, 테스트 DB를 삭제하는 동안 Kubernetes 실험 환경의 데이터가 유지되도록 했다.

관리자 단말은 VPN에서 승인된 출발지로 접속한다. CloudStack의 진입 IP에서 TCP 2201을 edge의 SSH 22번으로 전달하고, 앱과 DB는 격리 네트워크의 사설 주소를 사용한다. 웹 시연을 할 때는 SSH 터널로 edge의 Nginx에 접근했고, 검증한 앱 응답은 app1에서 받았다. Terraform이 생성한 app2는 VM 구성에 포함되며, 앱 요청의 분산·확장 검증은 앞 절의 Kubernetes 환경에서 수행했다.

<!-- diagram -->

![CloudStack 테스트 환경 접속 경로](popup-pass-images/diagram-03.png)

<!-- /diagram -->

<!-- proof same-row -->
<a id="figure-6"></a>

**그림 6. 별도 CloudStack 복구 환경의 edge·app1·app2·db VM과 격리 네트워크**

![별도 CloudStack 복구 환경의 edge·app1·app2·db VM과 격리 네트워크](popup-pass-images/figure-06-edge.png)

![별도 CloudStack 복구 환경의 edge·app1·app2·db VM과 격리 네트워크](popup-pass-images/figure-06-app1.png)

![별도 CloudStack 복구 환경의 edge·app1·app2·db VM과 격리 네트워크](popup-pass-images/figure-06-app2.png)

![별도 CloudStack 복구 환경의 edge·app1·app2·db VM과 격리 네트워크](popup-pass-images/figure-06-db.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-7"></a>

**그림 7. TCP 2201→22 SSH 포워딩과 edge에서 확인한 테스트 앱 응답**

![TCP 2201→22 SSH 포워딩과 edge에서 확인한 테스트 앱 응답](popup-pass-images/figure-07-config.png)

![TCP 2201→22 SSH 포워딩과 edge에서 확인한 테스트 앱 응답](popup-pass-images/figure-07-health.png)
<!-- /proof -->

## 2.4 왜 앱을 복제하고, DB는 하나로 운영했는가

앱을 여러 개 띄우면 한 앱이 내려가도 다른 앱이 요청을 받을 수 있다. 요청이 늘어날 때 HPA가 Pod를 더 만들면 앱 처리 작업도 나눌 수 있다. 다만 두 앱이 같은 교환권을 처리할 수 있으므로 사용 기록은 공통 DB에서 확인한다. 앱마다 따로 사용 여부를 관리하면 한쪽에서 이미 지급한 교환권을 다른 쪽에서 다시 승인할 수 있다.

| 검토한 부분 | 적용한 구성과 이유 | 다음 규모에서 검토할 대안 |
|---|---|---|
| 앱 서버 한 대와 두 대 | 두 워커에 앱을 하나씩 두어 워커 한 대가 멈춰도 앱이 남도록 구성 | 복귀 후 재분산과 장애 직후의 트래픽 전달을 따로 관리 |
| 고정 복제본과 HPA | 용량 비교는 두 Pod로 고정하고, 150 RPS 자동 확장 시험에서 2→3 확인 | 복제본이 늘 때 PostgreSQL 연결 풀 합계가 DB 허용량을 넘지 않도록 크기 조정 |
| PostgreSQL 단일 DB와 복제 DB | 한 교환권의 상태를 한 DB에서 관리하고, 장애 후에는 검증된 백업으로 복원하는 구성을 선택 | 여러 행사나 무중단 지급이 필요한 경우 복제·자동 전환·시점 복구 검토 |
| Redis 캐시 | Compose에서 안내 페이지를 캐시해 동작을 시험했다. 최종 Kubernetes의 목표는 교환 처리 안정성과 확장이었고, 주요 병목도 DB의 반복 접속에서 나타나 Redis 서버 대신 DB 연결 재사용을 우선 적용했다. | 안내 조회량이 큰 배포에서만 비용과 운영 복잡도를 비교해 다시 검토 |

Nginx는 CloudStack 테스트 edge에서 앱으로 요청을 전달했다. 템플릿에는 정적인 행사 안내 응답만 짧게 저장하는 규칙이 들어 있다. Redis 실험과 Nginx 설정은 각각 별도 환경의 구현 근거다. 최종 Kubernetes 서비스에서 성능 향상을 수치로 확인한 적용은 DB 연결 풀이다.

<!-- proof  -->
<a id="figure-8"></a>

**그림 8. 150 RPS 확장 시험에서 HPA의 복제본 2→3 변화**

![150 RPS 확장 시험에서 HPA의 복제본 2→3 변화](popup-pass-images/figure-08.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-9"></a>

**그림 9. DB VM 교체 시험에서 복원된 기존 교환 시각**

![DB VM 교체 시험에서 복원된 기존 교환 시각](popup-pass-images/figure-09.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-10"></a>

**그림 10. Redis 안내 캐시의 MISS·HIT·BYPASS 확인**

![Redis 안내 캐시의 MISS·HIT·BYPASS 확인](popup-pass-images/figure-10.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-11"></a>

**그림 11. Helm의 설정·Secret 참조와 CloudStack Nginx의 안내 경로 캐시 설정**

![Helm의 설정·Secret 참조와 CloudStack Nginx의 안내 경로 캐시 설정](popup-pass-images/figure-11-helm.png)

![Helm의 설정·Secret 참조와 CloudStack Nginx의 안내 경로 캐시 설정](popup-pass-images/figure-11-nginx.png)
<!-- /proof -->

# 3. 구축 | 코드 배포와 재현

## 3.1 배포 흐름과 역할별 코드

Kubernetes에서는 앱 이미지를 빌드하고 검사한 뒤 Helm으로 배포했다. CloudStack에서는 Terraform이 네트워크와 VM을 만들고, VM의 첫 부팅 때 cloud-init이 역할별 스크립트를 실행했다. 두 환경의 배포와 확인 순서는 아래와 같다.

<!-- diagram -->

![두 환경의 배포·검증 흐름](popup-pass-images/diagram-04.png)

<!-- /diagram -->

| 파일 | 실제 내용과 필요한 이유 |
|---|---|
| `terraform/provider.tf` / `.terraform.lock.hcl` | CloudStack Provider 종류와 버전을 고정한다. 다른 컴퓨터에서도 같은 Provider를 받아 같은 자원 정의를 해석할 수 있다. 적용에서는 v0.5.0을 썼다. |
| `terraform/main.tf` | 격리 네트워크, VM 네 대, 포워딩, 진입 IP 및 방화벽을 선언한다. VM마다 들어갈 앱 파일과 첫 부팅 스크립트를 준비한다. |
| `terraform/variables.tf` | 프로젝트 이름, 접속 가능한 CIDR, VM 사양, 비밀번호처럼 환경마다 달라지는 값을 구성에서 분리한다. |
| `terraform/outputs.tf` / `terraform.tfvars.example` | 적용 후 사용할 진입점과 사설 주소를 출력하고, 재배포용 입력 예시는 별도 파일에 둔다. |
| `config/app.sh` / `config/popup.service` | Flask와 Gunicorn 등 앱 의존성을 설치하고 systemd로 앱을 실행한다. |
| `config/db.sh` | PostgreSQL 초기화, 교환권 스키마와 DB 역할, 앱의 접근 범위를 설정한다. |
| `config/edge.sh` / `terraform/nginx.tftpl` | Nginx와 모니터링 프로세스 설치, 테스트 앱에 요청을 전달하는 설정을 구성한다. |

Kubernetes 차트는 `charts/popup-qr/`, 실제 블록을 나눠 둔 이미지 소스는 `containers/`, 실험별 요청 스크립트는 `tests/k6/`에 있다. Kubernetes Deployment와 증빙이 사용한 이미지 태그는 `0.1.4-dbpool-os-patch`다.

<!-- proof  -->
<a id="figure-12"></a>

**그림 12. Terraform 변수 제약, 입력 예시, 출력 정의와 부팅 스크립트 연결**

![Terraform 변수 제약, 입력 예시, 출력 정의와 부팅 스크립트 연결](popup-pass-images/figure-12-variables.png)

![Terraform 변수 제약, 입력 예시, 출력 정의와 부팅 스크립트 연결](popup-pass-images/figure-12-example.png)

![Terraform 변수 제약, 입력 예시, 출력 정의와 부팅 스크립트 연결](popup-pass-images/figure-12-outputs.png)

![Terraform 변수 제약, 입력 예시, 출력 정의와 부팅 스크립트 연결](popup-pass-images/figure-12-bootstrap.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-13"></a>

**그림 13. Helm 검사 결과와 실제 배포 이미지 및 Ready 2**

![Helm 검사 결과와 실제 배포 이미지 및 Ready 2](popup-pass-images/figure-13.png)
<!-- /proof -->

## 3.2 Terraform 코드 검사와 실제 생성 범위

Terraform 관리 대상은 네트워크 1개, VM 4대, 진입 IP 1개, 송신 방화벽 1개, SSH 인바운드 방화벽 1개, SSH 포트 포워딩 1개다. 템플릿과 오퍼링은 CloudStack의 기존 정보를 조회해 사용한다. 자원 생성 수는 계획에 나타난 관리 대상 9개로 집계했다.

제출 준비 폴더에서 `init -backend=false`로 로컬 구성을 초기화한 후 `fmt -check -recursive`, `validate`, `tflint`를 실행했다. Terraform 문법과 구성은 유효했고 TFLint는 종료 코드 0이었다. 실제 생성 가능 여부는 Provider가 연결된 상태의 plan과 apply에서 확인했다. 그래서 문법을 검사한 기록, 어떤 자원을 조작할지 검토한 계획, 실제 자원 생성 결과를 순서대로 보관했다.

제출 폴더의 `terraform/` 디렉터리에서 다음 명령을 실행했다.

```bash
terraform init -backend=false -input=false -lockfile=readonly
terraform fmt -check -recursive
terraform validate -no-color
tflint
printf 'TFLint exit code: %s\n' "$?"
```

<!-- proof  -->
<a id="figure-14"></a>

**그림 14. Terraform fmt·validate와 TFLint 검사 결과**

![Terraform fmt·validate와 TFLint 검사 결과](popup-pass-images/figure-14.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-15"></a>

**그림 15. 최초 생성 계획과 네트워크·VM 생성 및 egress 오류 기록**

![최초 생성 계획과 네트워크·VM 생성 및 egress 오류 기록](popup-pass-images/figure-15-plan.png)

![최초 생성 계획과 네트워크·VM 생성 및 egress 오류 기록](popup-pass-images/figure-15-apply.png)
<!-- /proof -->

## 3.3 전체 삭제 후 다시 만들기

복구 실험에서 기존 테스트 VM 네 대, 네트워크, 연결 규칙을 한 번 지운 다음 Terraform 소스로 다시 만들었다. 먼저 테스트 DB의 교환 기록을 추출해 백업 파일을 열 수 있는지 확인했다. 다음으로 삭제 계획에 나온 자원 9개가 기존 테스트 환경에 속하는지 이름과 식별자로 대조했다. 삭제 적용 후 새 생성 계획을 적용하자 네트워크와 VM 네 대가 새 식별자로 생성됐다.

| 단계 | 실제 결과 |
|---|---|
| 삭제 전 | 테스트 교환 기록 백업, 파일 읽기·체크섬 검증, 삭제 계획의 9개 대상 확인 |
| 재생성 | 새 네트워크와 edge·db·app1·app2 생성. 송신 방화벽 한 항목에서 CloudStack 530 오류 발생 |
| 복구 조치 | VM을 유지하면서 송신 규칙을 별도로 재적용해 성공. 구성에 VM 생성 이후 egress 처리를 수행하는 의존성을 추가 |
| 최종 확인 | 백업을 새 DB에 복원해 교환 시각을 비교하고, 상태 확인과 QR 화면을 확인 |

당시 복구는 **첫 적용에서 VM을 생성하고, 이어서 송신 방화벽만 재적용한 두 단계**였다. 재적용까지 포함해 전체 환경의 사용 상태를 복구했다. 이 결과와 4장의 DB VM 한 대 교체 시험을 구분한다.

재생성 당시 터미널 기록에서 VM 생성 완료 행을 발췌했다.

```text
cloudstack_instance.vm["edge"]: Creation complete after 56s
cloudstack_instance.vm["db"]: Creation complete after 56s
cloudstack_instance.vm["app1"]: Creation complete after 56s
cloudstack_instance.vm["app2"]: Creation complete after 56s
```

<!-- proof  -->
<a id="figure-16"></a>

**그림 16. 전체 삭제·재생성 계획, egress 530 및 해당 규칙의 재적용 성공**

![전체 삭제·재생성 계획, egress 530 및 해당 규칙의 재적용 성공](popup-pass-images/figure-16-destroy.png)

![전체 삭제·재생성 계획, egress 530 및 해당 규칙의 재적용 성공](popup-pass-images/figure-16-plan.png)

![전체 삭제·재생성 계획, egress 530 및 해당 규칙의 재적용 성공](popup-pass-images/figure-16-apply.png)

![전체 삭제·재생성 계획, egress 530 및 해당 규칙의 재적용 성공](popup-pass-images/figure-16-repair.png)
<!-- /proof -->

# 4. 검증 | 기능, 부하, 가용성과 복구

## 4.1 서비스 기능과 중복 교환 차단

미사용 테스트 교환권 `smoke-019998`를 인증된 스태프 화면에서 두 번 제출했다. 첫 번째 결과는 ‘교환 완료’였고, 안내 화면은 사은품 지급을 표시했다. 두 번째 결과는 ‘이미 교환됨’이었으며 교환 기록이 있다는 메시지가 표시됐다. 서버가 두 번째 요청에 지급 안내를 보여주지 않는 것을 확인했다.

| 관측 순서 | 동작 | 실제 화면 |
|---|---|---|
| 1 | 미사용 코드 입력 | `smoke-019998` |
| 2 | 첫 요청 제출 | 교환 완료 |
| 3 | 같은 코드 다시 제출 | 이미 교환됨 |

<!-- proof same-row -->
<a id="figure-17"></a>

**그림 17. 시연용 코드 smoke-019998 입력, 최초 교환 성공, 재입력 차단**

![시연용 코드 smoke-019998 입력, 최초 교환 성공, 재입력 차단](popup-pass-images/figure-17-input.png)

![시연용 코드 smoke-019998 입력, 최초 교환 성공, 재입력 차단](popup-pass-images/figure-17-success.png)

![시연용 코드 smoke-019998 입력, 최초 교환 성공, 재입력 차단](popup-pass-images/figure-17-duplicate.png)
<!-- /proof -->

## 4.2 k6 시험에서 사용한 코드와 지표

Kubernetes 안에서 k6 Job을 실행해 Service의 교환 API에 요청을 보냈다. 시험 데이터에는 `peak-006501`처럼 실험 종류를 나타내는 문자열과 일련번호가 붙는다. 교환에 성공한 코드는 다시 승인되지 않으므로, 실험마다 시작 번호와 사용하는 코드 구간을 정했다. 그래야 이전 시험에서 처리된 교환권이 섞여 ‘이미 교환됨’ 응답이 늘어나는 일을 피할 수 있다. k6의 `VOUCHER_PREFIX`와 `FIRST_CODE`가 이 값을 지정한다.

| 항목 | 의미 |
|---|---|
| 목표 요청률 | k6가 초당 시작하도록 설정한 교환 요청 수 |
| 실제 요청률 | k6가 보낸 요청 수를 시험 시간으로 나눈 값 |
| p95 | 요청의 95%가 이 시간 안에 응답받았다는 뜻 |
| HTTP 실패율 | 실제로 보냈던 요청 중 k6가 실패로 분류한 비율 |
| 시작하지 못한 요청 | k6의 `dropped_iterations`. 예약했지만 시험 중 시작하지 못한 실행 횟수 |

이 스크립트는 실행 한 번에 교환 API를 한 번 호출한다. 따라서 k6의 `dropped_iterations`는 예정된 시점에 시작하지 못한 교환 요청 수에 해당한다. HTTP 실패율은 실제로 전송한 요청을 기준으로 계산한다.

목표 요청률과 시간, 실제 요청률, p95, 실패율 및 시작하지 못한 요청은 [그림 18](#figure-18)의 k6 집계에서 확인했다.

## 4.3 부하 시험과 DB 연결 풀 적용 결과

앱 Pod를 두 개로 고정하고 30, 150, 225, 300, 375 RPS에서 교환 API를 시험했다. 300 RPS까지 p95 응답 시간은 31~36ms였고, 예정된 요청을 모두 시작했다. 375 RPS에서는 p95가 약 501ms로 늘었고, 예정된 요청 중 144건을 시작하지 못했다. 이 지연이 나타난 조건에서 연결 풀의 효과를 확인하기 위해 적용 후에도 375 RPS로 다시 시험했다.

| 목표 375 RPS | 적용 전 | 적용 후 |
|---|---:|---:|
| 실제 요청률 | 372.6 RPS | 374.9 RPS |
| p95 | 500.98ms | 11.995ms |
| HTTP 실패율 | 0% | 0% |
| 시작하지 못한 요청 | 144건 | 6건 |

적용 전에는 교환 요청마다 PostgreSQL에 새로 연결했다. 응답이 지연되면 k6의 가상 사용자가 앞선 요청을 처리하느라 예정된 다음 요청을 제때 시작하기 어려워진다. 연결 풀 적용 후에는 열린 연결을 재사용했다. p95가 약 501ms에서 12ms로 줄었고, 시작하지 못한 요청은 144건에서 6건으로 줄었다. k6가 예정된 요청을 더 많이 시작하면서 실제 요청률도 372.6 RPS에서 374.9 RPS로 늘었다.

별도의 150 RPS·90초 HPA 시험은 복제본 2→3, 성공 13,501건, p95 31.88ms를 기록했다. 앱 두 개를 고정한 병목 비교와 HPA 확장 시험은 시험 조건과 분석 목적을 따로 적었다.

<!-- proof  -->
<a id="figure-18"></a>

**그림 18. 375 RPS·60초 k6 시험의 연결 풀 적용 전후 집계**

![375 RPS·60초 k6 시험의 연결 풀 적용 전후 집계](popup-pass-images/figure-20.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-19"></a>

**그림 19. Grafana의 교환 요청률과 p95 추이. 12월 11일 19:27~19:46 KST**

![Grafana의 교환 요청률과 p95 추이. 12월 11일 19:27~19:46 KST](popup-pass-images/grafana-load.png)
<!-- /proof -->

왼쪽의 부하 구간은 연결 풀 적용 전이고 오른쪽은 적용 후다. 두 시험의 k6 시작 시각은 각각 19:28:09와 19:44:17 KST였다. 앞 표의 수치는 각 60초 시험의 k6 집계에서 가져왔다.

HPA의 2→3 확장 기록은 [그림 8](#figure-8)에 있다.

## 4.4 SLI·SLO를 실제 결과에 대입하기

| 관측 지표 | 판단 기준 | 결과 |
|---|---|---|
| 교환 API p95 | 1초 이하 | 375 RPS 기준선 500.98ms, 개선 후 11.995ms. 둘 다 목표 충족. |
| 교환 API HTTP 실패율 | 1% 미만 | 375 RPS 적용 전후 각각 0%. k6가 시작하지 못한 요청은 따로 집계했다. |
| 워커 장애 주입 시험의 `/healthz` 성공률 | 99.5% 이상 | 최초 시험 322/331(97.28%), 미달. 동시 재시험의 기존 경로 305/331(92.15%), 미달. 개선 경로 331/331(100%), 달성. |

연결 풀 적용 전후 모두 교환 API의 지연과 HTTP 실패율 목표를 충족했다. 적용 후에는 같은 목표 요청률에서 응답이 빨라지고 k6가 예정된 요청을 더 많이 보냈다. S1 최초 시험에서는 상태 확인 331건 중 9건이 시간 초과됐다. 재시험에서는 앱 Pod에 직접 상태를 확인하고 응답하는 Pod에만 요청을 전달하는 프록시를 추가했다. 같은 워커 장애에서 기존 경로는 92.15%, 프록시 경로는 100%를 기록했다. 전달 대상 선정 코드와 장애 직후 교환 결과는 5.3절에 정리했다.

판정에 사용한 원본은 375 RPS k6 결과([그림 18](#figure-18)), S1 최초 시험([그림 21](#figure-21)), S1 동시 재시험([그림 28](#figure-28))이다.

## 4.5 워커 장애에서 어떤 시각을 측정했는가

사용자 영향은 일정 간격으로 보낸 `/healthz` 요청에서 확인했다. VM 중지 기록은 장애를 언제 주입했는지를 알려주고, HTTP 로그는 그중 실제 요청이 언제 시간 초과됐는지를 보여준다. 대체 Pod 준비 상태는 복제본 수를 회복한 시점이고, 복귀 워커의 Pod 재분산은 다음 워커 장애를 대비한 배치 상태가 돌아온 시점이다.

| 신호 | 실측 | 그 시각이 의미하는 것 |
|---|---|---|
| 워커 중지 완료 | 17:33:22 KST | CloudStack에서 워커 정지 작업이 끝났다. |
| 첫~마지막 HTTP 시간 초과 | 17:33:22~17:34:02, 그 사이 9건 | 40초 폭 안에서 시간 초과가 관측됐다. |
| 생존 워커 대체 Pod 준비 | 17:39:15 | 남은 워커에서 새 앱 Pod가 Ready로 확인됐다. |
| 복귀 워커 Ready | 17:43:01 | Kubernetes가 돌아온 워커를 Ready로 표시했다. |
| 워커 간 재분산 | 17:43:38, Ready 뒤 37초 | 두 워커에서 앱을 한 개씩 실행하는 상태를 다시 확인했다. |
| VM 시작 완료 | 17:42:45 | CloudStack이 워커 시작 작업을 완료했다. |

<!-- proof  -->
<a id="figure-20"></a>

**그림 20. CloudStack의 S1 워커 중지·시작 작업 기록. 12월 12일 KST**

![CloudStack의 워커 중지 요청 기록](popup-pass-images/figure-24-stop.png)

![CloudStack의 S1 워커 중지·시작 작업 기록. 12월 12일 KST](popup-pass-images/figure-24.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-21"></a>

**그림 21. S1 최초 시험의 HTTP 200 예시, 시간 초과 9건, 성공 322/331**

![S1 최초 시험의 HTTP 200 예시, 시간 초과 9건, 성공 322/331](popup-pass-images/figure-25.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-22"></a>

**그림 22. S1 최초 시험의 워커 NotReady, 대체 Pod 준비, 워커 복귀 및 재분산 기록(UTC)**

![S1 최초 시험의 워커 NotReady, 대체 Pod 준비, 워커 복귀 및 재분산 기록(UTC)](popup-pass-images/figure-26.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-23"></a>

**그림 23. S1 최초 시험의 가용 복제본 2→1→2 추이. 12월 12일 17:32~17:45 KST**

![S1 최초 시험의 가용 복제본 2→1→2 추이. 12월 12일 17:32~17:45 KST](popup-pass-images/grafana-s1-replicas.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-24"></a>

**그림 24. Alertmanager에 기록된 PopupQRReplicasLow 경보. 12월 12일 18:04:06 KST**

![Alertmanager에 기록된 PopupQRReplicasLow 경보. 12월 12일 18:04:06 KST](popup-pass-images/figure-27.png)
<!-- /proof -->

Alertmanager 캡처의 경보 시각은 위 최초 시험의 관측 구간 이후다.

## 4.6 PostgreSQL 백업과 복원 확인

교환 처리 후 PostgreSQL에서 테스트 코드 `smoke-000001`의 교환 시각을 조회했다. `pg_dump`로 백업한 뒤 `pg_restore --file=/dev/null`로 아카이브를 읽어 확인하고 SHA-256을 계산했다. 먼저 별도 DB에 복원해 명령과 파일을 점검했고, 인프라 삭제·재생성 뒤에는 새 DB에 복원해 교환 기록과 앱 상태를 확인했다.

| 확인 단계 | 관측 결과 |
|---|---|
| 백업 전 교환 기록 | `smoke-000001`, `2026-12-12T11:23:10.606703+00:00` |
| 별도 DB 복원 리허설 | 같은 값 복원. 별도 DB 생성·복원·확인 0.921초 |
| 재생성된 DB에서 조회 | 같은 코드와 시각이 일치 |
| 애플리케이션 확인 | 새 DB를 사용하는 앱의 `/healthz` 정상 응답, QR 화면 확인 |

<!-- proof  -->
<a id="figure-25"></a>

**그림 25. 백업 전 교환 레코드, 백업 검증 및 SHA-256 계산 결과**

![백업 전 교환 레코드, 백업 검증 및 SHA-256 계산 결과](popup-pass-images/figure-29.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-26"></a>

**그림 26. 전체 재생성 후 기존 교환 시각 복원, /healthz 응답 및 QR 페이지 확인**

![전체 재생성 후 기존 교환 시각 복원, /healthz 응답 및 QR 페이지 확인](popup-pass-images/figure-30.png)
<!-- /proof -->

## 4.7 DB VM 교체와 RTO·RPO

행사 중 DB VM을 잃는 상황에 대비해 테스트 DB VM 한 대를 삭제했다가 다시 만들고, 백업으로 복원했다. 백업 직후 별도의 교환권 기록을 추가했다. 복원 후 기존 교환 시각이 돌아오는지, 백업을 끝낸 뒤 추가한 기록이 복원 데이터에 포함되는지 각각 조회했다. 백업 사본이 어떤 시점까지의 데이터를 보존했는지 확인하기 위한 절차다.

운영 목표로 **RTO 3분 이내, RPO 10분 이내**를 제안한다. RTO 3분은 교환대의 접수를 짧게 보류한 뒤 재개할 수 있는 운영 기준이다. RPO 10분은 백업으로 되돌아갔을 때 현장에서 별도 대조해야 하는 교환 기록의 범위를 제한하기 위한 기준이다. 피크 가정의 30분당 600방문에서는 이 기간에 해당하는 방문이 최대 약 200건 규모가 될 수 있으므로, 실제 운영 시에는 직원의 지급 기록을 대조한 뒤 해당 구간의 교환을 재개하는 절차가 필요하다. 이 기준은 운영 제안이며 시험 당시 자동 백업 주기를 설정한 값과는 다르다.

| 한국 시각 | 단계 |
|---|---|
| 12/12 23:53:16.752073 | 백업 파일 저장 시각 |
| 12/12 23:58:52.761949 | T0. 테스트 DB VM 교체 시작 |
| 12/12 23:59:03 / 23:59:16 | 구 DB VM 삭제 완료 / 새 DB VM 배포 완료 |
| 12/13 00:00:55.393678 | T1. PostgreSQL 복원과 두 기록의 조회 확인 완료 |

| 지표 | 이번 실험 | 제안한 운영 기준 |
|---|---:|---:|
| RTO · T1−T0 | 122.632초 | 3분 이내 |
| RPO · T0−백업 파일 저장 시각 | 336.010초 | 10분 이내 |
| 기록 확인 | 기존 코드의 교환 시각 일치, 백업 후 추가한 표식 0건 | 백업 시점 이후 기록은 지급 내역과 대조 |

이번 실험에서 두 수치는 제안 범위에 들어왔다. RTO에는 VM 교체, SSH 접속·초기 설정 대기, 복원과 조회 시간이 포함됐다. RPO에는 백업 저장 뒤 교체를 다시 시작할 때까지 대기한 시간이 포함됐다. 앱의 상태 확인은 T1 뒤 별도 확인했고, 정상 응답했다.

<!-- proof  -->
<a id="figure-27"></a>

**그림 27. DB VM 교체 시험의 백업 시각, T0·T1, RPO·RTO 및 앱 응답**

![DB VM 교체 시험의 백업 시각, T0·T1, RPO·RTO 및 앱 응답](popup-pass-images/figure-32.png)
<!-- /proof -->

백업 전 교환 시각은 [그림 25](#figure-25)에, DB VM 교체 후 같은 교환 시각과 표식 0건 및 앱 응답은 [그림 27](#figure-27)에 있다.

# 5. 사고 대응 | 워커 장애와 트래픽 급증

## 5.1 S1 워커 장애 · 상황과 목표

행사 도중 앱 Pod가 실행 중인 워커 한 대가 갑자기 멈추면, 남은 워커의 앱이 교환 요청을 계속 맡을 수 있어야 한다. 작업자는 워커 한 대를 중지하고, 상태 확인 응답과 준비된 Pod 수가 어떻게 바뀌는지 기록했다. 워커를 다시 시작한 뒤에는 새 Pod가 두 워커로 분산되는지도 확인했다.

장애 시험의 상태 확인 성공률 목표는 99.5%였다. 교환 창구에서 요청이 끊기면 직원이 코드를 다시 입력하거나 처리 여부를 확인해야 한다. 이를 고려해 대체 Pod가 준비되는 시각과 함께 워커 중지 직후의 요청 실패 건수를 기록했다.

## 5.2 S1 최초 실험 · 타임라인과 결과

| 12월 12일 KST | 시스템에서 관측한 내용 |
|---|---|
| 17:33:19 / 17:33:22 | 워커 중지 시작 / CloudStack 중지 완료 |
| 17:33:22~17:34:02 | `/healthz` 시간 초과 9건이 이 구간에 발생 |
| 17:39:10 / 17:39:15 | 정상 워커에 대체 Pod 등장 / Ready |
| 17:42:15 / 17:42:45 | 워커 시작 요청 / CloudStack 시작 완료 |
| 17:43:01 / 17:43:38 | 워커 Ready / 두 워커에 앱 Pod 1개씩 재분산 |

초기 시험에서 331건 중 322건이 성공했고 9건이 시간 초과됐다. 성공률은 **97.28%**로 목표에 미달했다. 워커 분산과 재스케줄링은 복제본 회복 단계에서 효과가 있었지만, 워커 중지 직후에는 사용자가 보낸 상태 확인 일부가 시간 초과됐다. 복귀 뒤 37초는 워커당 앱 Pod 하나가 돌아오기까지 걸린 시간이다. 최초 시간 초과가 관측된 40초 폭과는 서로 다른 구간이다.

최초 시험의 근거는 워커 중지·시작([그림 20](#figure-20)), HTTP 시간 초과 9건([그림 21](#figure-21)), 대체 Pod와 워커 복귀 로그([그림 22](#figure-22)), 가용 복제본 추이([그림 23](#figure-23))에서 확인할 수 있다.

## 5.3 S1 개선과 교환 API 재검증

워커 한 대가 멈춰도 남은 워커의 앱 Pod는 교환 요청을 처리할 수 있다. 장애 직후에도 이 Pod를 찾아 요청을 보내기 위해 관리 서버에 실험용 프록시를 띄웠다. 기존 ClusterIP Service와 Helm 설정은 그대로 두고, 같은 워커를 중지한 상태에서 두 경로를 동시에 시험했다. 프록시는 시험 동안 관리 서버의 로컬 주소에서만 열었다.

S1에서는 관리 호스트에서 시험용 프록시를 실행해 요청 경로를 바꿨다. 워커 수와 네트워크 구성은 유지했고 이 비교를 위해 Terraform 코드를 바꾸지 않았다.

### 전달 대상과 재시도 조건

프록시는 Kubernetes EndpointSlice에서 `ready` 상태인 Pod를 가져온 뒤, 각 Pod에 `/healthz`를 직접 호출했다. 아래 코드는 HTTP 200으로 응답한 Pod만 전달 대상 목록에 넣는 부분이다. 워커 중지 후 이 목록에 정상 응답하는 Pod 한 개가 남았다. 출처는 `s1-failover-test.py`의 `Backends.update()`이다.

```python
with ThreadPoolExecutor(max_workers=8) as checks:
    jobs = {
        pod: checks.submit(request, ip, port, "GET", "/healthz", 0.45)
        for pod, ip, port in ends.values()
    }
    up = tuple(sorted(ends[pod] for pod, job in jobs.items() if job.result()[1] == 200))
with self.lock:
    self.state = up
```

상태 조회는 실패 시 다른 후보를 시도할 수 있다. 교환 요청은 연결 자체가 실패한 경우에만 다음 후보로 보냈다. 연결 뒤 오류가 나면 DB에 교환 기록이 이미 남았을 수 있으므로, 프록시는 `outcome_unknown`을 응답하고 해당 요청을 다시 보내지 않았다. 출처는 같은 스크립트의 `Gateway.call()`이다.

```python
for pod, ip, port in backends.candidates():
    timeout = 0.55 if method == "GET" else 0.8
    state, status, result = request(ip, port, method, self.path, timeout, body, headers)
    if method == "POST" and state == "response_uncertain":
        self.respond(502, b'{"result":"outcome_unknown"}', pod)
        return
    if state != "response":
        continue
```

### 장애 주입과 재검증 결과

<!-- diagram -->

![워커 장애 동시 재시험 흐름](popup-pass-images/diagram-05.png)

<!-- /diagram -->

| 12월 13일 KST | 관측 |
|---|---|
| 02:27:53.082 | 개선 경로의 상태 확인에서 정상 응답 Pod 한 개가 남음 |
| 02:27:53.154 | 스크립트가 장애를 감지함 |
| 02:27:55.346~02:27:55.363 | 두 경로의 신규 교환 5건씩과 개선 경로의 동일 코드 재제출 결과 기록 |
| 02:32:44.194 | 두 경로의 상태 확인 집계 완료 |

| 같은 워커 중지에서의 비교 | 기존 ClusterIP Service | 실험용 프록시 경로 |
|---|---:|---:|
| `/healthz` 성공 / 전체 | 305 / 331 | 331 / 331 |
| 상태 확인 실패 | 26건 | 0건 |
| 성공률과 99.5% 판정 | 92.15% · 미달 | 100% · 달성 |
| 장애 감지 직후 신규 교환 승인 | 3 / 5 | 5 / 5 |
| 연결 실패로 끝난 교환 요청 | 2건 | 0건 |
| 이미 승인된 교환권 재제출 | — | HTTP 200, `already_redeemed` |

상태 확인은 워커 중지 전부터 두 경로에 1초 간격으로 각각 331건을 보냈다. 신규 교환은 장애 감지 직후 두 경로에 5건씩 보냈다. 프록시 경로의 상태 확인 성공률은 같은 시험의 기존 Service보다 7.85%p 높았다. 신규 교환은 응답 본문이 `redeemed`인 경우만 승인으로 집계했다. 프록시 경로에서 같은 교환권을 다시 제출했을 때는 HTTP 200과 `already_redeemed`가 반환됐다.

<!-- proof  -->
<a id="figure-28"></a>

**그림 28. S1 동시 재시험에서 정상 Pod 1개, 신규·중복 교환 응답과 두 경로의 최종 집계**

![S1 동시 재시험에서 정상 Pod 1개, 신규·중복 교환 응답과 두 경로의 최종 집계](popup-pass-images/figure-35.png)
<!-- /proof -->

## 5.4 S1 포스트모템

최초 시험에서는 워커 중지 완료와 첫 상태 확인 시간 초과가 17:33:22 KST에 함께 관측됐다. 이후 대체 Pod가 준비됐지만 상태 확인 331건 중 9건이 시간 초과돼 성공률은 97.28%였다. 워커가 복귀한 뒤 두 워커에 앱 Pod 한 개씩 다시 배치되기까지는 37초가 걸렸다.

장애 직후의 요청 처리를 개선하기 위해, 재시험에서는 직접 상태 확인을 통과한 Pod로 요청을 보내는 실험용 프록시를 추가했다. 기존 Service의 상태 확인 성공률은 92.15%, 프록시 경로는 100%였다. 장애 감지 직후 신규 교환 승인도 5건 중 3건에서 5건 중 5건으로 늘었고, 승인한 교환권을 다시 제출하면 ‘이미 교환됨’으로 응답했다. 실제 서비스에 이 방식을 적용할 때는 프록시 한 대의 장애에도 교환 요청을 받을 수 있도록 진입점을 이중화하고, 행사 피크에 해당하는 교환 부하에서 워커 장애 시험을 반복한다.

## 5.5 S2 요청 급증 · 상황과 타임라인

예약이나 행사 시작 알림 뒤 짧은 시간에 교환 요청이 평소의 여러 배로 늘 수 있다. 30 RPS에서 300 RPS까지 요청률을 10배로 높였다. 목표는 앱 Pod 두 개로 교환 API의 p95를 1초 이하, HTTP 실패율을 1% 미만으로 유지하는 것이었다. 요청률을 더 늘렸을 때 어떤 단계가 지연을 만드는지 확인하기 위해 375 RPS에서도 시험했다.

| 12월 11일 KST | 실제 조치와 관측 |
|---|---|
| 19:17:17 | 30→300 RPS 시험의 CPU 로그 첫 시각. 두 앱 Pod를 두고 단계별 지연·실패를 확인했다. |
| 19:28:09 | 375 RPS 기준선 시험을 시작했다. 60초 집계에서 p95는 500.98ms, 미실행은 144건이었다. |
| 원인 검토 및 조치 | 교환 요청이 기존 DB 연결을 재사용하도록 코드를 수정하고 연결 풀을 적용한 이미지를 배포했다. |
| 19:44:14 | 연결 풀을 적용한 재시험 CPU 로그의 첫 시각. |
| 19:44:17 | k6 375 RPS 재시험 집계를 시작했다. |

<!-- proof  -->
<a id="figure-29"></a>

**그림 29. 교환 경로의 연결 풀 초기화와 연결 대여·반납 코드**

![교환 경로의 연결 풀 초기화와 연결 대여·반납 코드](popup-pass-images/figure-36.png)
<!-- /proof -->

## 5.6 S2 개선 전후와 포스트모템

S2에서는 Terraform으로 관리하는 VM과 네트워크를 그대로 두고 Kubernetes에서 앱 이미지를 교체했다. 두 시험의 목표 부하는 375 RPS로 맞췄다. 연결 풀 적용 후 실제 요청률은 372.6→374.9 RPS, p95는 500.98→11.995ms, 시작하지 못한 요청은 144→6건으로 개선됐다. 비교의 핵심은 같은 요청률에서 교환 요청이 DB 연결을 반복 생성하는 비용을 줄인 데 있다.

연결 풀을 적용한 뒤에도 375 RPS에서 k6가 시작하지 못한 요청이 6건 있었다. 행사 시간대에 지속해서 처리할 수 있는 부하는 장시간 시험으로 확인한다. 앱 Pod를 늘리면 DB에 열린 연결의 총수도 늘 수 있으므로 앱 프로세스 수, 프로세스당 연결 풀 크기, PostgreSQL 연결 상한을 함께 정한다.

같은 목표 375 RPS의 k6 결과는 [그림 18](#figure-18), Grafana의 교환 요청률과 지연 추이는 [그림 19](#figure-19), 연결 풀 구현은 [그림 29](#figure-29)에 있다.

# 6. 운영 검토 | 보안, AI 활용과 비용

## 6.1 보안 · 접속 허용 범위와 최소 권한

| 경로 | 필요한 통신 | 실제 설정 |
|---|---|---|
| 관리자 단말 → edge | VPN에서 SSH 접근 | 승인 CIDR을 입력해 CloudStack의 인바운드를 제한했다. 공개 TCP 2201을 edge의 22번으로만 전달했다. |
| edge → app | 운영 SSH와 웹 요청 | 앱 VM 인바운드 기본값은 차단이며, edge에서 오는 TCP 22·8000을 허용했다. |
| app → DB | 교환권 조회 및 갱신 | 앱 주소의 TCP 5432를 허용하고 PostgreSQL에서도 지정된 호스트와 DB 역할을 확인하도록 했다. |
| 직원 → 교환 기능 | 지급 판정과 집계 접근 | 직원 인증을 확인한 뒤 교환·요약 기능을 처리한다. Helm 구성에서는 운영 값이 담긴 Secret을 이름으로 참조한다. |
| DB 역할 → 교환권 테이블 | 코드 조회, 사용 상태 수정 | 앱에 필요한 역할에는 교환권 테이블의 조회·갱신 권한을 부여했다. |

처음에는 맥의 VPN 인터페이스 주소와 CloudStack에서 바라보는 접속 출발지가 달라 SSH가 시간 초과됐다. 테스트 자원으로 실제 출발지 주소를 확인한 뒤, 승인된 한 주소를 대상으로 TCP 2201 인바운드만 변경해 접속을 회복했다. 이 조치에서는 앱이나 DB 포트를 외부에 추가할 이유가 없었다.

Policy as Code는 `terraform/policies/check_plan.py`에서 구현했다. P01은 승인 입력 CIDR과 일치하는 SSH 인바운드 규칙을 확인한다. P02는 포워딩이 TCP 2201→22 한 건인지 검사한다. 실제 재생성 plan에서 두 규칙이 통과했고, 로컬 시험에 넣은 전체 공개 SSH와 DB 포워딩 규칙은 각각 거절됐다.

<!-- proof  -->
<a id="figure-30"></a>

**그림 30. DB의 앱 주소별 TCP 5432 허용과 vouchers의 SELECT·UPDATE 권한**

![DB의 앱 주소별 TCP 5432 허용과 vouchers의 SELECT·UPDATE 권한](popup-pass-images/figure-38.png)
<!-- /proof -->

승인 CIDR 변수는 [그림 12](#figure-12), TCP 2201→22 포워딩은 [그림 7](#figure-7), 정책 검사에서의 확인 결과는 [그림 31](#figure-31)에서 확인할 수 있다.

<!-- proof  -->
<a id="figure-31"></a>

**그림 31. P01·P02 통과와 공개 SSH·DB 외부 포워딩 차단 검증 요약**

![P01·P02 통과와 공개 SSH·DB 외부 포워딩 차단 검증 요약](popup-pass-images/figure-39.png)
<!-- /proof -->

## 6.2 보안 · 코드, 이미지와 비밀정보 검사

| 검사 대상 | 확인한 결과 | 근거 |
|---|---|---|
| Terraform 형식·문법·정적 규칙 | `fmt`, `validate`, TFLint 종료 코드 0 | 제출 후보 코드에서 실행한 검사 로그 |
| DB 풀 이미지의 OS 패키지 | Trivy High 56건에서 OS 패치 후보 47건으로 감소, Critical 0건 유지 | 패치 전후 Trivy 요약 |
| 실제 Kubernetes 배포 | 태그 `0.1.4-dbpool-os-patch`, Ready 2 | Helm 검사와 Deployment 조회 |
| 시크릿 | 코드와 실험 설정을 합친 제출 준비 폴더에서 Gitleaks 발견 0건 | 마지막 합본 소스 스캔 로그 |
| 외부 도구 출처 | 사용한 도구와 라이선스 출처를 도구 목록에 정리 | `THIRD_PARTY.md`, k6 및 Grafana 공식 라이선스[^k6license][^grafanalicense] |

비밀번호와 API 키는 실행 입력으로 관리했다. Git에 기록되는 배포 구성은 비밀값의 이름과 참조 관계를 사용한다. Terraform 구성은 예시 입력 파일을 제공하고 실제 입력은 환경에서 주입한다. Trivy 결과는 OS 패치 후보에서 High 9건이 줄었다는 근거다. 최종 Deployment에서 배포 태그를 확인했으며, 당시 스캔 파일과 배포 이미지의 내용 동일성을 추가로 검증하려면 두 이미지 digest를 대조해야 한다.

<!-- proof  -->
<a id="figure-32"></a>

**그림 32. 제출 후보의 Terraform 정적 검사 결과**

![제출 후보의 Terraform 정적 검사 결과](popup-pass-images/figure-14.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-33"></a>

**그림 33. Trivy 결과. 0.1.4-dbpool은 High 56건, candidate.tar는 47건. Critical 각각 0건**

![Trivy 결과. 0.1.4-dbpool은 High 56건, candidate.tar는 47건. Critical 각각 0건](popup-pass-images/figure-41-before.png)

![Trivy 결과. 0.1.4-dbpool은 High 56건, candidate.tar는 47건. Critical 각각 0건](popup-pass-images/figure-41-after.png)
<!-- /proof -->

<!-- proof  -->
<a id="figure-34"></a>

**그림 34. 최종 이미지 배포·Ready 2와 제출 준비 폴더의 Gitleaks 스캔 결과**

![최종 이미지 배포·Ready 2와 제출 준비 폴더의 Gitleaks 스캔 결과](popup-pass-images/figure-13.png)

![최종 이미지 배포·Ready 2와 제출 준비 폴더의 Gitleaks 스캔 결과](popup-pass-images/figure-42.png)
<!-- /proof -->

외부 도구 이름, 라이선스와 공식 출처는 [THIRD_PARTY.md](../THIRD_PARTY.md)에 정리했다.

## 6.3 AI 활용과 검증

AI는 여러 명령을 한 단계로 묶어야 하는 Terraform·백업 작업의 초안을 만들고, 오류 로그에서 먼저 확인할 부분을 고르는 데 사용했다. 비슷한 명령을 반복 입력하는 시간을 줄이고, 원인을 추측하기 전에 확인할 항목을 정리하는 데 도움이 됐다. 적용 전에는 테스트 환경의 자원과 백업을 직접 확인했고, 결과는 터미널 로그나 앱 화면으로 확인했다.

| 안내가 틀렸던 부분 | 확인 과정과 실제 변경 |
|---|---|
| 테스트 앱이 80번 포트에 있다고 가정 | 80에서는 nginx 기본 사이트가 404를 반환했다. `nginx -T`를 확인하니 실제 테스트 앱은 로컬 8080을 사용했다. 그 포트에서 `/healthz`의 200을 다시 확인했다. |
| QR 페이지 화면을 다시 만들자고 제안 | 기존 Kubernetes Pod의 실제 `app.py`를 확인했다. 이미 화면 스타일과 시연용 QR 경로가 구현돼 있어, 새 화면을 만드는 대신 기존 소스를 Terraform 테스트 환경에 배포했다. |
| 체크섬 일부를 빠뜨린 채 교체 스크립트를 작성 | 체크섬 비교에서 교체가 중단됐다. 백업의 SHA-256을 다시 계산해 정확한 값으로 대조한 후 적용했다. |
| 백업 후 SSH가 스크립트 입력을 읽을 수 있는 경우를 놓침 | 출력은 백업 체크섬에서 멈췄지만 VM ID는 그대로였고 표식은 이미 삽입돼 있었다. 조회용 SSH에는 `-n`을 붙이고, 준비된 백업을 확인한 뒤 교체 단계부터 이어갔다. |
| egress 병렬도를 낮추면 첫 적용 오류가 해결될 것으로 예상 | 네 VM은 생성됐지만 egress 530이 재발했다. VM 이후에 egress가 생성되도록 의존성을 추가하고, 현재 환경의 egress만 골라 다시 적용해서 실제 성공을 확인했다. |

<!-- proof  -->
<a id="figure-35"></a>

**그림 35. 체크섬 불일치로 중단된 뒤 백업 파일의 SHA-256을 다시 계산한 로그**

![체크섬 불일치로 중단된 뒤 백업 파일의 SHA-256을 다시 계산한 로그](popup-pass-images/figure-44.png)
<!-- /proof -->

대조가 끝난 백업 검증 결과는 [그림 25](#figure-25)에, egress 재적용 결과는 [그림 16](#figure-16)에 있다.

## 6.4 창의성과 상용화 비용

팝업패스의 차별점은 교환대가 여러 곳이어도 같은 교환권을 한 번만 승인하고, 직원에게 지급 여부를 즉시 보여주는 데 있다. 상용화 단계에서는 행사별 스태프 권한, 실제 상품 재고 연동, 행사별 집계, DB 장애 중 지급 보류나 수동 대조 절차를 추가할 수 있다.

4대 VM을 한 달 운영하는 상용화 비교 모델에 AWS Lightsail Linux의 공개 번들 단가를 사용했다. edge와 앱 두 대는 2GB 번들, DB 한 대는 4GB 번들로 대응했다. AWS VM 단가를 기준으로 한 예산 예시이며, 부가세와 별도 백업 저장소는 별도 항목이다.[^lightsail]

| 항목 | 산식 | 월 비용 |
|---|---|---:|
| edge와 앱 2대 | 2GB × 3대 × 월 12달러 | 36달러 |
| DB 1대 | 4GB × 1대 × 월 24달러 | 24달러 |
| VM 번들 합계 | 36 + 24 | 60달러 |
| 방문당 VM 비용 | 60달러 ÷ 월 21,000방문 | 약 0.00286달러 |

월 사용자당 VM 비용은 월 60달러를 중복을 제외한 방문객 수로 나눠 계산한다. 한 사람이 월 1회 방문하면 21,000명 기준 약 0.00286달러, 평균 2회 방문하면 10,500명 기준 약 0.00571달러다. 두 값은 방문 횟수에 따른 추정치다.

행사 규모가 커지면 교환대 수와 앱 복제본 수에 맞춰 DB 연결 상한도 조정한다. 여러 행사의 데이터를 한곳에 보관한다면 백업 빈도와 복구 중 지급 보류 기준이 중요해진다. 추가 앱이나 워커의 비용은 예상 트래픽과 DB가 처리할 수 있는 세션 수를 함께 확인한 뒤 산정한다.

## 6.5 회고

워커 장애 때 첫 시간 초과부터 마지막 시간 초과까지는 40초였지만, 대체 Pod가 준비되기까지는 워커 중지 완료 후 5분 53초가 걸렸다. 복제본 수만 보고 사용자가 겪은 중단 시간을 추정하면 이 차이를 놓친다. 다음 시험에서는 같은 시계로 교환 요청별 결과와 Pod 상태를 함께 기록하고, 장애 직후 교환 표본도 경로별 5건보다 늘리겠다.

부하 시험에서는 HTTP 실패율이 두 번 모두 0%여도 시작하지 못한 요청이 각각 144건과 6건이었다. 다음에는 p95와 실패율에 미실행 건수도 함께 제시하고 DB 신규 연결 수를 같은 구간에 기록해 연결 풀의 효과를 확인하겠다.

# 부록. 코드와 참고 자료

## A. 자료 위치

| 경로 | 자료 |
|---|---|
| `app/`, `config/`, `containers/` | 앱, VM 설정, 컨테이너 빌드 단계 |
| `terraform/` | VM과 네트워크 선언, 변수·출력, 정책 검사 코드 |
| `charts/popup-qr/` | Kubernetes 배포와 확장 설정 |
| `tests/k6/`, `monitoring/` | 부하 시험 Job, Grafana 대시보드, Prometheus 규칙 |
| `s1-failover-test.py`, S1 재시험 JSONL 로그 | 두 경로의 상태 확인·교환 비교 스크립트와 원시 기록 |
| `evidence/` | Terraform·Helm·정책·시크릿 검사와 DB VM 복구 기록 |
| `ai-log.md`, `THIRD_PARTY.md` | AI 활용 기록과 사용 도구 출처 |

## B. 참고 자료

[^gabitime]: 연합뉴스, 「‘굿즈 61%가 품절’…웹툰 팬덤이 휩쓴 ‘가비지타임’ 팝업」, 2024-02-08. [기사](https://www.yna.co.kr/view/AKR20240208155600005)
[^chiikawa]: 이투데이, 「한복 치이카와, 3시간 기다렸어요…‘먼작귀’의 한국 토벌기」, 2026-09-22. [기사](https://www.etoday.co.kr/news/view/2628749)
[^clinic]: 톱스타뉴스, 「더현대 ‘치이카와 클리닉’ 팝업, 1차 사전예약 매진…2차 오픈일?」, 2026-11-24. [기사](https://www.topstarnews.net/news/articleView.html?idxno=16284876)
[^lightsail]: Amazon Web Services, *Lightsail instance bundles*, Linux IPv4 번들 월 요금표. [공식 문서](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-bundles.html)
[^k6license]: Grafana Labs, [k6 공식 저장소](https://github.com/grafana/k6), AGPL-3.0.
[^grafanalicense]: Grafana Labs, [Grafana 공식 라이선스 안내](https://github.com/grafana/grafana/blob/main/LICENSING.md).

강의 참고 자료는 「기말과제 안내서 수강생용」, W09 「Terraform 기초」, W12 「K8s 운영 Helm」, W14 「장애대응과 복구」다.

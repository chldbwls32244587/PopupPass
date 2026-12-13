# 외부 도구와 출처

| 도구 | 사용 버전 또는 범위 | 라이선스 | 공식 출처 |
|---|---|---|---|
| Terraform CLI | 1.12.2 · 로컬 서식 검사 | BUSL-1.1 | [HashiCorp Terraform](https://github.com/hashicorp/terraform) |
| CloudStack Terraform Provider | 0.5.0 · CloudStack 자원 배포 | Apache-2.0 | [Apache CloudStack Terraform Provider](https://github.com/apache/cloudstack-terraform-provider) |
| Kubernetes | 1.32.5 · 앱 배포 및 장애 시험 | Apache-2.0 | [Kubernetes](https://github.com/kubernetes/kubernetes) |
| Helm | 앱 차트 렌더링 및 배포 | Apache-2.0 | [Helm](https://github.com/helm/helm) |
| k6 | 1.0.0 · 교환 API 부하 시험 | AGPL-3.0 | [Grafana k6](https://github.com/grafana/k6) |
| Grafana OSS | 대시보드와 시험 지표 확인 | AGPL-3.0-only · 일부 구성요소 별도 | [Grafana 라이선스](https://github.com/grafana/grafana/blob/main/LICENSING.md) |
| Prometheus, Alertmanager | Kubernetes 지표 수집과 경보 | Apache-2.0 | [Prometheus](https://github.com/prometheus/prometheus), [Alertmanager](https://github.com/prometheus/alertmanager) |
| TFLint | Terraform 코드 정적 검사 | MPL-2.0 | [TFLint](https://github.com/terraform-linters/tflint) |
| Trivy | 0.76.1 · 컨테이너 이미지 검사 | Apache-2.0 | [Aqua Security Trivy](https://github.com/aquasecurity/trivy) |
| Gitleaks | 8.30.1 · 제출 소스 디렉터리 검사 | MIT | [Gitleaks](https://github.com/gitleaks/gitleaks) |
| Ubuntu | 24.04 · CloudStack VM 템플릿 | 패키지별 상이 | [Ubuntu](https://ubuntu.com/) |
| PostgreSQL | Ubuntu VM 패키지, Compose의 `postgres:16-bookworm` | PostgreSQL | [PostgreSQL 라이선스](https://www.postgresql.org/about/licence/) |
| Nginx | Ubuntu VM 패키지 · 요청 전달과 안내 응답 캐시 | BSD-2-Clause | [NGINX 라이선스](https://nginx.org/LICENSE) |
| UFW | Ubuntu VM 패키지 · 호스트 방화벽 | GPL-3.0-or-later | [UFW](https://launchpad.net/ufw) |
| Flask | 3.1.3 · 컨테이너 앱 | BSD-3-Clause | [Flask](https://github.com/pallets/flask) |
| Gunicorn | 23.0.0 · 컨테이너 앱 | MIT | [Gunicorn](https://github.com/benoitc/gunicorn) |
| psycopg2 | 2.9.10 · 컨테이너의 `psycopg2-binary` | LGPL-3.0-or-later · 예외 조항 | [psycopg2](https://github.com/psycopg/psycopg2) |
| Prometheus Python client | 0.22.1 · 컨테이너 앱 지표 | Apache-2.0 | [Prometheus Python client](https://github.com/prometheus/client_python) |
| Redis Community Edition | `redis:7.4-alpine` · Compose 안내 캐시 실험 | RSALv2 또는 SSPLv1 | [Redis 라이선스](https://redis.io/legal/licenses/) |
| redis-py | 6.4.0 · Compose 실험 및 컨테이너 앱 의존성 | MIT | [redis-py](https://github.com/redis/redis-py) |

CloudStack 리소스와 템플릿 선택은 DKU 실습 자료 W1·W9를 참고했다. [DKU 인프라 실습 저장소](https://github.com/dku-infra-course/lab1)

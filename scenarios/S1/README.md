# S1 워커 장애

12월 12일 첫 관측에서는 17시 33분 22초부터 17시 34분 02초까지 시간 초과 9건을 기록했다. 전체 성공은 322/331이었다. 대체 Pod가 준비된 시각은 17시 39분 15초, 워커가 복귀한 시각은 17시 43분 01초, 두 워커에 한 개씩 배치된 시각은 17시 43분 38초였다. 보고서 그림 20~23에 당시 화면을 수록했다.

## 동시 비교

Kubernetes Service와 Pod IP에 직접 연결할 수 있는 관리 호스트에서 실행한다. default 네임스페이스에서 popup-qr Pod 두 개와 서비스, popup-credentials, 미사용 fault 코드 10개가 필요하다. 시험은 실제 교환 상태를 변경한다. 출력 파일은 새 이름을 사용한다.

```bash
python3 scenarios/S1/s1-failover-test.py --pairs 331 --output evidence/s1-retest.jsonl
```

스크립트에 정상 응답 Pod를 골라 전달하는 로컬 프록시가 포함돼 있다. 두 Pod가 정상인 것을 확인한 뒤 격리 시험 환경에서 한 워커를 중지하고 outage_detected와 post, duplicate, summary를 관찰한다. 워커 복귀 후 노드와 Pod 배치를 확인한다. descheduler 설정 두 개 중 기본 파일은 일시정지 및 dry-run 상태이고 active 파일은 실제 축출을 허용한다.

동시 재시험의 기존 경로는 305/331, 개선 경로는 331/331이었다. 신규 교환은 각각 3/5, 5/5였고 개선 경로의 재제출은 already_redeemed였다. 그림 28의 수치는 [재시험 JSONL](../../evidence/logs/popup-k6/s1-retest-20261212T172545Z.jsonl)에서 확인할 수 있다. 개선 경로는 별도 프록시의 가용성과 고부하 장애 조건을 추가 검증해야 한다.

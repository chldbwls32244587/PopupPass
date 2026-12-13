# 시험 기록 확인

저장소 최상위에서 Python 3.9 이상으로 실행한다. 저장한 파일만 읽으며 클러스터나 DB에 접속하지 않는다.

```bash
python3 scripts/verify-evidence.py
python3 scripts/check-w14.py
```

아래 시각은 한국 표준시다. 로그의 Z와 +00:00은 UTC다. 로그 13개에서 노드 이름은 worker-a, worker-b, control-plane으로, Pod IP는 pod-ip-1부터 pod-ip-4까지로 바꿨다. 같은 대상에는 같은 별칭을 썼다.

## S1 워커 중지와 복귀

- [최초 HTTP 기록](logs/s1-final-health.log)에서 12월 12일 331건 중 322건이 HTTP 200이었다. HTTP 000은 17:33:22부터 17:34:02 사이에 9번 관측됐다. 이 구간 전체가 연속 중단된 것으로 해석하지 않는다.
- [노드와 Pod 상태](logs/s1-final-state.log)에서 17:34:06에 worker-a가 NotReady였고 17:39:15에 worker-b의 대체 Pod가 준비됐다. 17:43:01에 worker-a가 Ready로 돌아왔고 17:43:38에는 두 워커에 준비된 Pod가 하나씩 있었다.
- [12월 13일 동시 재시험](logs/popup-k6/s1-retest-20261212T172545Z.jsonl)에서는 각 경로의 health 이벤트 번호 1~331을 세고 summary와 대조한다. 기존 Service는 305건, 정상 Pod를 선택한 경로는 331건 성공했다. 신규 교환은 각각 3/5와 5/5였고 개선 경로에서 fault-019999를 다시 제출하자 already_redeemed가 반환됐다.

## k6와 HPA

| 시험 | k6 결과 | CPU 관측 | 주요 결과 |
|---|---|---|---|
| 기본 부하 | [결과](logs/popup-k6-baseline-result.log) | [관측](logs/popup-k6-baseline-cpu.log) | 5·15·30 RPS |
| 150 RPS | [결과](logs/popup-k6/150-hpa/popup-k6-load-rrqkf-result.log) | [관측](logs/popup-k6/150-hpa/popup-k6-load-rrqkf-cpu.log) | 12월 11일 12:45:47에 376m/300m, 12:45:57에 복제본 3개 관측 |
| 단계별 부하 | [결과](logs/popup-k6/30-to-300/popup-k6-load-v7znz-result.log) | [관측](logs/popup-k6/30-to-300/popup-k6-load-v7znz-cpu.log) | 30·150·225·300 RPS, 미실행 0건 |
| 375 RPS 적용 전 | [결과](logs/popup-k6/375-before-pool/popup-k6-load-xgd8m-result.log) | [관측](logs/popup-k6/375-before-pool/popup-k6-load-xgd8m-cpu.log) | 22,356건, p95 500.982 ms, 미실행 144건 |
| 375 RPS 적용 후 | [결과](logs/popup-k6/375-after-pool/popup-k6-load-vn58w-result.log) | [관측](logs/popup-k6/375-after-pool/popup-k6-load-vn58w-cpu.log) | 22,494건, p95 11.995 ms, 미실행 6건 |

실제 RPS는 요청 수를 시험 시간으로 나눠 대조한다. p95와 HTTP 실패율은 k6 집계값을 읽는다. 375 RPS 두 시험 모두 전송된 요청의 실패율은 0%였다. CPU 파일은 앱 Pod 관측 자료이며 DB CPU와 신규 DB 세션률은 포함하지 않는다.

## W14 복구

[교체 기록](w14-db-recovery.txt)에서 백업 파일의 최종 쓰기 시각과 T0의 차이는 336.010초, T0와 T1의 차이는 122.632초였다. 백업 전 교환 시각은 유지됐고 백업 후 추가한 표식은 0건이었다. [앱 확인 기록](w14-service-check.txt)에는 정상 응답이 남아 있다. 당시 VM 교체 명령 원본은 확보하지 못했다.

기존 secret-scan.txt는 당시 검사 범위의 결과다. 공개 전에는 압축을 푼 최종 폴더에서 Gitleaks 검사를 다시 실행한다.

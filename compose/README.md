# Docker Compose + Redis 통합 실험

Docker 빌드 VM에서 이 디렉터리를 열고 실행합니다.

```bash
bash setup-env.sh
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
bash check-cache.sh
```

첫 공개 안내 요청은 PostgreSQL의 공지 정보를 읽고 Redis에 60초 저장합니다. 두 번째 요청은 같은 데이터를 Redis에서 읽습니다. Redis를 중단하면 앱이 PostgreSQL에서 공지를 다시 읽어 응답합니다. `/healthz`는 교환권 테이블을 조회해 별도로 DB 연결을 확인합니다. 직원 교환 요청은 PostgreSQL에 기록합니다.

실험용 앱은 빌드 VM의 루프백 주소 `127.0.0.1:18081`에서 열립니다. 실험 DB와 Redis는 Compose 네트워크에서 연결합니다. DB 비밀번호와 직원 비밀번호는 처음 실행할 때 `.env`에 생성됩니다. 제출할 때 실제 `.env`를 제외합니다.

예상 결과는 `MISS → HIT → BYPASS`와 `/healthz`의 `ok`입니다. 반환된 실제 로그를 증빙에 사용합니다. 실험이 끝났다면 `docker compose stop`으로 컨테이너를 멈출 수 있습니다.

## 손님별 교환권 보기

실험용 앱의 `/demo/vouchers/guest-a`와 `/demo/vouchers/guest-b`를 열면 각자 다른 QR이 표시됩니다. 각 링크를 다시 열면 같은 QR과 코드가 나옵니다. 직원은 `/staff` 화면에서 QR 아래의 코드를 입력합니다. 예시는 미리 넣은 두 테스트 교환권을 사용하며 발급 기능을 포함하지 않습니다.

# Atleti Highlights — OCI VM 실시간 동기화 워커

Cloudflare Pages 메인 호스팅을 그대로 유지하면서, **OCI ARM64/x86_64 VM** 위에서 경기 종료 직후 **2분 주기**로 하이라이트·ESPN 공식 스코어·YouTube 길이를 감지해 반영하고 스포일러 방지 웹 푸시까지 즉시 발송하는 경량 Docker 워커입니다.

## 동작 방식 (스마트 적응형 폴링)

| 구간 | 기준 (ESPN 일정 자동 조회) | 폴링 주기 |
|---|---|---|
| **경기 직후 골든 타임** (`fast`) | 킥오프 후 `1시간 30분 ~ 8시간` | **2분 (`120초`)** |
| **후속 업로드 구간** (`followup`) | 킥오프 후 `8시간 ~ 30시간` 또는 킥오프 30분 전 | **5분 (`300초`)** |
| **비경기 평상시** (`idle`) | 그 외 시간대 | **15분 (`900초`)** |

- 기존 GitHub Actions (`sync-highlights.yml`, 30분 주기)와 **완전 공존**합니다.
  - Git 푸시 전 `git pull --rebase --autostash`로 충돌 방지
  - 웹 푸시는 Cloudflare KV(`sent:prod:<matchKey>`)로 경기당 1회 원자적 중복 차단 → 동시 실행돼도 중복 알림 0건
  - OCI VM이 재부팅/중단되어도 GitHub Actions가 자동으로 백업 유지

---

## OCI VM 3분 배포 가이드

### 1. Docker 설치 (최초 1회, Ubuntu 22.04/24.04 ARM64)
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker
```

### 2. 저장소 클론 및 `.env` 작성
```bash
git clone https://github.com/Ambidextrous82/atletico-highlights.git
cd atletico-highlights/worker
cp .env.example .env
chmod 600 .env
nano .env
```

`.env`에 아래 4개 값을 입력합니다:
- `GITHUB_TOKEN`: GitHub → Settings → Developer settings → Fine-grained tokens → `Ambidextrous82/atletico-highlights` 리포지토리 **Contents: Read and write** 권한 발급
- `YOUTUBE_API_KEY`: 기존 발급한 YouTube Data API v3 키
- `VAPID_PRIVATE_KEY` / `PUSH_DISPATCH_SECRET`: 웹 푸시 즉시 발송용 키 *(미입력 시 동기화·배포만 수행하고 웹 푸시는 기존 Actions가 처리)*

### 3. 워커 실행 및 상태 확인
```bash
docker compose up -d --build
docker compose logs -f --tail=50
```

### 4. 업데이트 / 재시작
```bash
cd ~/atletico-highlights
git pull origin main
cd worker
docker compose up -d --build
```

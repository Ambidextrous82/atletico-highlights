# Cloudflare Pages 메인 호스팅 & `/admin` 설정 가이드

이 레포는 **Cloudflare Pages(메인 호스팅 + Pages Functions)**와 **GitHub Actions(30분 주기 YouTube RSS 수집 크론)** 조합으로 운영됩니다.

---

## 1. Cloudflare Pages 프로젝트 빌드 설정
Cloudflare Dashboard → **Workers & Pages** → 프로젝트 선택 → **Settings → Builds & deployments**:

- **Git repository**: `Ambidextrous82/atletico-highlights`
- **Production branch**: `main` → 운영 URL (`https://<project>.pages.dev`)
- **Preview branches**: `All non-production branches` (또는 `dev`) → 개발 URL (`https://dev.<project>.pages.dev`)
- **Build command**: *(비워둠 — 빌드 불필요)*
- **Build output directory**: `docs`
- *(Cloudflare Pages는 레포 루트의 `functions/` 디렉토리를 자동으로 감지해 `/api/*` 서버리스 API로 배포합니다.)*

---

## 2. 버그 리포트 저장소(KV) 바인딩 (1회 설정)
1. Cloudflare Dashboard → **Storage & Databases → KV** → **Create a namespace**
   - 이름 예: `atletico-bug-reports`
2. Cloudflare Pages 프로젝트 → **Settings → Bindings → Add → KV namespace**
   - **Variable name**: `BUG_REPORTS` *(정확히 대문자 그대로 입력)*
   - **KV namespace**: 방금 생성한 `atletico-bug-reports` 선택
   - **Production** 및 **Preview(dev)** 환경 모두에 동일하게 추가합니다.

---

## 3. `/admin` 관리자 비밀번호 환경변수 설정 (1회 설정)
Cloudflare Pages 프로젝트 → **Settings → Variables and Secrets → Add**:

- **Type**: `Secret` (암호화 권장)
- **Variable name**: `ADMIN_PASSWORD`
- **Value**: 사용할 관리자 비밀번호
- *(선택)* `ADMIN_SESSION_SECRET`: 세션 서명 전용 랜덤 문자열 (미설정 시 `ADMIN_PASSWORD` 기반 파생 키 자동 사용)
- **Production** 및 **Preview(dev)** 환경 모두에 추가합니다.

---

## 4. 설정 후 재배포 및 동작 확인
환경변수·KV 바인딩을 추가한 뒤 최신 배포를 1회 **Retry deployment** 하거나 새 커밋을 푸시하면 즉시 적용됩니다.

- **운영계 앱**: `https://atletico-highlights.pages.dev/`
- **운영계 관리자 페이지**: `https://atletico-highlights.pages.dev/admin`
- **개발계 앱**: `https://atletico-highlights.pages.dev/dev/` *(Cloudflare Pages Function 프록시 [`functions/dev/[[path]].js`](functions/dev/%5B%5Bpath%5D%5D.js)가 `dev` 프리뷰 배포를 실시간 서빙)*
- **개발계 관리자 페이지**: `https://atletico-highlights.pages.dev/dev/admin/`
- **자동 하이라이트 수집**: GitHub Actions([sync-highlights.yml](.github/workflows/sync-highlights.yml))가 30분마다 및 매일 08:00 KST에 `main`·`dev` 양쪽의 `docs/data/highlights.json`을 갱신하며, 푸시 직후 Cloudflare Pages가 자동 재배포합니다.

# 아틀레티코 마드리드 경기 하이라이트 자동 수집 웹앱 PRD

> [!IMPORTANT]
> **문서 상태**: GitHub Pages(`github.io`) + 모바일 홈 아이콘(Android/iOS PWA) 아키텍처 확정본 (**사용자 컨펌 완료 · 개발 진행 중**)
> **프로젝트 경로**: `c:\Users\pc\Desktop\Playground\Automation\atletico-highlights\`
> **대상/용도**: 개인용 · 모바일/PC 겸용 무서버 웹앱
> **개발 게이트**: 사용자 PRD 컨펌 완료 (옵션 B 모델 구성으로 Phase 2 구현 착수)

---

## 1. 프로젝트 개요 및 목표

아틀레티코 마드리드 공식 유튜브 채널(`@atleticodemadrid`, 채널 ID: `UCuzKFwdh7z2GHcIOX_tXgxA`)에 새로 올라오는 **경기 하이라이트 영상**을 자동으로 확인·수집하여, **PC는 물론 안드로이드/아이폰 홈 화면 아이콘**을 통해 언제 어디서나 공식 유튜브 링크로 바로 이동할 수 있는 무료 웹앱(`github.io`)을 구축합니다.

### 핵심 원칙 (Must-Have)
1. **`github.io` 무료 HTTPS 호스팅 (무서버 아키텍처)**: GitHub Pages 정적 호스팅 + GitHub Actions 자동 수집 파이프라인을 사용하여 별도 서버 비용 없이 24시간 HTTPS 접속을 제공합니다.
2. **안드로이드 & 아이폰 홈 아이콘 지원 (PWA)**: Android Chrome("앱 설치 / 홈 화면에 추가") 및 iOS Safari("홈 화면에 추가")를 모두 지원하여 모바일 앱처럼 전체 화면(`standalone`)으로 실행됩니다.
3. **빠른 영상 링크 반영 & 매일 08:00 KST 체크**: GitHub Actions 스케줄러를 통해 매일 `08:00 KST` 및 주기적(예: 15분~1시간 간격 또는 수동 `workflow_dispatch`)으로 공식 채널을 점검하고, 캐시 우회(`Cache-Control: no-cache`) 비동기 수집으로 감지 즉시 `highlights.json`을 갱신합니다.
4. **최초 실행 이후 신규 영상만 수집 (백필 차단)**: 최초 초기화 시 기록한 기준 시각(`initialized_at`) 이후 업로드된 하이라이트만 추가하며, 과거 영상은 수집하지 않습니다.
5. **노-임베드(No-Embed) 정책**: 웹사이트 내부에 별도의 임베디드 비디오 플레이어(`<iframe>`, `<video>`, `<embed>` 등)를 **일체 사용하지 않으며**, 썸네일 카드 클릭 시 공식 유튜브 영상 URL(`https://www.youtube.com/watch?v={video_id}`)로 새 탭/유튜브 앱에서 바로 이동합니다.
6. **작업 공간 격리**: 모든 산출물은 `atletico-highlights/` 하위 디렉토리에만 생성하며, 상위 폴더의 기존 프로젝트(StudyScribe 등) 파일은 일체 수정하지 않습니다.

---

## 2. 팀 구성 및 역할 (옵션 B 모델 구성)

| 역할 | 담당 모델 | 에이전트 ID | 주요 책임 |
| :--- | :--- | :--- | :--- |
| **PM** | **Neon Medium** | `pm` | 요구사항 관리, 국문 PRD 작성·개정, 개발 컨펌 게이트 총괄 |
| **개발자** | **Claude Sonnet 5.5 High** | `developer` | GitHub Actions 수집 워크플로우, Python RSS 파서/필터(`sync.py`), 정적 프론트엔드 및 PWA(`manifest.webmanifest`, `sw.js`) 구현 |
| **디자이너** | **Claude Sonnet 5.5 Medium** | `designer` | Rojiblancos 브랜드 테마(라이트/다크), 노-임베드 카드 UI, 안드로이드/아이폰 홈 아이콘(SVG/PNG) 및 모바일 최적화 UX 설계 |
| **QA 엔지니어** | **Gemini 4 Hydrogen High** | `qa` | 수집 속도/백필 차단/`vs` 필터 단위 테스트 및 `chrome-devtools` MCP 기반 모바일 뷰포트·PWA·노-임베드 DOM 자동 검증 |

---

## 3. 핵심 기능 요구사항 (Functional Requirements)

### F-01. GitHub Actions 기반 자동 체크 및 빠른 반영
- `.github/workflows/sync-highlights.yml` 워크플로우가 매일 아침 `08:00 KST`(`cron: '0 23 * * *'` UTC) 및 고빈도 주기 스케줄로 `scripts/sync.py`를 자동 실행합니다.
- 필요 시 GitHub Actions 탭 또는 API를 통한 수동 즉시 실행(`workflow_dispatch`)도 지원합니다.
- `scripts/sync.py`는 공식 채널 RSS 피드 조회 시 캐시 우회 헤더를 적용하고, 신규 영상 발견 시 `docs/data/highlights.json`을 업데이트한 뒤 자동 커밋·푸시하여 GitHub Pages에 즉시 반영합니다.
- 매 실행마다 `last_checked_at`, `elapsed_ms`, `added_count`를 메타데이터에 기록합니다. *(참고: GitHub Actions 무료 `schedule` 크론은 플랫폼 부하에 따라 수 분 지연될 수 있으나, 스크립트 내부 처리 및 페이지 반영은 2초 이내를 목표로 합니다.)*

### F-02. 최초 실행 이후 신규 영상만 수집 (과거 영상 백필 차단) 및 중복 방지
- 최초 초기화 시 `docs/data/highlights.json`의 `meta.initialized_at`(UTC ISO-8601)을 1회 기록합니다.
- 수집 대상 영상 중 `published_at > initialized_at` 조건을 만족하는 항목만 통과시키며, `published_at <= initialized_at` 과거 영상은 일체 저장하지 않습니다.
- `video_id` 기준 중복 체크(Set/Key 검사)로 동일 영상의 중복 적재를 원천 차단합니다.

### F-03. 경기 하이라이트 판별 필터링 규칙 (`vs` 대진 표기 반영)
공식 채널의 일반 영상(훈련, 기자회견, 인터뷰, 프리뷰, 쇼츠 등)을 제외하고 경기 하이라이트만 선별합니다 (대소문자 무시):
- **1단계 제외 규칙 (우선 적용 — 사전 기자회견·프리뷰 오탐 차단)**:
  - URL에 `/shorts/` 포함
  - 제목에 `#shorts`, `TRAINING`, `ENTRENAMIENTO`, `PRESS`, `RUEDA DE PRENSA`, `INTERVIEW`, `ENTREVISTA`, `DIRECTO`, `LIVE`, `PREVIEW`, `PREVIA` 포함
- **2단계 포함 규칙 (하나라도 일치 시 통과)**:
  - 제목에 대진 표기 **`vs` 또는 `vs.`** 패턴(`\bvs\.?\b`, 예: `Atlético de Madrid vs Real Madrid`) 포함
  - 제목에 스코어 패턴(`\d+\s*-\s*\d+`, 예: `Elche 2-3 Atlético de Madrid`) 포함
  - 제목에 `HIGHLIGHTS` 또는 `RESUMEN` 포함
- **부가 정보 추출**: 정규식을 통해 대회명(`LaLiga`, `UCL`, `Copa del Rey` 등)과 스코어 정보를 추출해 카드 배지로 활용합니다.

### F-04. 안드로이드 & 아이폰 홈 아이콘 (PWA) 지원
- **공통 Web App Manifest (`manifest.webmanifest`)**:
  - `name`, `short_name` (`Atleti Highlights`), `start_url` (`./`), `display: "standalone"`, `theme_color: "#272E61"`, `background_color: "#0B0E1E"`
  - 아이콘: `192x192` 및 `512x512` PNG (`purpose: "any maskable"`)
- **안드로이드(Chrome) 지원**:
  - HTTPS(`github.io`) + `manifest.webmanifest` + 경량 Service Worker(`sw.js`, 네트워크 우선 fetch 핸들러로 최신 `highlights.json` 항상 보장) 구성을 통해 **"앱 설치 / 홈 화면에 추가"** 지원
- **아이폰(iOS Safari) 지원**:
  - `<link rel="apple-touch-icon" sizes="180x180" href="./icons/apple-touch-icon.png">`
  - `<meta name="apple-mobile-web-app-capable" content="yes">`
  - `<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">`
  - `<meta name="apple-mobile-web-app-title" content="Atleti Highlights">`

### F-05. 노-임베드(No-Embed) 외부 링크 카드 대시보드
- `docs/data/highlights.json`을 `fetch('./data/highlights.json', { cache: 'no-store' })`로 읽어 최신 업로드 순으로 카드 그리드를 렌더링합니다.
- DOM 내 `<iframe>`, `<video>`, `<embed>` 태그를 절대 렌더링하지 않습니다.
- 각 카드는 `<a>` + `<img>` 기반 외부 링크로 구성되며, 클릭 시 `https://www.youtube.com/watch?v={video_id}`로 이동합니다 (`target="_blank" rel="noopener noreferrer"`). 모바일에서는 유튜브 앱 또는 브라우저로 즉시 연결됩니다.

---

## 4. 시스템 아키텍처 및 데이터 설계

### 4.1 기술 스택 (무서버 GitHub Pages + Actions)
- **호스팅**: **GitHub Pages** (`docs/` 폴더 또는 `gh-pages` 브랜치 정적 배포, 무료 HTTPS)
- **자동 수집기**: **GitHub Actions** + **Python 3.11+** (`httpx` + 표준 `xml.etree.ElementTree`)
- **데이터 저장소**: 정적 JSON 파일 (`docs/data/highlights.json`) — 별도 DB 서버 불필요
- **프론트엔드**: 순수 **HTML5 / CSS3 / Vanilla JS** + PWA (`manifest.webmanifest`, `sw.js`) — 빌드 도구 없이 초경량 로딩

### 4.2 무인증 기본 수집 및 확장 구조
- **기본 수집기 (`RssFeedSource`)**: API 키 없이 아틀레티코 마드리드 공식 유튜브 채널(`@atleticodemadrid`, Channel ID: `UCuzKFwdh7z2GHcIOX_tXgxA`)의 RSS/Atom 피드(`https://www.youtube.com/feeds/videos.xml?channel_id=UCuzKFwdh7z2GHcIOX_tXgxA`)를 조회합니다.
- **확장성**: `VideoFetcher` 추상화를 유지하여 추후 GitHub Secrets에 `YOUTUBE_API_KEY` 등록 시 Data API v3로도 전환 가능하게 설계합니다.

### 4.3 데이터 스키마 (`docs/data/highlights.json`)
```json
{
  "meta": {
    "channel_id": "UCuzKFwdh7z2GHcIOX_tXgxA",
    "initialized_at": "2026-12-03T13:45:00Z",
    "last_checked_at": "2026-12-03T23:00:00Z",
    "elapsed_ms": 142
  },
  "highlights": [
    {
      "video_id": "example123",
      "title": "Elche 2-3 Atlético de Madrid | HIGHLIGHTS",
      "url": "https://www.youtube.com/watch?v=example123",
      "thumbnail_url": "https://i.ytimg.com/vi/example123/hqdefault.jpg",
      "competition": "LaLiga",
      "score_badge": "2-3",
      "published_at": "2026-12-04T01:00:00Z"
    }
  ]
}
```

### 4.4 예정 디렉토리 구조 (`atletico-highlights/`)
```text
atletico-highlights/
├── PRD.md                              # 국문 PRD 및 팀 구성 문서
├── .github/
│   └── workflows/
│       └── sync-highlights.yml         # 매일 08:00 KST + 주기적 자동 체크 및 커밋
├── scripts/
│   ├── sync.py                         # RSS 조회(no-cache), 백필 차단, vs 필터링, JSON 갱신
│   ├── fetcher.py                      # VideoFetcher 추상화 & RssFeedSource
│   ├── filter.py                       # 하이라이트 판별(vs/스코어/HIGHLIGHTS) & 오탐 차단
│   └── generate_icons.py               # Android(192/512) & iOS(180) Rojiblancos 앱 아이콘 생성
├── docs/                               # GitHub Pages 배포 루트
│   ├── index.html                      # PWA 메타(iOS/Android) + 노-임베드 대시보드
│   ├── manifest.webmanifest            # Android Chrome 앱 설치 매니페스트
│   ├── sw.js                           # 경량 Service Worker (no-store JSON + 오프라인 셸)
│   ├── styles.css                      # Rojiblancos 라이트/다크 반응형 스타일
│   ├── app.js                          # JSON fetch, KST 변환, 카드 렌더링, 홈 추가 안내
│   ├── icons/
│   │   ├── icon-192.png                # Android 홈 아이콘
│   │   ├── icon-512.png                # Android 스플래시/마스크 아이콘
│   │   └── apple-touch-icon.png        # iPhone(iOS Safari) 홈 아이콘 (180x180)
│   └── data/
│       └── highlights.json             # 자동 업데이트되는 하이라이트 데이터
└── tests/
    ├── test_filter.py                  # vs 대진 표기 및 오탐 차단 단위 테스트
    ├── test_backfill.py                # initialized_at 백필 차단 및 중복 방지 테스트
    └── test_sync_speed.py              # 파싱·필터링·JSON 갱신 처리 속도(<100ms) 테스트
```

---

## 5. UI/UX 및 모바일 디자인 명세

### 5.1 브랜드 테마 (Rojiblancos 아이덴티티)
- **컬러 토큰**: Primary Crimson Red `#CB3524` (다크모드 보정 `#E24A38`), Secondary Navy `#272E61` (다크모드 서피스 `#141833`)
- **라이트/다크 모드**: `prefers-color-scheme` 자동 감지 + 상단 수동 토글 버튼 (WCAG AA 4.5:1 이상 대비 준수)

### 5.2 모바일 홈 아이콘 및 노-임베드 카드 UI
- **모바일 퍼스트 반응형**: 스마트폰(1열, 터치 타겟 `>= 44px`, 노치/Safe Area `env(safe-area-inset-*)` 대응), 태블릿(2열), 데스크톱(3열)
- **노-임베드 카드**: 16:9 유튜브 썸네일(`i.ytimg.com`) + 대회 배지 + 스코어 배지 + 제목(2줄 말줄임) + 업로드 일시(KST) + `"YouTube에서 보기 ↗"` 직링크
- **홈 화면 추가 안내 배너 (선택/닫기 가능)**: iOS Safari 및 Android Chrome에서 홈 아이콘으로 등록하는 간단한 1줄 팁 제공 (이미 `standalone` 모드로 실행 중일 때는 자동 숨김)

---

## 6. QA 및 검증 계획

### 6.1 단위·통합 및 반영 속도(Latency) 테스트 (`pytest`)
- **파이프라인 처리 속도**: RSS XML 파싱 → 필터링 → `highlights.json` 갱신까지 로컬 파이프라인 **100ms 미만** 검증
- **백필 차단 & 중복 방지**: `published_at <= initialized_at` 과거 영상 적재 0건, 동일 `video_id` 중복 0건 검증
- **`vs` 포함 필터링 정탐/오탐**: `vs`/`vs.` 대진 표기 하이라이트 100% 정탐 및 `vs` 포함 기자회견/프리뷰 100% 제외 검증

### 6.2 `chrome-devtools` MCP 브라우저 자동화 QA (E2E)
- **No-Embed DOM 단언**: `evaluate_script`로 `document.querySelectorAll('iframe, video, embed').length === 0` 검증
- **모바일 홈 아이콘(PWA) 요건 검증**: `manifest.webmanifest` 로드(HTTP 200), `icon-192.png` / `icon-512.png` / `apple-touch-icon.png` 리소스 정상 응답 및 iOS 메타 태그 존재 여부 검증
- **직링크·반응형·접근성**: 모든 카드 링크 `https://www.youtube.com/watch?v=...` & `target="_blank" rel="noopener noreferrer"` 확인, 모바일(`390x844`)·데스크톱(`1280x800`) `resize_page` 레이아웃 검증, 콘솔 에러 0건(`list_console_messages`), `lighthouse_audit` 검증

---

## 7. 마일스톤 및 승인 게이트

1. **Phase 1 — 기획 및 설계 (현재 단계)**: `github.io` + Android/iOS 홈 아이콘 반영 국문 PRD 확정 → **사용자 컨펌**
2. **Phase 2 — 구현 (컨펌 후 착수)**: `atletico-highlights/` 하위 수집 스크립트, GitHub Actions 워크플로우, `docs/` PWA 정적 웹앱 및 앱 아이콘 생성
3. **Phase 3 — QA 검증 및 배포 안내**: `pytest` + `chrome-devtools` MCP 검증 통과 후 GitHub Pages 활성화 가이드와 함께 최종 인도

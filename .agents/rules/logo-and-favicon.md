---
trigger: always_on
description: 웹앱 로고 변경 시 크롬 탭 파비콘·서비스워커 캐시까지 일괄 갱신
---

# 웹앱 로고 & 브라우저 탭 파비콘 동기화 규칙

웹앱 로고(`docs/icons/*`, 헤더 브랜드 로고, `docs/manifest.webmanifest`)를 수정하거나 교체할 때는 **반드시 아래 항목을 한 번에 함께 갱신**한다.

1. **브라우저 탭 파비콘 전용 파일/버전 갱신**: Chrome `Favicons` DB 캐시 우회를 위해 파비콘 파일명(예: `docs/icons/favicon-*.png`) 또는 새 버전을 생성해 `docs/index.html`의 `<link rel="shortcut icon">` 및 `<link rel="icon">`에 연결한다.
2. **HTML·Manifest·Service Worker 동기화**:
   - `docs/index.html`의 `<link rel="icon">`, `<link rel="shortcut icon">`, `<link rel="apple-touch-icon">`, `<link rel="manifest">`, 헤더 `<img>` `src` 쿼리/파일명을 함께 갱신한다.
   - `docs/sw.js`의 `CACHE` 이름(`atleti-shell-vN`)과 `SHELL` 배열의 아이콘/매니페스트 경로를 함께 올려 구버전 캐시가 남지 않도록 한다.
3. **투명 배경 및 iOS 예외**: 웹앱/파비콘용(`icon-192.png`, `icon-512.png`, `favicon-*.png`)은 투명 배경(RGBA)을 유지하고, `apple-touch-icon.png`는 iOS에서 투명 영역이 검은색으로 채워지는 것을 방지하기 위해 다크 네이비(`#0B0E1E`) 배경을 유지한다.

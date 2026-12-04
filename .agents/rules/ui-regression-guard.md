---
trigger: always_on
description: UI/디자인 수정 시 기존 확정 기능 롤백 방지 및 회귀 테스트 필수 규칙
---

# UI 회귀(Rollback) 방지 규칙

`docs/index.html`, `docs/app.js`, `docs/styles.css` 등 프론트엔드 파일을 수정하는 모든 에이전트/서브에이전트는 아래 규칙을 반드시 준수한다.

1. **전체 덮어쓰기 금지**: 기존 파일을 통째로 덮어쓰지 말고(`write_file` Overwrite 금지), 반드시 현재 파일을 읽은 뒤 필요한 부분만 `edit_file`로 수정한다.
2. **확정 기능 보존 확인**: 아래 항목이 삭제되거나 롤백되지 않았는지 `git diff`로 반드시 확인한다.
   - 노-임베드 정책 (`<iframe>`, `<video>`, `<embed>` 0건)
   - 카드 본문 내 `"YouTube에서 보기 ↗"` 텍스트 CTA(`.card__cta`) 미노출 (카드 전체 클릭 유도)
   - 썸네일 우하단 영상 길이(`.badge-duration`) 표시
   - 대회 공식 로고 SVG 배지(`LaLiga`, `UCL`, `Copa del Rey`, `Europa League`)
   - `"다음 예정 체크"` 및 `<footer>` 미노출
3. **커밋 전 회귀 테스트 실행**: 푸시 전 반드시 `python -m pytest -v` (`tests/test_ui_regression.py` 포함)를 실행해 100% 통과를 확인한다.

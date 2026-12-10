---
trigger: always_on
description: 대화/작업 시작 전 항상 GitHub 원격(origin/main) 업데이트를 먼저 확인하고 팔로업
---

# GitHub 원격 업데이트 우선 확인 규칙 (오픈클로 협업)

이 프로젝트(`atletico-highlights`)는 **오픈클로(OpenClaw)** 및 **GitHub Actions**가 원격 저장소(`origin/main`)에 직접 커밋·배포를 수행할 수 있으므로, 모든 에이전트는 아래 절차를 최우선으로 따른다.

1. **작업 시작 전 원격 상태 확인 필수**: 사용자 요청에 응답하거나 코드를 수정하기 전에 반드시 `git fetch origin` 및 `git log HEAD..origin/main --oneline`, `git diff HEAD..origin/main --stat`으로 GitHub 원격 업데이트 내역을 먼저 확인한다.
2. **오픈클로 변경사항 팔로업**: 원격에 새로운 코드/설정/데이터 커밋이 있으면 `git show` 또는 `git diff`로 변경 의도와 영향 범위를 파악하고, 로컬 작업과 충돌하지 않도록 안전하게 동기화(`git pull --rebase`)한 뒤 후속 작업을 진행한다.
3. **기존 회귀 가드 준수**: 동기화·수정 후에도 `tests/test_ui_regression.py`를 포함한 `python -m pytest -v` 전체 통과를 확인한 뒤 푸시한다.

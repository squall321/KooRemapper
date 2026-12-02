# 캠페인 설정 한 번에 · get_guide · section 따옴표 체크리스트

계획 `mcp-guide-1202.plan.md` · 맥락 `mcp-guide-1202.context-notes.md`.

- [x] 0 실태 · 사용자 결정 셋(12-02)
- [x] 1 A 백엔드 PATCH /campaigns/{id}/settings · 시험 둘(준 구역만 · 검사 실패 · 쓰기 실패면 아무것도) · 기존 캠페인 시험 48 · 변이(바로 커밋)
- [x] 2 A MCP set_campaign_settings · 옛 일곱 설명 · 계약 시험 33 · 도구 130 계약 문제 0
- [x] 3 B 대표 업무 표(guide.json) · get_guide · 시험(이름 · 입구 · 쓰기 표지 — 변이 둘)
- [x] 4 C section YAML 따옴표 — 가지 `section-yaml`(`daf45882` · 서브에이전트) · 같은 결함 일곱 · extract-parts · cleanup-nodes 도 · 회귀 44 ·
  옛 바이너리 실패 · 새 바이너리 통과 확인 — **다음 바이너리 판에 싣는다(main 아님)**
- [x] 5 전체 회귀 1243 · 스모크 여섯(도구 130) · 실측 7/7 → main `b3e688f` · Drive `dist-20261202-232119Z` · cae00 §1-22 · 포털 71 알림

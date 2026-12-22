# 다음 바이너리 판(12-19) 체크리스트

계획 `next-binary-1219.plan.md` · 맥락 `next-binary-1219.context-notes.md`.

- [x] 0 SP 확인 — main d8c1004(v0.4.124) · 키트 2026-12-06 · coreapi · kit · importer diff 0 → 통합 가지에서 올림(a8bfb0dd · SP 시험 243 통과)
- [x] 1 계획 · 체크리스트 · 맥락(이 문서들 · DF-RL 문서 리포로 옮김)
- [x] 2 갈래 띄우기 — K23 · RD · RB · VA · PY(지시문 `S/briefs/wave12_*.md`)
- [x] 3 갈림길 — 갈래 forks.md → 사용자 결정 → 결정 기록(`S/briefs/wave8_decisions.md`) — 12-19 아홉 묶음(맥락 노트 3 절)
- [x] 4 갈래 끝 보고 → 적대적 검토(갈래마다) → 고침 — 첫 검토 넷 · K23 전체 · 끝 고침 둘(C++ 셋 · PY) → 결정 열둘 → 고침 갈래 넷(fix-*-1220) → 검토 탐침 다시(닫힘)
- [x] 5 통합 가지에 합침 · 전체 회귀 · 관문 — 5fe6d721 · 켬 · 끔 · 호환 a1da83c5 회귀 260/260 · 단위 303 · help · 백엔드 1977(환경 빨강만) · SP f018493 265
- [x] 6 호환 빌드 · main · dev · 스모크 · Drive · cae00 §1-26 · 알림 · 메모리 — main aa96ca8f · Drive dist-20261220-084309Z · dev 0035 · 스모크 여섯(플랫폼 op 65/65 — deck_variants 짝 파일 스모크 고침 dd25f978) · 알림 넷

## 13차 끝 고침(12-22 · 사용자 결정 둘)

- [x] B1 disconnect 뒤에 이어 도는 단계 — 나눈 연결을 읽어야 하는 단계는 종료 코드 1 로 멈추고 「assemble 을 둘로 나눠 돌리라」 고 안내(맥락 노트 5 절)
- [x] B3 implicit · modal · explicit 의 이완 곡선 — 가리키는 카드가 있으면 남기고 카드와 번호를 경고 한 줄로 말한다(맥락 노트 5 절)
- [x] 13차 올리기 — main b15ca99e · 바이너리 5229ec13 · Drive dist-20261222-233350Z · 마이그레이션 없음 · 회귀 280/280 × 3(켬 · 끔 · 호환) · 스모크 여섯 · cae00 §1-27. 넣지 않은 것은 `next-binary-1223.plan.md`

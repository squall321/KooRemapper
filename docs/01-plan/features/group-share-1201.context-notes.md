# 같은 그룹 공유 맥락

계획 `group-share-1201.plan.md` · 체크리스트 `group-share-1201.checklist.md`.

## 1. 실태(2026-12-01 dev)
- 사용자 65 · department 0 · team 0. 세션 48 모두 private. 리포트 14 · shared_affiliation 0.
- 사용자를 만드는 곳 셋(auth SSO 첫 로그인 · auth 가입 · admin 만들기)이 소속을 안 채운다. `users.department` · `team` 을 쓰는 곳은
  `shared/visibility.py` 의 판정뿐이다.
- 리포트에는 따로 「소속 단위 읽기 공유」 가 있다(`shared/affiliation.py` — 게이트웨이가 서명한 소속 머리 두 장, 리포트 반입 때
  `shared_affiliation`). 세션 공개 범위와는 다른 길이다.
- 콘솔은 주인 여부를 모른다 — 공유가 살면 남의 세션에 올리기 · 실행 단추가 보이고 눌러야 404 다. 읽기 전용 표시가 함께 가야 한다.

## 2. 결정(사용자 12-01) — 계획 1절
- 그룹 = 포털이 서명한 소속. 「부서」 칸에 둔다(4단 어휘 그대로). 팀 칸은 채우는 곳이 없어 화면에서 뺀다.
- 기본 같은 그룹 공개 — 모델 칸 기본(private)은 두고 만들기 길(REST · MCP)에서만 department. 내부가 만드는 세션까지 넓히지 않는다.

## 3. 열린 것
- 콘솔(브라우저 · 포털 SSO 서브패스)에도 소속 머리가 오는지 — 포털 71 에 물음(12-01). 안 오면 콘솔만 쓰는 사람은 MCP 를 한 번 거치기 전까지
  그룹이 비어 있다.

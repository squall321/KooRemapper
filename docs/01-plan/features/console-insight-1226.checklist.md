# 웹 콘솔 고도화 체크리스트(12-26)

계획 — `console-insight-1226.plan.md` · 정한 것과 까닭 — `console-insight-1226.context-notes.md`

- [x] 바이너리 `dt_len` · `shares_nodes_with` · `model.run` — `37341939` · 회귀 `test_modelmeta_dt_len` · `test_modelmeta_run_cards` · 설명서 §43.5 · 도움말 · 카탈로그
- [x] 덱 요지 서버 · REST · MCP `deck_overview` · 백엔드 시험 — `0099cd8b` · `51d686bf` · `1a1cbeda` · `test_deck_overview`
- [x] 작은 그림 PNG · 상한 · 시험 — `0099cd8b` · 그림을 기다리는 동안 DB 연결을 놓는다(`c8ef7566`)
- [x] 세션 목록 응답에 요지 칸 — `brief`(파트 수 · 질량 · 크기 · 시간 간격)
- [x] 리포트 한눈에 서버 · REST · MCP `report_headline` · 시험 — `5fdb9f9e` · `test_report_headline`
- [x] 「지금 볼 것」 서버 · REST · MCP(`get_guide` 의 `attention`) · 시험 — `9b9e8fcf` · `4cbf12bd` · `test_attention`
- [x] 글꼴(고지 파일) · 색 · 공용 조각 — `0a0e1da2` · `5d3093b1`
- [x] 위 막대 · 좁은 화면 서랍 · 계정 메뉴 — `0a0e1da2` · `0a9a137b`
- [x] 세션 화면 탭 · 왼쪽 목록 · 개요 탭 — `bbfcdc89`
- [x] 파일 탭 · 실행 탭 · 비교 탭 · 개정 탭 · 리포트 탭 — `bbfcdc89` · `b0e71cff` · `c9af9387` · `1210c36f`
- [x] 첫 화면 · 세션 목록 · 리포트 화면과 목록 · 작업 목록 · 오퍼레이션 목록 — `12113398` · `dc113090` · `1fbe335f`
- [x] tsc · vitest · e2e(바뀐 자리 맞춤 · 새 시험) — `bf3e38bf` 부터
- [x] 실제 브라우저 확인 — 1440 · 1024 · 390, 밝게 · 어둡게, 빈 계정 · 공유받은 세션 · Tab 키로 여섯 화면
- [x] 문서(설명서 · 길잡이) · 맥락 기록 — `665ae780` · 이 파일

## 계획에 없었지만 하다가 찾아 고친 것

- [x] 낙하 방향이 실제와 달랐다 — 경도 · 위도의 식, 3D 구의 좌우, 가까운 각도 거르기, 캠페인의 방향 이름(`0731ce9f` · 이관 0036)
- [x] 덱 비교의 짝짓기 — 양쪽 다 여럿이면 이름이 하나만 겹칠 때 그것(`4e43c64e`), 콘솔은 못 고르면 개요가 보인 덱으로 한 번 더 묻는다(`c9af9387`)
- [x] 덱 비교의 질량을 g 로 — 두 덱의 밀도가 한 단위로 읽힐 때만(`8c040409`)

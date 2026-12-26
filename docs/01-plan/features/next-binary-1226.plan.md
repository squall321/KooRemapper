# 다음 판 — 미룬 결함 · codex 가지 · 웹 고도화 (2026-12-26)

사용자 지시는 「forge-roundtrip-1224 를 다시 빌드 · 시험해 통과하면 게시하고, 미룬 결함을 고치고, codex 가 한 것 가운데 안 겹치는 것은 모두 넣어줘」 이고,
이어서 「bkit 업데이트도」 와 「웹도 다른 Forge 와 견줘 정교함과 인사이트가 보이게」 를 더했다.

게시는 앞 판(`dist-20261225-235740Z` · 바이너리 `ace033f2`)까지 끝났다. 이 판은 가지 `dev-1226` 에 모으고, 게시는 사용자에게 다시 묻는다.

## 무엇을 하나

| 갈래 | 무엇 | 문서 |
|---|---|---|
| 미룬 결함 | `deferred-defects-1224.plan.md` 의 98 줄을 여섯 묶음(플랫폼 · 재질과 응력 · 배터리와 접촉 · 리더와 메타 · 요소와 섹션 · 내보내기와 조각)으로 나눠 고친다 | 그 계획의 칸 · `docs/03-analysis/deferred-defects-1224.analysis.md` |
| 새로 찾은 결함 | 위를 고치며 찾은 것 가운데 말없이 틀리는 것을 이 판에서 고친다 | 아래 「새로 찾은 것」 |
| codex 가지 | 부착 검토와 그 안전장치 | `codex-carryover-1226.*` |
| 웹 | 덱 요지 · 리포트 한눈에 · 지금 볼 것 · 화면 다시 짜기 | `console-insight-1226.*` |
| bkit | 기록을 실제 계획 66 개로 맞춘다 | `docs/01-plan/_INDEX.md` · `docs/03-analysis/open-items-1226.analysis.md` |

## 차례와 확인

1. 묶음마다 따로 가지에서 고친다 → 옛 바이너리에서 빨갛고 새 것에서 초록인 회귀를 항목마다 둔다.
2. 하나씩 `dev-1226` 에 합친다 → 합칠 때마다 빌드 · 단위 시험 · 전체 회귀.
3. 다 합친 뒤 → 백엔드 전체 · MCP 계약 · 콘솔 vitest · tsc · 브라우저 시험, 카탈로그 op 의 산출 대조, 실물 덱 말뭉치 대조.
4. 코드를 쓰지 않은 사람의 눈으로 적대적 검토 → 찾은 것을 고치고 다시 3.
5. 게시할지 사용자에게 묻는다. 하기로 하면 builder.sif 로 짓고 §1-34 를 쓴다.

## 게시할 때 알릴 것

- 데이터베이스 이관이 하나 있다(`0036` — 낙하 방향의 값을 다시 적는다. 되돌릴 수 있다).
- MCP 도구가 143 → 146 이다(`deck_overview` · `report_headline` · `campaign_overview`). `get_guide` 의 답에 `attention`, `compare_reports` 의 답에 `verdicts` 가 생긴다.
- REST 에 `GET /reports/{id}/headline` · `GET /reports/compare` · `GET /campaigns/{id}/overview` · `GET /attention` 이 생기고, 캠페인 목록에 `runs_reported`, 리포트 목록에 `stress_unit` 이 붙는다.
- ★캠페인의 응력을 MPa 로 맞춰 견준다. GPa · Pa 단위계의 리포트가 든 캠페인은 표와 여유의 값이 바뀐다.
- 자동 판정의 기준 이름이 「무리 all」 대신 「모든 파트」 로 온다. KPI 의 열쇠는 그대로다.
- `modelmeta` 의 `model.run` 에 `endcyc` · `d3plot_lcdt` · `d3plot_npltc`, 접촉에 `shloff` · `shloff_read` 가 붙는다.
- DB 가 끊긴 사이 깨진 작업을 이어진 뒤 실패로 닫는다. 전에는 다시 띄울 때까지 「도는 중」 으로 남았다.
- ★계획에 `touches_changed` 줄이 있는 이월 덱은 세션 주인이 콘솔에서 덱을 고르기 전까지 자동 해석에 나가지 않는다. 포털에는 `human_input` 으로 보인다. 앞 세션을 이 판 전에 지운 이월 세션도
  정할 때까지 멈춘다.
- 산출이 바뀌는 덱과 새로 종료 코드 1 이 되는 설정은 맥락 기록의 표에 모았다.
- 콘솔의 기본 화면이 밝은 쪽이다. 고른 적이 있는 사람은 그대로다.

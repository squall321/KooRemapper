# 다음 바이너리 판(2026-12-19) — K23 · U4 · 펼치지 않은 인클루드 *NODE (+ DF-RL C++ 몫)

체크리스트 `next-binary-1219.checklist.md` · 맥락 `next-binary-1219.context-notes.md`. 앞 판은 바이너리 `448b2dbc`(12-14 · main `16cf0538` ·
Drive `dist-20261214-115835Z` · cae00 §1-25). DF-RL 의 C++ 몫(DF-RL2 · 3 · 4 · 5)은 `cad-revision-loop-1212.plan.md` 가 정하고 이 판에 함께 싣는다.

## 0. 사용자 결정(고른 선택지의 설명 문장 전체가 규격)
- K23 규칙(12-14) — 「새 절점을 낳은 부모(모서리 두 끝 · refine · split 은 그 면 · 요소의 꼭짓점)가 모두 든 목록 절점 세트에 새 절점을 넣고,
  *INITIAL_VELOCITY_NODE 는 부모 값의 평균으로 · *BOUNDARY_SPC_NODE 는 부모가 함께 막은 자유도로 줄을 더한다. 그 세트를 *LOAD_NODE_SET 이 쓰면(총 힘이
  커진다) 그 세트는 두고 경고, 그 밖의 절점 줄 카드(하중 점 · 이력 · 구속)와 범위 꼴 세트(GENERATE)는 그대로 두고 경고 한 줄.」
- 싣는 때(12-14) — 「바로 짓되 다음 물결(U4 — 다른 op 리더의 수 칸 엄격 · 펼치지 않은 인클루드 *NODE 읽기)과 한 바이너리 판으로 올린다. 짓기 전에 말뭉치
  대조를 하고 적대적 검토를 거친다.」
- U4(12-14 마지막 검토 뒤) — 「이번 판은 두고, 다음 물결에서 같은 규칙으로 넓힌다(말뭉치 대조 먼저).」 — 같은 규칙은 Q3(12-12) 「assemble · 단독 설정의 수 칸
  전부(약 250 자리)를 한 규칙으로」 · Q5 「괄호 목록 꼴이 아닌 수 목록 값이면 rc 1」 · 빈 인자 null(12-13) 「C++ 의 엄격 읽기는 그대로 두어, 사람이 손으로 쓴 YAML 의
  `key:`(값 빠뜨림)는 rc 1 로 알린다」.
- 「하려고 했던 거 다 진행해」(12-19).

## 1. 잰 사실(K23 · 12-14 · 바이너리 448b2dbc · 탐침 `S/k23/tools` — mkdecks · analyze · expect)
| op | 새 절점 | 기하로 바닥/가장자리 세트에 들어가야 할 수 | 세트 · 초기 속도 줄 · SPC 줄에 들어간 수 |
|---|---|---|---|
| convert hex20 | 33 | 12 | 0 |
| elform 23 올림 | 33 | 12 | 0 |
| refine(솔리드 · 2) | 57 | 16 | 0 |
| split(z · 2) | 9 | 0 | 0(전체 세트에도 0) |
| convert quad8 | 12 | 2 | 0 |
| convert tria6 | 16 | 2 | 0 |
| refine(셸 · 2) | 16 | 2 | 0 |
| convert tet10(two_tets) | 9 | — | 0 |
- 모두 rc 0. Vol_I — `*LOAD_NODE` 「each node in a set」(절점을 더하면 총 힘이 커진다) · `*ELEMENT_MASS_NODE_SET` 「equally distributed」(합 그대로).
- 펼치지 않은 인클루드의 `*NODE` 는 지금 읽지 않는다 — 주 덱 요소의 절점이 인클루드에만 있으면 split · refine · 차수 올림이 rc 1(11차 검토 D2 · fc704b67 —
  「flatten_includes: true 로」).

## 2. 갈래(작업 트리 `.claude/worktrees/<가지>` · 바탕은 통합 가지 `integrate-1219` = main `f966868e` + SP d8c1004 + 이 계획)
| 갈래 | 가지 | 맡는 것 |
|---|---|---|
| K23 | `cpp-k23-1219` | 새 절점을 낳는 op(잰 일곱 + fillet 변환 옵션 · 그 밖은 재어 보고)의 세트 · 절점 줄 카드 넓히기(결정 문장대로) |
| RD | `cpp-rd-1219` | U4 — 남은 op 리더(load · boundary · rbe · matdb · database · contact … · extract-parts null)의 수 칸 엄격 · 펼치지 않은 인클루드 `*NODE` 읽기 |
| RB | `cpp-rebind-1219` | DF-RL2(이월 적용 rebind geometric · rebind_tol · shared_nodes follow · 보고) · DF-RL3(레시피 덱 반쪽 산출) |
| VA | `cpp-variants-1219` | DF-RL4 + 5 — `deck_variants`(§8 기저 · §7 deck_param — 간격 목표 · 맞대기 포함) · pyKooCAE 입출력 꼴 초안 |
| PY | `py-dfrl-1219` | DF-RL1 · 6 · 7 · 8 · 일괄 덱 플랫폼 몫 · 콘솔 화면 |

## 3. 규칙
- 공통 규칙 `S/briefs/wave12_common.md`(8차 공통 규칙 + 이 물결 덧붙임). 결정 원문 `S/briefs/wave8_decisions.md`.
- 새 rc 1 · 산출이 바뀌는 고침은 짓기 전에 말뭉치(저장소 339 · /data 554 덱 · 실물 assemble 설정 194 · 저장소 · /data 설정 353)를 옛 판 · 새 판으로 돌려 표로 보인다.
  새로 막히는 실물이 있으면 짓지 말고 `forks.md`.
- 서브에이전트가 지은 것은 적대적 검토 뒤 main(메모리 규칙). 갈래마다 끝 보고 → 검토 → 통합 가지에 합침.

## 4. 올리기 차례
1. 갈래 끝 · 검토 · 고침 → `integrate-1219` 에 합침(충돌 — catalog_data.json · HelpCatalogData.inc(gen_help_cpp) · ModelAssembler.cpp · 매뉴얼).
2. 회귀 — C++ 켠 · 끈 · 호환 · 단위 · help · gen_help --check · 백엔드 전체 · MCP 계약 · 콘솔 관문 --release · SP.
3. 호환 빌드(TetGen 켬 · glibc ≤ 2.35) → main(ff) → dev(D5 꼴 — 이관 0035 가 있으면 워커 · API 함께 멈춤) → 스모크 여섯 · allops → Drive → cae00 §1-26 → 알림
   (포털 · StepForge(SP d8c1004 같은 커밋 · 새 바이너리) · pyKooCAE(다시 굽기 — K23 · U4) · SmartTwinMCP · KooD3plotReader).

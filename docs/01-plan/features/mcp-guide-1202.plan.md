# 캠페인 설정 한 번에 · 앱 입구 get_guide · section YAML 따옴표(2026-12-02)

체크리스트 `mcp-guide-1202.checklist.md` · 맥락 `mcp-guide-1202.context-notes.md`. 앞 일 `mcp-modernize-1127.*`(공통 계약 — 묶기는 제안만 ·
R1 ~ R3 로드맵).

## 0. 지금
- 캠페인 설정 도구 일곱(`set_campaign_health_thresholds` · `_required_extractions` · `_part_groups` · `_criteria` · `_sites` · `_pair_rule` ·
  `_frame_offset`)은 구역마다 PUT 이고 저마다 커밋한다 — 여럿을 바꾸다 중간에 실패하면 앞의 것만 바뀐 채 남는다.
- 앱 입구(포털 공통 계약 R3)가 없다 — `whoami` · `system_capabilities` 가 흩어져 있고, 대표 업무 안내(R2)도 없다.
- `section` 은 YAML 값의 따옴표를 벗기지 않는다(다른 op 은 벗긴다 — 12-02 실측). 이번엔 API 가 뜻이 바뀌는 글자가 든 경로를 거절해 우회했다.

## 1. 사용자 결정(12-02)
| 물음 | 고른 것 |
|---|---|
| 도구 묶기 | 캠페인 설정만 — 한 번에 바꾸는 도구 하나와 백엔드 한 번 바꾸기 길. 옛 일곱은 남기고 설명에서 새 도구를 권한다. 리포트 분석 도구는 그대로 |
| R3 앱 입구 | 새 도구 `get_guide` — 지금 사람 · 그룹 · 세션 수 · 켜진 기능과 대표 업무 다섯(차례 · 입구 도구 · 확인할 쓰기). R2 도 같이 |
| section 따옴표 | 고치고 다음 바이너리 판에 |

## 2. 설계
- A. `PATCH /campaigns/{id}/settings {health_thresholds?, required_extractions?, part_groups?, criteria?, sites?, pair_rule?, frame_offset?}` —
  준 구역만 바꾼다. 일곱 구역을 **모두 검사한 뒤** 한 커밋으로 쓰고, 검사나 쓰기가 하나라도 실패하면 아무것도 바꾸지 않는다(되돌린다).
  검사 · 정규화는 옛 PUT 과 같은 함수(떼어 내 함께 쓴다). 응답은 바뀐 구역마다 지금 값. MCP `set_campaign_settings` — 인자 꼴은 옛 일곱의
  것을 그대로 쓴다. 옛 일곱은 그대로 두고 설명에 「여럿을 한 번에(반만 바뀌지 않게)는 set_campaign_settings」.
- B. 대표 업무 표(정본 파일 하나 — `platform/mcp_server/guide.json`) — 업무마다 목적 · 차례(도구 이름) · 입구 도구 · 확인할 쓰기. `get_guide`
  (읽기)는 그 표에 지금 사람(이메일 · 그룹) · 내 세션 수 · 보이는 남의 세션 수 · 켜진 기능을 붙여 돌려준다. 시험 — 표의 도구 이름이 모두
  있는 도구이고 「확인할 쓰기」 가 쓰기 표지 도구인지. 포털 71 에 R2(표) · R3(`get_guide`)를 알린다.
- C. `section` 의 YAML 읽기를 공용 규칙(따옴표 · 주석)으로 + 회귀 — 가지 `section-yaml` 에 두고 다음 바이너리 판에 싣는다(이번엔 안 올린다).

## 3. 올림
A · B 는 파이썬 판 — 전체 회귀 · 스모크 · main · dev(API · MCP 재기동 — 도구 128 → 130) · Drive · cae00 절 · 포털 알림. C 는 가지에 둔다.

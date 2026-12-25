# 조각을 파트 자리에 넣기 — `place_fragment` (2026-12-24)

체크리스트 `place-fragment-1224.checklist.md` · 맥락 `place-fragment-1224.context-notes.md`.

## 1. 무엇을 왜
부품 앱(ThermalForge · MagneticsForge · PackageForge · PCBForge)이 내는 덱 조각을 폰 덱의 자리표시 파트 자리에 넣는다.
지금은 앱이 `*INCLUDE_TRANSFORM` 으로 끼우라고 안내하는데, 그 카드를 펼치는 도구가 어디에도 없고 DynaForge 는 따라 읽지 않으며
BatteryForge · InterconnectForge 는 그 카드가 든 덱을 거절한다. 조각 넷을 차례로 넣어 본 원형 스크립트로 되는 것은 확인했다.
그 일을 op 하나로 한다. 결과는 늘 한 파일이다.

## 2. 꼴
```yaml
model: phone.k
output: phone_vc
fragment: vc_L0S_part.k
target_pids: [40]            # 비울 파트. 없으면 더하기만 한다
at: [90, 96, 7.44]           # 조각 원점이 갈 자리(덱 좌표) — 또는 align
align: bottom                # bottom · center · top — 대상의 가장 얇은 축으로 맞춘다. at 과 둘 가운데 하나만
axis: [0, 0, 1]              # 옮기기 전에 조각 원점을 지나는 축으로 angle 도 돌린다(선택)
angle: 90
fragment_units: kg-mm-ms     # 둘 다 주거나 둘 다 뺀다
deck_units: t-mm-s
pid_refs: strict             # strict(기본) · warn
flatten_includes: true
report: phone_vc.json
```

## 3. 차례
1. 조각 읽기 — 아는 카드만 받는다(닫힌 목록). 모르는 카드 · 해석 설정 · 하중 · 경계 카드 · 인클루드 · `&` 변수는 이름을 대고 거절한다.
2. 단위 — 키가 없으면 밀도로 견줘 1000 배쯤 다르면 멈추고 두 키를 알려 준다. 키가 있으면 칸의 차원을 아는 카드만 바꾼다.
3. 번호 — 종류마다(절점 · 요소 · 파트 · 섹션 · 재질 · 열 재질 · 모래시계 · 세트 · 곡선/함수 · 접촉) 겹치지 않으면 그대로, 겹치면 그 종류째 덱의
   가장 큰 번호 위로 민다. 인클루드 닫힘까지 센다.
4. 대상 비우기 — 요소 · `*PART` · 아무도 안 쓰는 절점을 뺀다. 이웃과 나눠 쓰는 절점은 남기고 적는다.
5. 옮기기 — 회전 → 이동. 절점 · 기준 형상 좌표 · 재질 방향 · 초기 응력 텐서를 함께 돌린다.
6. 참조 — 비운 PID 를 가리키던 자리를 새 PID 로. 못 옮기는 자리는 `pid_refs`(strict 면 아무것도 쓰지 않고 rc 1).
7. 확인 — `info` 가 쓰는 참조 무결성 검사를 앞뒤로 돌려 늘었으면 쓰지 않는다. 산출은 마지막에 한 번 쓴다.

## 4. 지을 것
- `include/parser/PartCards.h` · `src/parser/PartCards.cpp` — 파트 카드 걸음 · 층 파트 · 밀도 · 상자와 질량(두께 · NLOC 포함). 밀도와 층 읽기는
  modelmeta 에 있던 것을 옮긴다(쓰는 곳이 둘이 된다).
- `include/parser/FragmentCards.h` · `src/parser/FragmentCards.cpp` — 닫힌 목록 · 칸 표 · 번호 · 단위 · 회전.
- `src/commands/place_fragment.{h,cpp}` — 설정 · 덱 쪽 · 산출 · 보고.
- `ModelAssembler::processPlacedReferences` — restack · merge 의 참조 이관을 「파트 여럿이 들어온다」 꼴로 쓴다.
- 도움말 · 설명서 · 카탈로그 · 플랫폼 이름표 · 회귀 `tools/regress/test_place_fragment.py`.

## 5. 끝난 것으로 보는 기준
- 원형이 만든 세 덱(열 · 자석 · 패키지)과 절점 자리 · 요소 수 · 파트 수 · 질량이 같다.
- 실패 길(번호 겹침 · 단위 · 나눠 쓴 절점 · 세그먼트 세트 · 모르는 카드 · LONG · 인클루드에만 있는 대상 · at/align 둘 다/둘 다 없음)이 rc 1 이고 덱이 없다.
- 있던 회귀가 그대로 초록이다.

## 6. 둘째 몫 — `*INITIAL_FOAM_REFERENCE_GEOMETRY`
PCBForge 는 휨을 이 카드로 넣는다. 절점을 옮기거나 번호를 바꾸는 다른 op 이 이 카드를 어떻게 두는지 표로 재고, 강체 이동 · 번호 바꿈은 카드도 같이,
변형시키는 op · 절점을 지우는 op 은 경고를 낸다.

# 새 파트가 닮은 옛 파트의 접촉을 물려받기 — 설계(DF-RL3 (e) · 2026-12-21 · 사용자 결정 12-22 를 담아 지음)

사용자 결정(12-21) — 「새 파트 연결 먼저 · 설계부터 낸다.」 §1 · §2 는 짓기 전의 모습이다. 결정은 §6 에 있다.

## 1. 지금 무엇이 빠지나
CAD 개정에 새 파트가 생기면 StepForge 가 조각(메시)을 지어 보내고 `apply_carryover_plan` 이 덱에 넣는다.

| 물려받을 것 | 지금 |
|---|---|
| 재질 · 섹션 · 메시 규칙 | **된다** — StepForge 가 닮은 옛 파트의 SECID · MID 로 조각을 짓는다(`carryover_build.py` added 줄). 12월 계획은 우리가 할 일로 적었으나 할 것이 없다 |
| 접촉 | **안 된다** — 새 파트를 덱의 어느 접촉에도 더하지 않고, 그 사실도 말하지 않는다 |
| 점용접 · CNRB · 볼트 · 강체 묶음 | **안 된다** — 위와 같다 |

접촉 없는 새 파트는 다른 파트를 뚫고 지나간다. 솔버는 정상 종료하므로 결과를 봐야 안다.

## 2. 실물 덱은 접촉을 어떻게 거나(말뭉치 894 덱 · 12-21)
| 꼴 | 덱 | 새 파트에 필요한 일 |
|---|---|---|
| 전체 단일면(SURFA 0) | 103 | 없음 — 새 파트가 저절로 든다 |
| 파트 대 전체 | 57 | 옛 파트가 이름으로 걸린 쪽이면 접촉을 하나 더 |
| 파트 대 파트 | 124 | 접촉을 하나 더 |
| 묶음(TIED) 파트 대 파트 | 93 | 접촉을 하나 더 — 실제로 닿을 때만 뜻이 있다 |
| 묶음 세그먼트 · 절점 세트 | 47 · 22 | 옛 파트의 면 · 절점 목록이라 옮길 수 없다 |
| 파트 세트 | 10 안팎 | 세트에 PID 를 더한다 |

12월 계획의 「파트 세트에 PID 를 더한다」 는 가장 드문 꼴이었다.

## 3. 동작
옵션 `new_part_contacts` 하나를 `apply_carryover_plan` · 파생 REST · MCP 에 더한다.
- `report`(기본) — 덱 바이트는 지금과 같다. 새 파트마다 닮은 옛 파트(`suggestion.deck_pid`)가 걸린 접촉 · 연결을 보고에 싣는다.
- `inherit` — 아래 규칙으로 접촉을 물려준다.

두 옵션 모두 말하는 것(덱은 바꾸지 않는다).
- 새 파트가 드는 접촉이 하나도 없으면 경고 `new_part_no_contact`. 읽지 못한 접촉이나 상자가 붙은 접촉이 있으면 없다고 단정하지 않는다.
- 새 파트가 닿았는데 둘을 함께 받는 접촉이 없는 옛 파트마다 `review` 한 줄(`old_part_touch`)과 경고 `new_part_touch_no_contact`. 어떤 접촉을 걸지는 사람이 정한다(사용자 결정 12-22).
- 옛 파트를 담은 카드(초기 속도 · 강체 벽 · 중력과 몸 하중 · 감쇠 · 구속 …) 가운데 새 파트가 빠진 것을 `missing_in_card` 로, 초기 속도가 빠지면 경고 `new_part_no_initial_velocity` 를 따로(사용자 결정 12-22). 초기 속도를 거는 것은 따로 고르는 칸 `new_part_velocity` 다(사용자 결정 12-23 · 설명서 §52.12).

`inherit` 의 규칙. B 는 닮은 옛 파트, N 은 새 파트다.
1. 전체 접촉이 이미 N 을 품으면 일반 접촉은 물려주지 않고 그렇다고 적는다. 묶음 접촉(TIED · SPOTWELD · 파손 전까지 붙는 TIEBREAK)은 전체 접촉이 있어도 규칙 4 대로 물려준다(사용자 결정 12-22 — 전체 접촉은 뚫고 지나감을 막을 뿐 붙이지 않는다).
2. B 가 파트로 걸린 접촉은 카드 묶음을 통째로 베껴 B 자리에 N 을 넣는다. 마찰 · 두께 · 선택 카드 · MPP 줄이 그대로 간다. ID 카드가 있으면 새 CID 를 낸다.
3. B 가 든 파트 세트로 걸린 접촉은, 그 세트를 접촉만 쓰면 N 을 더한다. 하중 · 감쇠 따위도 쓰면 세트를 베껴 접촉이 새 세트를 가리키게 한다(접촉 밖의 뜻이 바뀌지 않게).
   읽지 못한 접촉이 그 세트를 쓰는 것일 수 있어도 세트를 베낀다. 한쪽은 파트 B, 다른 쪽은 B 도 든 세트인 접촉은 베낀 접촉만 새 세트를 가리킨다(원래 세트에 더하면 같은 짝이 두 접촉에 든다).
   접촉이 주 덱에 있고 세트가 인클루드에 있으면 세트를 주 덱에 새 SID 로 베껴 접촉이 그것을 가리키게 한다(사용자 결정 12-22). 인클루드는 손대지 않고, 가리킬 세트를 바꿔야 할 접촉이 인클루드에 있으면 `review` 로 낸다.
4. 묶음 접촉은 전체 접촉이 있든 없든 N 의 겉면이 상대 겉면에 닿을 때만 베낀다. 닿음은 두 겉면의 최단 거리가 B 와 상대의 거리 이하이거나 N 의 평균 모서리 길이의 5 % 이하인 것이다. 셸은 두께의 절반을 뺀다. 이 계획이 지우는 파트는 처음부터 없는 것으로 친다. 5 % 밖인데 B 의 거리 덕에 베낀 것은 그 거리를 `gap_mm` 에 적는다(사용자 결정 12-22).
5. 옮길 수 없는 것(세그먼트 · 절점 세트 접촉 · 점용접 · CNRB · 볼트 보 · 강체 묶음 · 접착층 · 힘을 재는 `*CONTACT_FORCE_TRANSDUCER_*`)은 짓지 않고 `review` 로 목록을 낸다.
6. 쓴 덱을 되읽어 베낀 접촉이 원본과 PID · CID 만 다른지 확인한다. 다르면 덱을 쓰지 않는다.
7. 새 파트 둘이 서로 닿거나 상대가 이 계획에서 지워지는 PID 면 베끼지 않고 `review` 로 낸다. 전체 접촉이 두 새 파트를 막더라도 닮은 옛 파트 둘을 붙이던 묶음이 새 파트 둘을 붙이지 않으면 말한다.

근거가 없으면(`deck_pid` 가 null · 옛 파트가 덱에서 지워짐 · 계획이 새 파트를 막음) 물려받지 않는다. 닮음 거리는 보고에 싣기만 한다.

## 4. 보고
`added[]` 줄에 `contacts` 를 더한다(조각이 든 새 파트만).
```json
{"like_pid": 5, "distance": 0.12, "covered_by_all": false,
 "inherited": [{"from": 3, "to": 41, "type": "AUTOMATIC_SURFACE_TO_SURFACE", "other": 7, "other_type": "part", "how": "copy",
                "set": null, "new_set": null, "gap_mm": null, "line": 812, "file": null}],
 "inheritable": [],
 "review": [{"what": "tied_segment", "id": 8, "line": 840, "file": null, "other": null, "keyword": null, "why": "옛 파트의 면이 든 세트로 걸렸다 …"},
            {"what": "old_part_touch", "id": null, "line": null, "file": null, "other": 9, "keyword": null, "why": "옛 파트 PID 9 와 닿는데 …"},
            {"what": "missing_in_card", "id": null, "line": 77, "file": null, "other": null, "keyword": "*INITIAL_VELOCITY", "why": "…"}]}
```
- `inherited` 는 실제로 물려준 것, `inheritable` 은 물려줄 수 있는 것이다. `report` 이거나 계획이 거절되면 모두 `inheritable` 에 있다. `how` 는 `copy` · `set_add` · `set_copy`.
- `review[].what` — 접촉 `covered_by_all` · `segment` · `node_set` · `shell_set`(묶음이면 앞에 `tied_`) · `part_set` · `part_set_exempt` · `contact_box` · `contact_unread` · `contact_id` ·
  `include_contact` · `force_transducer` · `tied_apart` · `tied_unmeasured` · `part_friction`, 이웃 `old_part_touch` · `touch_unmeasured` · `new_parts_touch` · `other_deleted`, 접촉 밖의 카드 `missing_in_card` ·
  `card_unread`, 연결(`modeling_recipe` 의 낱말 — `spotweld` · `cnrb` · `bolt_beam_cnrb` · `rigid_merge` · `adhesive` · `tie` …) · `connection_unread`, 근거 `no_basis`.
- 경고 — `new_part_no_contact` · `new_part_touch_no_contact` · `new_part_no_initial_velocity`.
- 초기 속도를 거는 것은 따로 고르는 칸 `new_part_velocity: report | inherit` 다(사용자 결정 12-23 · 설명서 §52.12). 닮은 옛 파트가 아니라 맞닿은 이웃의 속도를 새 카드로 더한다.

파생 요약에는 물려받은 수와 `review` 수만 싣는다. 콘솔 「개정 따라가기」 는 새 파트 줄 아래에 목록을 보인다.

## 5. 시험
말뭉치에서 접촉이 있는 덱마다 파트 하나를 「새 파트」 로 되넣어, 물려받은 접촉이 원래 접촉과 같은지 잰다(정답이 있는 시험). 그 밖에 — 꼴 여섯 × ID · MPP · LONG · I10 · 기본값은 바이트까지 그대로 ·
세트를 하중이 함께 씀 · 닿지 않는 묶음 · 지워지는 상대 · 변이 · 적대적 검토. 솔버 확인은 라이선스 만료로 못 한다.

## 6. 정한 것(사용자 결정 12-22)
1. 기본값은 `report` 다(덱 그대로 · 말만).
2. 일반 접촉은 N 이 상대와 멀어도 베낀다 — 낙하 중에 부딪칠 수 있고, 남는 접촉은 계산 시간만 조금 는다.
3. 이름은 `new_part_contacts` · `report` · `inherit` · 보고 칸 `contacts` 다.
4. 전체 접촉이 있어도 묶음은 물려준다. TIEBREAK 도 묶음과 같이 한다.
5. 힘을 재는 접촉은 베끼지 않고 목록에만 싣는다.
6. 접촉은 주 덱, 파트 세트는 인클루드에 있으면 세트를 주 덱에 베낀다.
7. 닿았는데 접촉이 없는 옛 파트마다 말한다.
8. 옛 파트를 담은 다른 카드에서 새 파트가 빠진 것을 말하고 초기 속도는 따로 경고한다.
9. 셸은 두께(층으로 준 것은 층의 합)의 절반을 빼고 재고, 옛 파트의 거리 덕에 베낀 것은 거리를 적는다.

# DynaForge 판정 기억 — 설계(DF-RL3 (f) · 2026-12-21 · 사용자 확인 대기)

사용자 결정(12-21) — 「표의 칸 · REST/MCP 이름 · 누가 적고 언제 읽는지를 설계 문서로 먼저 내고, 이름을 확인받은 뒤 짓는다.」
짝 문서 — 계획 `../../01-plan/features/cad-revision-loop-1212.plan.md` §2.3 · 포털 계약 `docs/cad-revision-loop/contract.md` §4 · StepForge `core/carryover_memory.py`(D-720).

## 1. 무엇을 푸나
CAD 개정이 올 때마다 사람이 같은 파트에 같은 판정(「이 파트는 자리로 다시 잇기를 받는다」 · 「새 브래킷은 옛 브래킷의 접촉을 물려받는다」)을 되풀이하지 않게 한다. 이월 판정
(keep · morph · remesh …)은 StepForge 가 이미 기억한다. 우리 몫은 재결속과 연결이다.

## 2. 지금 있는 것(소스로 확인 · 12-21)
| 필요한 것 | 지금 | 뜻 |
|---|---|---|
| 계보 열쇠 | StepForge 만 안다. `plan.json` 에는 일부러 넣지 않는다(우리가 모르는 칸을 거절하므로) — 곁 파일 `remembered.json` 뿐 | **열쇠를 받을 길이 없다** |
| 상황 서명 | 위와 같다. `parts[].mapping` 은 있으나 change · bucket 이 없다 | 우리가 다시 지으면 두 벌이 된다 |
| 파트마다의 판정 | 옵션 `rebind` · `rebind_tol` · `shared_nodes` 가 **세션 전체에 하나** | 기억할 단위가 아직 없다 |
| 새 파트의 연결 | C++ 가 `added[].suggestion.deck_pid` 로 닮은 옛 파트의 접촉을 물려준다(옵션 `new_part_contacts` · 12-22). 점용접 · CNRB 같은 연결은 목록만 낸다 | 접촉 판정은 옵션 하나가 세션 전체에 걸린다 |

그래서 표만 먼저 지으면 적을 값도 읽을 곳도 없다. (e) 「쓰는 자리」 가운데 접촉은 12-22 에 지었다.

## 3. 차례
1. **열쇠 받기** — StepForge 와 계약 추가 하나. 아래 §4.
2. **파트마다 판정** — 파생 요청이 PID 마다 옵션을 받는다. 아래 §5.
3. **판정 기억 표** — 재결속부터. 아래 §6 · §7.
4. **새 파트의 연결**((e)) — 재질 · 섹션은 StepForge 가, 접촉은 C++ 가 물려준다(`new-part-contacts-1221.design.md` · 12-22 에 지음). 남은 것은 같은 표에 접촉 판정을 더하는 일과 점용접 · CNRB 같은 연결이다.

1 ~ 3 은 바이너리 변경이 PID 마다 옵션 하나뿐이다. 4 는 C++ 가 크다.

## 4. 열쇠 받기(StepForge 에 청할 것)
묶음에 곁 파일 하나를 더한다. 계획 꼴은 바꾸지 않는다 — 우리 C++ 리더와 옛 판이 그대로 돈다.

```json
{"format": "stepforge-carryover-keys", "version": 1, "plan_sha256": "…",
 "rows": [{"pid": 5, "lineage": [{"project": "…", "path": "…"}],
           "situation": {"mapping": "1:1", "change": "faces_changed", "bucket": "2–10%"}},
          {"pid": 9, "lineage": null, "why": "deck_only"}]}
```
- `plan.files` 표에 이름 · sha256 · 바이트를 함께 싣는다(우리 대조가 표 밖 파일을 `extra` 로 거절한다). C++ 가 그 표의 모르는 파일을 어떻게 보는지는 짓기 전에 잰다.
- 없으면 지금과 똑같이 돈다 — 기억을 쓰지도 적지도 않는다. 서명 없는 줄(근사 · deck_only …)은 늘 사람이 본다.

## 5. 파트마다 판정
파생 요청에 `per_part` 를 더한다. 세션 옵션은 기본값으로 남는다.

```json
{"rebind": "refuse", "per_part": {"5": {"rebind": "geometric", "rebind_tol": 1.5}, "12": {"shared_nodes": "follow"}}}
```
- 같은 열쇠 판정(같은 계획 · 같은 옵션이면 같은 세션)에 `per_part` 도 든다.
- `rebind_tol` 은 지금처럼 두 기본 거리에 곱하는 배수다.
- C++ `apply_carryover_plan` 이 같은 칸을 받는다. 품질 관문은 판정과 상관없이 늘 돈다 — 기억이 관문을 넘기지 못한다.

## 6. 표 `carryover_judgments`(이관 번호는 지을 때의 head 다음 — 0036 은 케이스 방향이 썼다)
| 칸 | 꼴 | 뜻 |
|---|---|---|
| id | ULID | 줄 하나 = 판 하나. 고치면 새 줄이 는다 |
| lineage_key | text | `lineage` 를 (과제, 경로) 차례로 늘어놓은 글 — StepForge 와 같은 정렬 |
| deck_pid · mapping · change · bucket | int · text · text · text | 열쇠의 나머지. 넷이 다 같아야 쓴다 |
| kind | text | `rebind` · `shared_nodes`(나중에 `connection`) |
| decision | JSONB | §5 한 파트의 값 |
| status | text | `active` · `retired` — 지우지 않는다. 열쇠 + kind 마다 active 는 하나(부분 유일 색인) |
| made_by · user_id · reason · created_at | text · FK SET NULL · text · 시각 | 계약 §4 의 human · llm · rule. 이메일은 응답에 싣지 않는다 |
| source_session_id · plan_key | FK SET NULL · text | 어느 파생에서 정했나 |
| reused · last_used_at | int · 시각 | 다시 쓴 수 |

## 7. 누가 적고 언제 읽나
- **적기** — 사람이나 LLM 이 부를 때만. 적용이 성공했다고 저절로 적지 않는다(한 번 통과한 것과 앞으로도 그렇게 하라는 것은 다르다). 콘솔 「개정 따라가기」 의 파트 줄에 「다음에도 이렇게」 단추.
- **읽기** — 파생이 잡을 걸기 앞에. 요청의 `per_part` 가 기억보다 먼저고, 기억이 세션 기본값보다 먼저다. 쓴 것은 요약의 `remembered`(계약 §4)에 세고, 줄마다 judgment id 를 `derived_from` 에 남긴다.
- **은퇴** — 사람이 부르거나, 그 판정으로 이은 줄을 적용이 거절하면 요약이 「기억한 판정이 거절됨」 을 말한다. 저절로 은퇴시키지는 않는다.
- **범위** — 읽고 쓰는 사람은 그 StepForge 과제에 묶인 세션을 볼 수 있는 사람이다. 과제 권한 자체는 우리가 모른다(포털 linked_cad 답 대기와 같은 문제).

| 이름(확인 필요) | REST | MCP |
|---|---|---|
| 적기 · 고치기 | `POST /sessions/{id}/judgments` | `remember_carryover_judgment` |
| 보기 | `GET /sessions/{id}/judgments` | `list_carryover_judgments` |
| 은퇴 | `POST /judgments/{id}/retire` | `retire_carryover_judgment` |

## 8. 정할 것
1. 차례 — §3 대로(열쇠 → 파트마다 판정 → 표) 인가, (e) 새 파트의 연결을 먼저 하나.
2. 이름 — 표 · REST · MCP · `per_part` · 곁 파일.
3. LLM 이 적은 판정 — 바로 active 인가, 사람이 확인할 때까지 쓰지 않나.
4. StepForge 에 §4 를 청할지(그쪽 사용자 결정이 필요하다).

## 9. 시험
기억이 같은 열쇠에서만 쓰이고 네 칸 가운데 하나만 달라도 안 쓰임 · 요청 > 기억 > 기본 차례 · 동시 적기에 active 하나 · 은퇴한 줄은 안 쓰임 · 곁 파일이 없거나 plan_sha256 이 다르면 안 씀 ·
품질 관문은 기억이 있어도 거절 · 요약 1,500 자 · 옛 바이너리 · 옛 묶음 그대로.

# AIDataHub 에 핫스팟 검색 칸 제안 — DynaForge sim_report 레코드(2026-12-03)

보내는 쪽 DynaForge(KooRemapper 플랫폼). 받는 쪽 AIDataHub(AIDH) api_server. 사용자 결정 12-03 D19 「AIDH 에 칸 제안」 — 그쪽 개발이 필요하다.

## 1. 왜
- DynaForge 는 낙하 리포트(전각도 sphere · 국부 deep)를 `sim_report` 레코드로 AIDH 에 등재한다(`POST /api/records` · 팀 MX · 그룹 CAE).
- 각 레코드에 **핫스팟 요약**(응력 · 소성 변형률이 몰린 파트 · 각도)을 함께 싣지만 지금은 저장만 된다(결정 7A, 10-24) — AIDH 에서
  「PCB 에 von Mises 핫스팟이 난 과제」, 「소성 핫스팟이 3 각도 이상에서 난 판」 같은 검색을 할 수 없다.
- DynaForge 안에서는 이미 된다(`find_reports` · `report_hotspots`). AIDH 검색 · 추천(`/api/records`, `search`, `recommend`)에서도 되게 하자는
  제안이다.

## 2. 지금 싣는 꼴(바꾸지 않는다)
레코드 `content.outputs.hotspots` — DynaForge `/reports/{id}/hotspots` 와 같은 계산(`parser.hotspot_clusters`, 상위 10)이다. 핫스팟이 없거나
sphere · deep 이 아닌 리포트면 키가 없다. sphere 의 실제 칸(코드 `platform/backend/app/reports/parser.py` `_sphere_hotspots` 기준):

```json
{
  "n_clusters": 41,
  "criteria": ["plastic_strain", "vm"],
  "parts": [3, 7],
  "order": "stress_max",
  "order_note": "stress_* 는 절대값 기준이다 — direction=min 기준의 값은 음수다",
  "envelope": [
    {"part_id": 3, "part_name": "PCB", "criterion": "vm", "n_angles": 12,
     "worst_case_key": "Run_…", "worst_angle": {"name": "…", "roll": 10.0, "pitch": -35.0, "yaw": 0.0, "category": "…"},
     "stress_max": 812.5, "element_count": 18, "radius_enclosing": 1.2, "center": [0.0, 0.0, 0.0], "peak_time": 0.41}
  ],
  "envelope_note": "파트 × 기준마다 전 각도에서 가장 센(|응력| 최대) 군집 하나 — n_angles 는 그 파트·기준에 군집이 난 각도 수다"
}
```
- sphere 는 `envelope`(파트 × 기준마다 전 각도에서 가장 센 군집 하나), deep 은 `envelope` 대신 `clusters`(군집 상위 10 — 같은
  `part_id` · `part_name` · `criterion` · `stress_max` 칸을 가진다). 잘렸으면 `envelope_truncated` · `truncated` 가 `{returned, total}` 로 온다.
- `criterion` 은 후처리 생성기가 쓴 기준 낱말 그대로다(예 `vm` · `von_mises` · `plastic_strain` · `max_shear` — 생성기 판마다 다를 수 있다).
  `stress_max` 는 그 기준의 값이고 단위는 리포트 단위계를 따른다(ton-mm-s · g-mm-ms 면 MPa, 소성 변형률은 무차원). 레코드
  첨부(리포트 HTML)의 `extra.unit_system` 과 함께 읽는다.

## 3. 제안하는 검색 칸
레코드 등재 때 `content.outputs.hotspots` 에서 아래를 뽑아 색인한다(없으면 비움). DynaForge 쪽은 바꿀 것이 없다.

| 칸 | 꼴 | 뽑는 곳 |
|---|---|---|
| `hotspot_parts` | 글 목록 | `envelope[].part_name` · `clusters[].part_name`(겹침 없이 · 빈 이름은 `Part_<part_id>`) |
| `hotspot_criteria` | 글 목록 | `criteria` |
| `hotspot_max` | `{criterion: 수}` | 기준별 `abs(stress_max)` 최댓값 |
| `hotspot_angle_count` | 정수 | `envelope[].n_angles` 최댓값(deep 은 비움) |
| `hotspot_n_clusters` | 정수 | `n_clusters` |

`GET /api/records` 거르개(제안):
- `hotspot_part=<이름>`(여럿이면 하나라도 · 대소문자 무시 · 정확 일치)
- `hotspot_criterion=<낱말>`
- `min_hotspot_value=<수>`(`hotspot_criterion` 과 함께 — 그 기준의 최댓값이 이 값 이상)
- `min_hotspot_angles=<정수>`

정렬(선택) — `sort=hotspot_max` 에 `hotspot_criterion` 을 함께 주면 그 기준의 최댓값 내림차순.

## 4. 바로 쓸 수 있는 대안(그쪽이 고른다)
새 칸을 짓기 전까지는 태그로도 된다 — DynaForge 가 등재 때 `hotspot:part:<이름>` · `hotspot:criterion:<낱말>` 태그를 더하면 지금의
`tag` 거르개로 「어느 파트 · 어느 기준」 까지는 찾는다(수치 조건 · 정렬은 안 된다). 이쪽은 DynaForge 가 바꿀 일이라, 원하면 알려 주면
붙인다(그때 이미 등재된 레코드는 다시 등재해야 태그가 붙는다).

## 5. 확인할 것
- 칸 이름 · 거르개 이름은 AIDH 관례대로 바꿔도 된다 — 확정되면 DynaForge MCP `publish_report_to_datahub` 설명에 검색 방법을 적는다.
- 옛 레코드 — 이미 등재된 레코드도 `content.outputs.hotspots` 가 있으면 다시 색인으로 채울 수 있다(결정 7A 이후 등재분).
- 담당 · 연락 — DynaForge 세션(KooRemapper 리포 `docs/requests/aidh-hotspot-search-1203.md` 가 정본).

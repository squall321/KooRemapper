# 자리에 맞춰 누르고 초기응력을 적기 — `pressmap` · `prestressgate` (2026-12-27)

체크리스트 `press-map-1227.checklist.md` · 맥락 `press-map-1227.context-notes.md`.

## 1. 무엇을 왜
CAD 는 폼 · 테이프를 눌리지 않은 두께로 그려 단단한 부품과 겹쳐 둔다. 그 덱을 그대로 풀면 겹침이 틈으로 굳거나 첫 걸음에 튄다.
자리마다 두께가 다르므로 한 비율로 누를 수 없다. `pressmap` 은 층의 절점 줄마다 법선으로 자리 높이를 재고, 같은 압력이 모든 층을 지난다는 식으로
누른 두께를 구해 절점을 옮기고 초기응력(−p n⊗n)이나 기준 형상을 적는다. `prestressgate` 는 그 초기응력이 빠지거나 낡은 덱을 해석 앞에서 막는다.

## 2. 꼴
```yaml
model: set.k
output: pressed.k
drawn: free                  # free | installed — 없으면 거절
source: deck                 # deck(기본) | setinstall
setinstall: cad.zip          # source 가 setinstall 이거나 견줘 볼 때. zip 과 풀린 폴더 둘 다
part_map:                    # 묶음의 parts[].deck_pids 가 비었을 때만
  - {part: "<path 또는 key>", pid: 20}
seats:
  - name: seat1
    hard: [10, 50]           # 아래 · 위. 여럿이면 [[10, 11], [50]]
    order: [20, 30, 40]      # 아래 → 위. 비우면 덱에서 정한다
    normal: auto             # auto | [nx, ny, nz]
layers:
  - {pid: 20, part_uid: "T-1", law: {modulus_MPa: 1.0}, method: stress}   # part_uid(선택)는 이력에 남는 부품 번호
  - {pid: 30, law: {curve: foam.csv}, method: refgeom}
  - {pid: 40, role: thin}
extra_gap_mm: 0.0
blend_mm: 0.0
limits: {max_pressure_MPa: 5, min_thickness_ratio: 0.3, min_jacobian: 0.3}
flatten_includes: false
```
```yaml
model: run.k                 # prestressgate
manifest: pressed.prestress.json
setinstall: cad.zip          # 선택 — 지금 설치 정보의 지문을 견준다
report: gate.json            # 선택
```
끝 코드 — 0 됨 · 1 입력이 틀림 · 2 내부 오류 · 3 대상이 없음 · 4 한도를 넘거나 다루지 못해 거절 · 5 자체 검사에 걸림. 0 이 아니면 덱을 남기지 않는다.

## 3. 식
눌림량 C = Σt(자유) − H. 압력은 Σ t·ε(p) = C 의 근. 누른 자리 z' = z_아래 + Σ t(1 − ε) + s·t(1 − ε). 응력 σ = −p(n⊗n).

## 4. 지을 것
- `src/commands/pressmap.{h,cpp}` — 설정 · 산출 · 보고.
- `src/commands/pressmap_solve.{h,cpp}` — 절점 줄 · 광선 · 압력 · 자리 옮기기.
- `src/commands/prestressgate.{h,cpp}`.
- `include/parser/Prestress.h` · `src/parser/Prestress.cpp` — 재료 카드 지문 · 메시 지문 · 적분점 수 · 이력 읽기 · 관문 검사(둘이 함께 쓴다).
- `include/util/YamlTree.h` — 겹친 구역(자리 · 층)을 읽는 나무. `include/util/ZipRead.h` · `src/util/ZipRead.cpp` — 묶음 읽기.
- 도움말 · 카탈로그 · 설명서 · lat.md · 예제 · 회귀 `tools/regress/test_pressmap.py` · `test_prestressgate.py`.

## 5. 끝난 것으로 보는 기준
- 0.05(1.0 MPa) · 0.30(0.5) · 0.05(1.0) 를 0.30 자리에 → 0.142857 MPa · 14.2857 % · 28.5714 %. 법선 응력 −0.142857, 30° 기울이면 함께 돈다.
- 꺾인 곡선의 손 풀이와 같다. 자유 메시를 다시 누르면 원래 덱(1e-9 mm). 반지름 5 mm 원통의 테이프 두께 오차 1 % 안.
- 거절 길(단단한 것끼리 겹침 · 압력 상한 · 두께 기준 없음 · 순서 모름 · 셸 무른 층)이 정해진 코드이고 덱이 없다.
- 얇은 층은 두께가 그대로, 덮이지 않은 쪽은 그대로.
- 관문이 다섯 망가뜨림(파일 빠짐 · 재료 · 절점 · 응력 두 번 · 응력과 기준 형상)을 5 로 잡고 멀쩡한 덱은 0.
- 있던 회귀가 그대로 통과한다.

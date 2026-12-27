# 억지끼움 — 부품 정보와 설치 정보를 모아 pressmap 설정 만들기 (2026-12-27)

체크리스트 `pressfit-flatpart-1227.checklist.md` · 맥락 `pressfit-flatpart-1227.context-notes.md`. 누르기 자체는 `press-map-1227.plan.md`(C++ `pressmap`).

## 1. 무엇을 왜
눌러 조립하는 테이프 · 폼 · TIM · FPCB 의 두께와 압축 곡선은 부품 앱마다 다른 꼴(µm · kPa · % · 층의 차례)로 있고, 자리 높이는 StepForge 의 설치 정보에 있다.
이 둘과 덱의 파트 번호를 손으로 옮겨 적으면 단위와 층 차례에서 틀린다. 플랫폼이 읽어 한 꼴(`flatpart/1`)로 모으고, `setinstall/1` 과 합쳐 `pressmap` 설정을 쓴다.
**짐작하지 않는다** — 그려진 두께가 누르기 전인지 조립한 뒤인지, 어느 층이 눌리는지를 모르면 설정을 내지 않고 누가 무엇을 적어야 하는지 말한다.

## 2. 기능 둘
| | REST | MCP | 화면 |
|---|---|---|---|
| 검사 · 보기 | `POST /sessions/{id}/pressfit/check` `{files, extra?}` | `check_pressfit_files`(읽기) | 세션 「억지끼움」 |
| 설정 만들기 | `POST /sessions/{id}/pressfit/config` `{setinstall, model, parts, drawn?, regions?, limits?, name?, output?}` | `create_pressmap_config` | 같은 자리 |

- 검사는 세션을 볼 수 있으면 된다. 설정은 세션 주인만 만들고, 설정(YAML)과 합친 곡선(CSV)을 세션 파일(`generated`)로 남긴다. 같은 내용이면 다시 만들지 않는다.
- 필수 정보가 빠지면 422 가 아니라 200 과 `ready: false` · `needs[{field, text, who}]` 다. 422 는 파일 자체를 읽지 못할 때다.

## 3. 코드 — `platform/core/kooremapper_core/pressfit/`
- `box.py` — 세션 파일과 zip 을 한 상자로(크기 · 경로 한도, 지문). `column.py` — 눌림 법칙과 직렬 합치기.
- `flatpart.py` — `flatpart/1` 검사. `apps.py` — 앱 다섯의 읽개. `parts.py` — 앱 + 사람이 적은 값(extra)을 한 보기로.
- `setinstall.py` — `setinstall/1` 과 `columns.csv` 검사, 자리 높이 다시 세기.
- `config.py` — 설정. **설정의 꼴은 `_config` 와 `yaml_text` 두 곳에만 있다**(정본은 C++ `pressmap`).

부품 하나의 층이 덱에서 한 파트면 층의 법칙을 직렬로 합친다 — `ε(p) = Σ t_i ε_i(p) / Σ t_i`. 압력과 전체 눌림은 층별로 셈한 것과 같다.

## 4. 끝난 것으로 보는 기준
- 다섯 앱의 꼴이 모두 보기로 바뀌고, 필수 칸을 하나씩 뺀 것은 그 칸 이름으로 거절한다. 단위와 층 뒤집기는 손계산과 같다.
- 앱이 확인하지 않은 값이 `confirmed` 가 되지 않는다. 앱과 extra 가 다르면 두 값을 보이고 거절한다.
- 0.05(1.0 MPa) · 0.30(0.5) · 0.05(1.0) 를 0.30 자리에 → 손계산 0.142857 MPa · 14.2857 / 28.5714 / 14.2857 %.
- 시험 견본은 모두 지어낸 것이다(`platform/backend/tests/pressfit_samples.py`).

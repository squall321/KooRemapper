# 캠페인 설정 한 번에 · get_guide · section 따옴표 — 맥락 노트

## 1. 정한 것
- 옛 일곱을 지우지 않는다 — 포털 · 다른 세션이 이름으로 부르고 있다. 새 도구를 권하는 문장만 더한다(이름 · 동작 그대로).
- 한 번 바꾸기는 서비스 함수의 커밋을 미루는 꼴(`commit=False`)로 — 일곱 함수의 쓰기 내용은 그대로 두고 끝의 커밋만 한 번으로 모은다.
- 대표 업무 다섯은 고른 선택지 문장 그대로(덱 올리기 → 오퍼레이션 · 리포트 보기 · 3D · 단면 비교 · 자동 파이프라인). MCP 에는 3D 뷰어가 없어
  「3D」 업무는 그림 도구(겉모습 · 단면 · 적층)로 짜고 콘솔 뷰어 주소를 note 에 적었다. 단면 비교는 MCP 그림 도구가 같은 세션 덱만 받아
  import_session_files 로 가져오는 차례로 짰다(REST · 콘솔은 가져오지 않고 바로 견준다).
- 「확인할 쓰기」 는 차례 안의 쓰기 표지 도구 전부 — 표가 쓰기를 빠뜨리면 에이전트가 사람에게 묻지 않고 쓴다(시험이 막는다).
- MCP 이미지에는 의존만 있고 server.py 는 리포에서 읽는다 — guide.json 도 git 으로 간다(SIF 다시 굽기 없음).

## 2. section 따옴표 — 가지 section-yaml(다음 바이너리 판)
- `section` 과 같은 한 줄 읽기를 쓰던 일곱(surfview · stackdiagram · stackwrap · refshell · linkage-fit · foldsurface · applyfold)도 함께 고쳤다 —
  고치기 전엔 따옴표 값이 아예 안 돌아(경로를 못 열거나 `"wrapped".k` 같은 이름) 지금 쓰는 설정이 달라질 것이 없다. extract-parts ·
  cleanup-nodes 는 다른 결함 — 줄 전체에서 주석을 먼저 떼어 따옴표 안 ` #` 를 잘랐다(`output: "ex #2.k"` 가 rc 0 으로 `"ex` 를 썼다).
- 큰따옴표 안 이스케이프를 푼다(PyYAML 과 같다). 플랫폼 YAML 쓰기(argbuild `_dump_yaml` · pyKooCAE `_IndentDumper`)는 역슬래시를 큰따옴표로
  쓰지 않는다(평문 · 홑따옴표 · 큰따옴표면 `\\`) — 26 경우를 새 바이너리가 yaml.safe_load 와 같게 읽는다(옛 바이너리 14 어긋남).
- 바이너리가 나간 뒤 할 수 있는 것 — `surfmesh.yaml_path` 가 `#` 든 경로를 거절하는 대신 따옴표로 감싸 쓰기(그 주석 · 시험 문장도 함께).
- 남은 기존 문제(이번 범위 밖 · 사용자 결정 거리) — ① extract-parts · cleanup-nodes 가 흐름 목록을 따옴표 안 쉼표에서도 가른다(`['a, b']`).
  ② 옛 op 서른쯤은 바깥 따옴표만 벗기고 이스케이프를 풀지 않는다 — pyKooCAE 쓰기가 비 ASCII 경로를 큰따옴표 `\uD55C…` 로 내면 그 op 은 못 연다
  (플랫폼 쓰기는 allow_unicode 라 닿지 않는다).

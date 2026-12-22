# 솔버 내보내기 — 맥락 노트
- 2026-12-22 결정 — DynaForge 안 새 모듈 · 옮기고 모두 보고(strict 면 안 씀) · OData 는 덱 내용 표 · 메시부터 넷 다.
- 말뭉치 894 덱에 키워드 222 종. 많은 것은 SOLID 498 · SHELL 66 · MASS 71 · 자동 면 접촉 179 · 묶음 접촉 100+ · SPC 세트 176 · 초기 속도 126.
- OpenRadioss 는 우리 `.k` 를 그대로 읽었다(starter · 접촉 셋 · 묶음 · SPC 까지). 도는 법 — `KooSolverContainer/containers/production/openradioss_latest_x86_64_20251107.sif` 에
  `LD_LIBRARY_PATH=/opt/openradioss/src/openradioss/extlib/hm_reader/linux64:…/h3d/lib/linux64` · `RAD_CFG_PATH=/opt/openradioss/src/openradioss/hm_cfg_files` 를 줘야 한다. 입력 이름은 `<이름>_0000.k`.
- CalculiX 는 같은 폴더의 `calculix_2.21_…sif` 안 `ccx`(제 말로는 2.17). Abaqus · ANSYS 본체는 없다.
- 2026-12-22 결정 둘(받지 못하는 재질 · 풀지 못하는 해석)을 가운데 모델에 두었다 — 재질은 `ExportMaterials.h`(갈래 · 값 · 유리 절점 합치기), 해석 종류는 `Deck::analysis` 와
  대상마다의 `Target::cannot`. 하중은 결정의 글에 없는데 모델로 보아 남겼다(뺄 것은 `*CONTROL_TERMINATION` · `*CONTROL_TIMESTEP` 둘 — 나머지 해석 설정은 이미 못 옮김).
- 끝 시각을 뺀 덱은 starter 가 `*DATABASE_*` 때문에 engine 파일을 짓더라도 `/RUN` 이 없어 engine 이 멈춘다(한 요소 덱으로 봄 — `/RUN` 을 붙이면 돈다).
- ELFORM 5(1 점 ALE)는 고체에도 써서(말뭉치의 TPU 파트) 재질이 폭약 · 빈 곳 · 기체 · 유체일 때만 흐르는 파트로 본다.
- 재질 · 섹션 · 곡선(단계 3) — `ExportPhysics` 가 카드를 LS-DYNA 의 뜻 그대로 읽은 값(`Law`)으로 바꾸고 `AbaqusMaterial` · `AnsysMaterial` 이 제 식으로 적는다. 가운데에서 상수를 대상의 꼴로 미리
  바꾸지 않은 것은 같은 낱말의 뜻이 대상마다 달라서다(오그덴의 μ — Abaqus Σ2μ/α² · ANSYS Σμ/α, 이완 항 — Abaqus 장기 · ANSYS 순간 기준). 대응의 출처는 `rules/*.inc` 의 줄마다 있다.
- 곡선은 대상의 테이블 카드로 옮기지 않고 재질의 자료 줄로 편다. LS-DYNA 는 재질 곡선을 마지막 기울기로 늘리고 두 대상은 마지막 값에 멈춰, 늘린 점 하나를 붙인다.
- 말없이 버린 칸을 잡는 관문은 칸 쓸기다(`test_export_materials.py` G) — 카드의 칸을 하나씩 바꿔 산출도 대장도 그대로면 까닭 목록에 있어야 한다. 새 재질을 더하면 `CELLS` 에 한 줄이 든다.
- 재질이 없는 ANSYS 요소에 재질 번호 1 을 두면 덱의 재질 1 을 말없이 물려받는다 — 정의하지 않은 번호를 준다.
- 폼(057)은 우리가 하이퍼폼 상수를 맞추지 않고 시험 자료를 넘긴다(권고 (가) — **사용자 답 대기**, 커밋이 따로라 되돌리기 쉽다). 맞춤이 압축만 13 %, 인장까지 36 % 어긋났기 때문이다.
- ANSYS 의 181 · 057 은 카드에 E 나 푸아송비가 없어 결정의 글(「값을 읽을 수 없으면 쓰지 않는다」)대로 rc 1 이다. 곡선의 처음 기울기 · KM 으로 셈해 넣을지는 정하지 않았다.
- CalculiX 는 모르는 카드를 경고만 하고 rc 0 으로 끝나 `WARNING in calinput` 을 실패로 셌다. Abaqus · ANSYS 본체로는 아무것도 확인하지 못했다.

# 솔버 내보내기 — 맥락 노트
- 2026-12-22 결정 — DynaForge 안 새 모듈 · 옮기고 모두 보고(strict 면 안 씀) · OData 는 덱 내용 표 · 메시부터 넷 다.
- 말뭉치 894 덱에 키워드 222 종. 많은 것은 SOLID 498 · SHELL 66 · MASS 71 · 자동 면 접촉 179 · 묶음 접촉 100+ · SPC 세트 176 · 초기 속도 126.
- OpenRadioss 는 우리 `.k` 를 그대로 읽었다(starter · 접촉 셋 · 묶음 · SPC 까지). 도는 법 — `KooSolverContainer/containers/production/openradioss_latest_x86_64_20251107.sif` 에
  `LD_LIBRARY_PATH=/opt/openradioss/src/openradioss/extlib/hm_reader/linux64:…/h3d/lib/linux64` · `RAD_CFG_PATH=/opt/openradioss/src/openradioss/hm_cfg_files` 를 줘야 한다. 입력 이름은 `<이름>_0000.k`.
- CalculiX 는 같은 폴더의 `calculix_2.21_…sif` 안 `ccx`(제 말로는 2.17). Abaqus · ANSYS 본체는 없다.
- 2026-12-22 플랫폼 — 종료 코드 3 을 성공으로 읽는 것은 이 op 에서 바이너리가 이번에 쓴 보고가 「3 으로 끝났고 파일을 썼다」 고 적었을 때만이다. 수만 보면 실행기(`KOORM_JOB_LAUNCHER`)가 낸 3 도 성공이 된다.
- 플랫폼 코드는 git 으로, 바이너리는 Drive 로 간다. 새 코드 옆에 옛 바이너리가 있으면 이 op 은 501 이다(일반 잡 길도 같다).
- 덱 표의 Basic 로그인은 허브 길에서 받지 않는다. 까닭과 여는 법은 `docs/02-design/features/deck-odata-1222.design.md` §5 · §8.
- 2026-12-22 결정 둘(받지 못하는 재질 · 풀지 못하는 해석)을 가운데 모델에 두었다 — 재질은 `ExportMaterials.h`(갈래 · 값 · 유리 절점 합치기), 해석 종류는 `Deck::analysis` 와
  대상마다의 `Target::cannot`. 하중은 결정의 글에 없는데 모델로 보아 남겼다(뺄 것은 `*CONTROL_TERMINATION` · `*CONTROL_TIMESTEP` 둘 — 나머지 해석 설정은 이미 못 옮김).
- 끝 시각을 뺀 덱은 starter 가 `*DATABASE_*` 때문에 engine 파일을 짓더라도 `/RUN` 이 없어 engine 이 멈춘다(한 요소 덱으로 봄 — `/RUN` 을 붙이면 돈다).
- ELFORM 5(1 점 ALE)는 고체에도 써서(말뭉치의 TPU 파트) 재질이 폭약 · 빈 곳 · 기체 · 유체일 때만 흐르는 파트로 본다.
- 2026-12-22 큰 표(절점 · 요소 · 세트 멤버) — 내보내기의 가운데 모델에 「적힌 그대로」 읽는 길(`readAsWritten`)을 두었다. 요소를 접고 고치는 자리마다 이 갈래가 비켜 가므로, `readMesh` 에 요소를 빼거나 고치는 줄을 더할 때는 `refused` 로 적거나 `asWritten` 을 본다(시험 `test_mesh_tables.py`).
- 큰 표가 45 초를 넘으면 202 가 아니라 503 + `Retry-After` 다. 202 는 받는 쪽이 `Prefer: respond-async` 를 보냈을 때만 쓸 수 있다(OData 1 부 11.6).
- 한 쪽을 1,000,000 자에서 끊는 까닭은 Microsoft 리더의 응답 상한(1 MiB)이다. 줄 수만으로 끊으면 요소 표에서 리더가 멈춘다(재 봄).

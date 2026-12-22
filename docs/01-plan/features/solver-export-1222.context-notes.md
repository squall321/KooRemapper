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

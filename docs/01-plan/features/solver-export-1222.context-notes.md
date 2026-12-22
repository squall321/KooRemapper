# 솔버 내보내기 — 맥락 노트
- 2026-12-22 결정 — DynaForge 안 새 모듈 · 옮기고 모두 보고(strict 면 안 씀) · OData 는 덱 내용 표 · 메시부터 넷 다.
- 말뭉치 894 덱에 키워드 222 종. 많은 것은 SOLID 498 · SHELL 66 · MASS 71 · 자동 면 접촉 179 · 묶음 접촉 100+ · SPC 세트 176 · 초기 속도 126.
- OpenRadioss 는 우리 `.k` 를 그대로 읽었다(starter · 접촉 셋 · 묶음 · SPC 까지). 도는 법 — `KooSolverContainer/containers/production/openradioss_latest_x86_64_20251107.sif` 에
  `LD_LIBRARY_PATH=/opt/openradioss/src/openradioss/extlib/hm_reader/linux64:…/h3d/lib/linux64` · `RAD_CFG_PATH=/opt/openradioss/src/openradioss/hm_cfg_files` 를 줘야 한다. 입력 이름은 `<이름>_0000.k`.
- CalculiX 는 같은 폴더의 `calculix_2.21_…sif` 안 `ccx`(제 말로는 2.17). Abaqus · ANSYS 본체는 없다.

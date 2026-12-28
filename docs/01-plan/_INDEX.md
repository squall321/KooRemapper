# 계획 목록

`python3 tools/bkit/sync_status.py` 가 계획 문서의 체크 칸을 세어 적습니다. 손으로 고치지 마십시오.

계획 74개 가운데 47개가 끝났습니다. 칸은 1,547개 가운데 1,471개를 채웠습니다.

| 계획 | 단계 | 채운 칸 | 마지막 변경 | 남은 첫 줄 |
|---|---|---|---|---|
| [결함 모두 고치기(12-28) — `iga` 수정 요청 · 미룬 결함 목록](features/fix-all-1228.plan.md) | 진행 | 15 / 19 | 2026-12-28 | T5 용 덱 — 묶음은 지었다(build/iga_check_kit, 저장소에 넣지 않는다). 배포용 바이너리로 다시 낸다 |
| [그다음 바이너리 판 목록(12-26)](features/deferred-defects-1226.plan.md) | 진행 | 79 / 91 | 2026-12-28 | 옆벽이 둥글림 반지름의 반보다 낮으면 옆벽을 윗면에 두고 말하지 않는다(설명서에 적었다) — 같은 findWalls — 높이… |
| [결정 셋(12-27) — 초기 응력의 부호 · 배터리의 받침과 묶기 · dual_offset](features/decisions-1227.plan.md) | 끝 | 16 / 16 | 2026-12-27 |  |
| [눌린 부품의 초기응력을 풀어 낙하 덱으로 — `relaxbundle` · `relaxjudge` · `statetransfe…](features/relax-bundle-1227.plan.md) | 진행 | 9 / 10 | 2026-12-27 | LS-DYNA 로 한 번 풀어 보기 — 첫 상태의 응력 · 이완 동안의 이력 · dynain(사용권이 있는 박스에서) |
| [억지끼움 — 부품 정보와 설치 정보를 모아 pressmap 설정 만들기 (2026-12-27)](features/pressfit-flatpart-1227.plan.md) | 끝 | 9 / 9 | 2026-12-27 |  |
| [자리에 맞춰 누르고 초기응력을 적기 — `pressmap` · `prestressgate` (2026-12-27)](features/press-map-1227.plan.md) | 끝 | 9 / 9 | 2026-12-27 |  |
| [그다음 바이너리 판 목록(12-24)](features/deferred-defects-1224.plan.md) | 진행 | 102 / 108 | 2026-12-27 | (사용자 결정 대기 — deferred-defects-1226 의 34 번. 12-27 판은 [WARN] 만 실제 틈으로 말… |
| [그다음 판(12-27) — 결정이 필요 없는 결함부터](features/next-binary-1227.plan.md) | 진행 | 15 / 16 | 2026-12-26 | postprocess 스모크 — 이 박스의 KooSlurm(5010)이 뜬 뒤 다시 잰다 |
| [다음 판 — 미룬 결함 · codex 가지 · 웹 고도화 (2026-12-26)](features/next-binary-1226.plan.md) | 진행 | 29 / 30 | 2026-12-26 | postprocess 스모크 — 이 박스의 KooSlurm(5010)이 뜬 뒤 다시 잰다 |
| [웹 콘솔 고도화 — 덱과 리포트가 무엇을 말하는지 먼저 보이기(12-26)](features/console-insight-1226.plan.md) | 끝 | 41 / 41 | 2026-12-26 |  |
| [레시피 — 빌드 없이 쌓이는 분석 함수 (2026-10-26)](features/recipes-1026.plan.md) | 끝 | 23 / 23 | 2026-12-26 |  |
| [Plan — Q8 전각도 낙하 준비 3종 (`extract-parts` · `cleanup-nodes` · `info` 보강)](features/q8-drop-prep.plan.md) | 진행 | 54 / 55 | 2026-12-26 | cleanup-nodes — 요청서 분류를 재현: CNRB 참조 71 · 다른 세트 3 · 삭제 가능 118,529. |
| [다음 바이너리 판 거리(12-22 정리)](features/next-binary-1223.plan.md) | 진행 | 47 / 48 | 2026-12-26 | 이월 판정 기억 표(docs/02-design/features/carryover-judgment-memory-1221.des… |
| [메시 그림을 리포트로 — MCP 응답에 래스터 이미지 블록 (2026-11-02)](features/mcp-figure-png-1102.plan.md) | 진행 | 16 / 17 | 2026-12-26 | 게이트웨이로 그림 한 번 — 이미지 블록 + fig_… 줄 · figure_to_report → RA — cae00 에서 사… |
| [DynaForge 미완료 기능 전부 완성(2026-12-03)](features/finish-all-1203.plan.md) | 끝 | 5 / 5 | 2026-12-26 |  |
| [스마트트윈 낙하 파이프라인 — DynaForge 몫 (2026-11-12)](features/dropline-1112.plan.md) | 진행 | 17 / 18 | 2026-12-26 | ④ 예약 · ⑤ 반입 확인 — 보류(11-12): ① 노드 이미지 배포 뒤 호스트 여유 메모리가 켜기 조건(30 GB) 아래… |
| [낙하 트윈 — 세 포지와 포털의 분담·교환 계획 (2026-10-28)](features/drop-twin-1028.plan.md) | 진행 | 37 / 56 | 2026-12-26 | (stcx viz 노드) GPU GL 로 movie 단계만 다시 재기 — 고쳐질 몫은 프레임당 약 10 ms(최대 2배) |
| [DynaForge 콘솔 UX — MCP 없이 다 쓸 수 있게(2026-12-03)](features/console-ux-1203.plan.md) | 끝 | 18 / 18 | 2026-12-26 |  |
| [CAD 개정 따라가기 · 설계 반복 — DynaForge 몫 DF-RL1 ~ 8(2026-12-12 · 설계 조사 초안)](features/cad-revision-loop-1212.plan.md) | 진행 | 34 / 37 | 2026-12-26 | sphere 압축 리포트 peak_element_id — KooD3plotReader 쪽(PK-RL3 와 같은 자리)에 청할… |
| [자동 파이프라인 — DynaForge 원천 + 전각도 낙하 해석(KR-AP1 ~ 4, 2026-11-27)](features/auto-pipeline-1127.plan.md) | 끝 | 5 / 5 | 2026-12-26 |  |
| [codex 가지의 부착 검토를 main 에 들인다 (2026-12-26)](features/codex-carryover-1226.plan.md) | 끝 | 14 / 14 | 2026-12-26 |  |
| [구면 위험도 맵 보강(P2 · S2) — 3D 구 · 보간 채움 · 허용비 · 임계 강조 · 상위 N (2026-10-29)](features/sphere-risk-map-1029.plan.md) | 끝 | 7 / 7 | 2026-12-26 |  |
| [DF 2차 ⑤ — 캠페인 분석(DF-05 · 06 · 08 · 09 · 10 · 11 · 12) 계획](features/df-campaign-analysis-1122.plan.md) | 끝 | 13 / 13 | 2026-12-26 |  |
| [부품 앱과의 덱 왕복 — 계획(12-24)](features/forge-roundtrip-1224.plan.md) | 끝 | 22 / 22 | 2026-12-26 |  |
| [조각을 파트 자리에 넣기 — `place_fragment` (2026-12-24)](features/place-fragment-1224.plan.md) | 끝 | 10 / 10 | 2026-12-25 |  |
| [초기 응력의 전역 성분 · `mode: side` · 열 해석 · 처음 틈 — 다음 판 계획(12-24)](features/battery-side-prestress-1224.plan.md) | 끝 | 12 / 12 | 2026-12-24 |  |
| [`battery` 부풂 온도 올리기 — 12-24 둘째 판 계획](features/battery-swell-ramp-1224.plan.md) | 끝 | 13 / 13 | 2026-12-24 |  |
| [`battery` 의 `phase: 2` 를 온도로 부풀리기 — 다음 판 계획(12-24)](features/battery-phase2-swell-1224.plan.md) | 끝 | 12 / 12 | 2026-12-24 |  |
| [솔버 내보내기 — LS-DYNA 덱을 Abaqus · ANSYS · Gmsh · OpenRadioss 로(2026-12-22)](features/solver-export-1222.plan.md) | 진행 | 13 / 20 | 2026-12-24 | ANSYS 의 181 · 057 — 카드에 없는 E · 푸아송비를 곡선과 KM 에서 셈해 넣을지 |
| [작업 프로그램을 세션 폴더에 가두기 — 긴급 판 계획 (2026-12-22)](features/confine-1222.plan.md) | 끝 | 12 / 12 | 2026-12-23 |  |
| [다음 바이너리 판(2026-12-19) — K23 · U4 · 펼치지 않은 인클루드 *NODE (+ DF-RL C++ 몫)](features/next-binary-1219.plan.md) | 끝 | 10 / 10 | 2026-12-22 |  |
| [StepForge 이월 계획 적용 `apply_carryover_plan` — 계획 (2026-11-07)](features/stepforge-carryover-apply.plan.md) | 끝 | 13 / 13 | 2026-12-05 |  |
| [코어와 잇기 — DynaForge 몫 SRC-08 ~ 11 (2026-11-10)](features/corelink-src08-11.plan.md) | 끝 | 23 / 23 | 2026-12-03 |  |
| [해석 어휘(cae_*) 채택 · 캠페인 수준 적재 · 질의 (2026-10-31)](features/cae-ontology-1031.plan.md) | 끝 | 9 / 9 | 2026-12-03 |  |
| [SP 받는 쪽 — 키트 2026-10-21 규격 전부 (2026-10-30)](features/sp-receive-1030.plan.md) | 진행 | 12 / 13 | 2026-12-03 | 실제 허브에서 한 번 받기(지시서 완료 조건 6) — 주소 · core:read 토큰이 생기면(사람 몫) |
| [캠페인 설정 한 번에 · 앱 입구 get_guide · section YAML 따옴표(2026-12-02)](features/mcp-guide-1202.plan.md) | 끝 | 6 / 6 | 2026-12-02 |  |
| [같은 그룹 보기 · K파일 3D 뷰어 · 두 과제 단면 비교(2026-12-02)](features/group-view-1202.plan.md) | 끝 | 13 / 13 | 2026-12-02 |  |
| [같은 그룹 공유 — 남이 올린 파일을 같은 그룹 사람이 받는다(2026-12-01)](features/group-share-1201.plan.md) | 끝 | 6 / 6 | 2026-12-01 |  |
| [SP 코어 키트 2026-11-28 받기 — KooRemapper(DynaForge) 받는 쪽](features/sp-kit-1128.plan.md) | 끝 | 6 / 6 | 2026-11-30 |  |
| [포털 요청 1125 — KooRemapper 몫 (2026-11-25)](features/hwax-request-1125.plan.md) | 진행 | 13 / 15 | 2026-11-27 | 5 KR-12 — DP-13 답 뒤 |
| [MCP 현대화 1127 — DynaForge MCP 서버(stateless · 공통 계약 C1 ~ C9 · SDK 2.x)](features/mcp-modernize-1127.plan.md) | 진행 | 8 / 9 | 2026-11-27 | 7 올림(87 회차) · Drive · 71 · 87 알림 · cae00 점검 문서 절 |
| [낙하 파이프라인 ⑥ — 귀환 매니페스트의 이미지 출처 받기 (2026-11-24)](features/dropline-images-1124.plan.md) | 끝 | 9 / 9 | 2026-11-25 |  |
| [미룬 결함 3차 — 열린 줄 스물을 여러 판에 나눠 고친다 (2026-11-21)](features/deferred-defects-round3-1121.plan.md) | 끝 | 45 / 45 | 2026-11-23 |  |
| [안전띠 N3 · N4 칸 · 보조 요소 걷기 결함 — 고치기 (2026-11-07)](features/seatbelt-aux-walkers-1107.plan.md) | 끝 | 28 / 28 | 2026-11-22 |  |
| [DynaForge 개발 요청서 v1.0(11-17) — 확인 · 1차 범위](features/df-request-1117.plan.md) | 끝 | 18 / 18 | 2026-11-22 |  |
| [DF 2차 ⑥ — 핫스팟 묶음(DF-07) · 덱 세션 관리 나머지(DF-15) 계획](features/df-hotspot-session-1122.plan.md) | 끝 | 9 / 9 | 2026-11-22 |  |
| [DF 2차 ④ — 보고서용 묶음 출력(DF-13) 계획](features/df-report-bundles-1122.plan.md) | 끝 | 10 / 10 | 2026-11-22 |  |
| [DF 2차 ③ — 추출 완전성 표시 · d3plot 삭제 관문(DF-04) 계획](features/df-extraction-clearance-1122.plan.md) | 끝 | 10 / 10 | 2026-11-22 |  |
| [DF 2차 ② — 런 출처 · 유효성(DF-02 · DF-03) · 동시 올리기의 DB 연결 계획](features/df-provenance-health-1122.plan.md) | 끝 | 15 / 15 | 2026-11-22 |  |
| [미룬 결함 2차 — 사용자 결정 넷을 짓고 main · Drive 까지 올린다 (2026-11-20)](features/deferred-defects-round2-1120.plan.md) | 끝 | 34 / 34 | 2026-11-21 |  |
| [DF 2차 ① — 캠페인 일괄 적재 · 중복 막기(DF-01) 계획](features/df-campaign-intake-1120.plan.md) | 끝 | 19 / 19 | 2026-11-21 |  |
| [미뤄 둔 결함 둘 — unfold 가 요소를 말없이 잃는다 · extract-parts 가 `LONG=Y` 덱을 못 읽는다 …](features/deferred-defects-1120.plan.md) | 끝 | 14 / 14 | 2026-11-21 |  |
| [StandardPlatform 을 받아 DynaForge 를 보강하는 계획 — 과제 정보 수신 · 온톨로지 · 개정](features/ontology-graft.plan.md) | 진행 | 79 / 81 | 2026-11-15 | S1-6 실제 허브에서 한 번 받기(§7 ② 뒤) — 관문이 초록인 것과 도는 것은 다르다 |
| [SP 받는 쪽 — 키트 2026-11-03 판(선 반영 · 관계의 뜻) 맞추기 (2026-11-03)](features/sp-receive-1103.plan.md) | 진행 | 6 / 7 | 2026-11-03 | 실제 허브에서 한 번 받기(완료 조건 6) — 주소 · core:read 토큰이 생기면(사람 몫, 10-30 과 같은 줄) |
| [브라우저 변형 뷰어 1단계 — 형상 · 가중치 (2026-10-30)](features/deform-viewer-1030.plan.md) | 끝 | 8 / 8 | 2026-10-30 |  |
| [후처리 예약 연산(7-1) — KooSlurm 귀환 매니페스트를 기다려 리포트를 예약자 명의로 반입 (2026-10-28)](features/postprocess-reservation-1028.plan.md) | 진행 | 24 / 26 | 2026-10-29 | 운영에서 첫 실제 잡으로 끝까지 재기 — KooSlurm 운영 적용(icn401, 사용자) · 운영 DynaForge 의 K… |
| [반입 블록 분리 — sphere 리포트 상세 질의가 원본을 다시 읽지 않게 (2026-10-28)](features/report-block-split-1028.plan.md) | 끝 | 5 / 5 | 2026-10-28 |  |
| [SceneForge 창립 계획 — 옮겼다](features/sceneforge-1028.plan.md) | 계획 | 0 / 0 | 2026-10-28 |  |
| [HWAX cae00 수정 요청 — 높음 + KR-09 · KR-17 (2026-10-27)](features/hwax-request-1027.plan.md) | 끝 | 16 / 16 | 2026-10-27 |  |
| [할 수 있는 것 전부 — 다음 할 일 19건 중 (2026-10-24)](features/next-1024.plan.md) | 진행 | 13 / 14 | 2026-10-24 | A-4 5B — ⚠ 멈췄다(earlyoom 이 다른 프로세스를 끊었다 · 런 1 · 2 만 끝남) — 이 박스에서는 안 돌린… |
| [결정 목록 권장안 진행 (2026-10-23 저녁)](features/decisions-1023b.plan.md) | 진행 | 17 / 19 | 2026-10-24 | 10각도 새 판 리포트 → 플랫폼 반입 · 잰다 — 보류: 런마다 4,952 상태 · 약 35 GB 가 드는데 지금 쓸 수 … |
| [컨택 그래프 · 전각도 핫스팟 · 세트 합치기 — 1·2·3 (2026-10-23)](features/contact-hotspot-1023.plan.md) | 진행 | 28 / 29 | 2026-10-24 | 계산노드(deploy_apptainers.sh --image) · 노드에서 sha · SmartTwinMCP 에 알림 — n… |
| [contact 카드 결함 전부 고치기 + map 직렬 전처리 (2026-10-23 밤)](features/contact-cards-1023.plan.md) | 진행 | 26 / 27 | 2026-10-24 | 계산 노드 node001 · node002 — VM 이 꺼져 있다(10-19 부터). 켜는 것 · 깔기(deploy_appt… |
| [실행기(launcher) 설정 — job 을 다른 노드에서 (2026-10-23)](features/job-launcher.plan.md) | 진행 | 27 / 28 | 2026-10-23 | Q2 NFS 판정 — HWAXProd 측정(H5) 대기 |
| [한계 여섯 — 작은 셋 · 큰 셋 (2026-10-17)](features/limits-1017.plan.md) | 끝 | 10 / 10 | 2026-10-17 |  |
| [계획 — 인클루드 닫힘을 읽어 번호를 모은다 (`IdAllocator` 첫 채택 + 주 덱 `--strict`)](features/include-closure-ids.plan.md) | 끝 | 41 / 41 | 2026-10-17 |  |
| [10-16 라운드 마무리 — 완료 보고서 · 관련 문서 · MCP 설명 점검](features/closeout-1016.plan.md) | 끝 | 22 / 22 | 2026-10-17 |  |
| [`rebind_entities_after_remesh` v1 — 덧붙인 블록의 절점을 좌표로 새 덱 번호에 다시 묶는다](features/rebind-after-remesh.plan.md) | 끝 | 6 / 6 | 2026-10-16 |  |
| [modelmeta — 2차 솔리드 파트의 틀린 기하 값을 `null + reason` 으로](features/modelmeta-second-order-null.plan.md) | 끝 | 8 / 8 | 2026-10-16 |  |
| [없는 절점을 가리키는 카드 — `info --strict` 가 잡고, meshfix 가 만들지 않는다](features/dangling-node-refs.plan.md) | 끝 | 8 / 8 | 2026-10-16 |  |
| [계획 — StepForge 조각을 기존 덱에 넣는다 (`cad_solid_merge_to_deck`, 우리 몫)](features/fragment-insert.plan.md) | 끝 | 10 / 10 | 2026-10-16 |  |
| [설계 — stcx 전각도 낙하를 SmartTwinMCP(:5013)로](features/stcx-smarttwin.plan.md) | 진행 | 49 / 52 | 2026-10-15 | I-3 확인 사항을 요청자에게 아래 4건 (답을 기다린다) |
| [Plan — 리포트에 있는데 플랫폼이 버리는 것을 전부 살린다](features/report-blocks.plan.md) | 끝 | 30 / 30 | 2026-10-13 |  |
| [Plan — K파일 메타 강화 파이프라인 (k-enrichment)](features/k-enrichment.plan.md) | 계획 | 0 / 0 | 2026-07-31 |  |

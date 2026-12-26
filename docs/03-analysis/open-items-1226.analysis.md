# 계획 문서의 빈 칸 대조 (2026-12-26)

계획 · 체크리스트의 빈 칸 가운데 `deferred-defects-1224`(미룬 결함 목록)를 뺀 86개를 저장소 · 커밋 · 시험 · 다른 리포의 문서와 하나씩 견주었다. 끝난 일인데 칸이 비어
있으면 현황을 세는 쪽(`tools/bkit/sync_status.py`)이 진행률을 낮게 말한다.

| 판정 | 수 | 처리 |
|---|---|---|
| 끝남 | 35 | 칸을 닫았다 |
| 일부 | 4 | 그대로 둔다. 남은 것은 아래에 |
| 안 끝남 | 9 | 그대로 둔다 |
| 바깥 | 38 | 이 리포에서 끝낼 수 없다(운영 노드 · 다른 리포 · 라이선스 · 사용자 결정) |

줄 번호는 대조한 때의 것이다. 다른 팀과 주고받은 일(`cad-revision-loop-1212` 23 ~ 27)은 시험이 아니라 맥락 노트와 그쪽 문서로 판정했다.

## 일부

| 문서 · 줄 | 할 일 | 근거 |
|---|---|---|
| cad-revision-loop-1212 체크리스트 35 | 새 파트 접촉·재질·섹션·연결(K3) | 접촉 지음(new-part-contacts · f445292e) · 초기 속도도 지음(034b1666, test_new_part_velocity 통과). 남음: 연결(점용접·CNRB·볼트·강체 묶음) · 강체 벽 · 감쇠 |
| drop-twin-1028 체크리스트 73 | 브라우저 변형 뷰어 | 1단계 지음(aa63e2a attach_cad · d37fcbb 형상 보기, HEAD 조상). 남음: S1 프레임 변형 · 자세 · 응력 색 · 배율 · 붙이는 주체 |
| mcp-modernize-1127 체크리스트 16 | 올림·Drive·71/87 알림·cae00 절 | Drive·cae00 §1-18 끝(99ea73c8). 남음: 87 알림(71 세션이 전하기로 했다 — 닿았는지는 확인하지 못했다) |
| q8-drop-prep 계획 156 | cleanup-nodes 요청서 수치 재현 | 분류 규칙·SET_NODE 정리는 tools/regress/test_cleanup_nodes.py A-4·A-7·B-3·B-6 통과. 남음: 71·3·118,529 재현(2.32GB 실덱 필요 — 바깥, q8 checklist B-6 「실제 덱 미검증」) |

## 안 끝남

| 문서 · 줄 | 할 일 | 근거 |
|---|---|---|
| cad-revision-loop-1212 체크리스트 36 | 판정 기억 표 | 설계만 있음(carryover-judgment-memory-1221.design.md) |
| drop-twin-1028 체크리스트 51 | S1 manifest·검증 게이트 | backend·mcp·frontend·src 에 s1.json·vm_max_surface·max_elem_on_surface grep 0건. reports/services.py:1568-1570 은 「manifest 없이」 경고만. 추출기 쪽 물음 둘의 답은 확인 못 함 |
| drop-twin-1028 체크리스트 53 | manifest 표(run_id·자세·sha256) | 우리 쪽에 S1 manifest 표·코드 없음(first_contact_s grep 0건). 값 셈은 추출기 /posture |
| drop-twin-1028 체크리스트 54 | 검증 게이트(표면 일치·내부면 ≤) | 게이트 코드 없음(위 grep 0건) |
| drop-twin-1028 체크리스트 92 | 스트리밍·S4 대리모델 | 선택 단계(P5). 지은 것 없음 |
| next-binary-1223 계획 39 | 이월 판정 기억 표 | 설계만 있다. 정할 것 넷이 사용자 결정이다 |
| solver-export-1222 체크리스트 10 | 감쇠·동적 이완·INITIAL_STRESS | 직접 내보냄(abaqus·ansys, rc 3): DAMPING_GLOBAL·DYNAMIC_RELAXATION·INITIAL_STRESS_SOLID 모두 dropped |
| solver-export-1222 체크리스트 12 | 벽·이산·관절·용접·ANSYS 전체접촉 | 직접 내보냄(abaqus·ansys, rc 3): RIGIDWALL·JOINT·SPOTWELD dropped · ansys.inc:10 이산 Dropped · ExportContact.cpp:383 ANSYS 전체 접촉 거절(1차 사용자 결정) |
| solver-export-1222 체크리스트 15 | CONTROL_TIMESTEP·BULK_VISCOSITY | 직접 내보냄(abaqus·ansys, rc 3): 둘 다 dropped(Abaqus·ANSYS). openradioss 만 TIMESTEP 칸 표가 있음 |

## 바깥

| 문서 · 줄 | 할 일 | 근거 |
|---|---|---|
| cad-revision-loop-1212 체크리스트 26 | sphere peak_element_id 청할지 확인 | 사용자 확인 거리. 청했다는 기록 못 찾음(reports/services.py:1311 은 있으면 읽기만) |
| contact-cards-1023 체크리스트 45 | 계산 노드 node001·002 깔기 | VM 꺼짐 · 켜기는 사용자 결정(클러스터) |
| contact-hotspot-1023 체크리스트 42 | 계산노드 배포·sha·알림 | 같음 — node001·002 VM 꺼짐 |
| decisions-1023b 체크리스트 25 | 10각도 새 판 리포트 반입·측정 | 사용자 결정 보류. 다각도 새 판은 아직 재지 않았다 |
| decisions-1023b 체크리스트 26 | 100각도 | 25 에 딸림 |
| drop-twin-1028 체크리스트 26 | stcx GPU GL movie 재측정 | stcx viz 노드 필요 |
| drop-twin-1028 체크리스트 33 | viz 노드 확인(CUDA·렌더 시간) | stcx 노드 필요 |
| drop-twin-1028 체크리스트 36 | 렌더용 삼각화 결정 | SceneForge 담당 결정 |
| drop-twin-1028 체크리스트 39 | cae00 마운트 확인 | cae00 에서 사람이 |
| drop-twin-1028 체크리스트 47 | 운영 첫 실제 잡 끝까지 | icn401 KooSlurm 적용 · 운영 설정 |
| drop-twin-1028 체크리스트 48 | 운영 KooSlurm SSO 켜기 영향 | 운영 설정·사용자 결정 |
| drop-twin-1028 체크리스트 52 | S1 추출 단계(후처리 잡) | KooD3plotReader 추출기 · pyKooCAE 운영 이미지·--s1-opts |
| drop-twin-1028 체크리스트 65 | SceneForge 제어면·glb→USD·빈 렌더 | 다른 리포. 참고 — SceneForge 3f9b148(제어면)·7eef65f(렌더 잡) 10-30 있음, USD 여부는 안 봄 |
| drop-twin-1028 체크리스트 67 | C-1 경로·C-13·절차 S1 단계 | 포털 몫 |
| drop-twin-1028 체크리스트 77 | USD 장면·외관·템플릿·mp4 | SceneForge 몫 |
| drop-twin-1028 체크리스트 84 | 렌더 붙이기 명의 | 사용자 결정(포털 P3 때) |
| drop-twin-1028 체크리스트 85 | 포털 SceneForge 등록·SSO·배포 | 포털 몫 |
| drop-twin-1028 체크리스트 88 | 카메라 교정·동기·파손 표현 | SceneForge 몫 |
| drop-twin-1028 체크리스트 89 | C-12 시험 자료 길·fps | 포털·시험실 |
| dropline-1112 체크리스트 27 | ④예약·⑤반입 확인 보류 | 사용자 결정으로 멈춤(여유 메모리 조건 · node001) |
| hwax-request-1125 체크리스트 16 | KR-12 | DP-13(Datahub) 답 대기 |
| hwax-request-1125 체크리스트 18 | KR-19 결과 회수 | 운영 첫 stcx 제출 뒤(finish-all 맥락 4줄) |
| job-launcher 체크리스트 39 | Q2 NFS 판정 | HWAXProd 측정(H5) 대기 |
| mcp-figure-png-1102 체크리스트 26 | 게이트웨이로 그림 한 번 | cae00 에서 사람 확인으로 옮김 |
| next-1024 체크리스트 13 | A-4 5B 실행 | earlyoom 으로 멈춤 · 이 박스에서 안 돌림(사용자 결정) |
| ontology-graft 체크리스트 79 | S1-6 실제 허브에서 받기 | 허브 주소·토큰 필요 |
| ontology-graft 체크리스트 147 | S4-3 붙은 수 실측 보고 | 운영 리포트 필요(이 박스 0건) |
| postprocess-reservation-1028 계획 48 | 운영 첫 실제 잡 끝까지 | icn401 · 운영 설정 · 포털 PAT |
| postprocess-reservation-1028 계획 70 | 운영 KooSlurm 반영·비밀·uid | 운영 작업·사용자 확인 |
| solver-export-1222 체크리스트 6 | ANSYS 181·057 의 E·PR 셈해 넣을지 | 사용자 답 대기 |
| solver-export-1222 체크리스트 8 | Abaqus·ANSYS 본체로 읽기 | 상용 솔버 필요 |
| solver-export-1222 체크리스트 13 | 묶임 거리를 LS-DYNA 실행과 견주기 | LS-DYNA 실행(라이선스) 필요 |
| solver-export-1222 체크리스트 19 | ANSYS·Abaqus 결과 받아 고치기 | 8 줄 결과가 있어야 |
| sp-receive-1030 계획 75 | 실제 허브에서 한 번 받기 | 주소·core:read 토큰(사람 몫) |
| sp-receive-1103 계획 29 | 실제 허브에서 한 번 받기 | 같음 |
| stcx-smarttwin 체크리스트 86 | I-3 확인 4건 요청자 답 | 요청자 답 대기 |
| stcx-smarttwin 체크리스트 139 | get_job_details 호출 뗄지 | ★C 운영 반영 확인 뒤 결정 |
| stcx-smarttwin 체크리스트 140 | 라이브 제출 | 실제 stcx 제출·PAT 필요. 돌렸다는 기록 못 찾음 |

## 끝남

| 문서 · 줄 | 할 일 | 근거 |
|---|---|---|
| auto-pipeline-1127 체크리스트 13 | 87 회차 main·Drive·착지 값 | docs/requests/hwax-portal-cae00-checks-2026-10-30.md §1-18(99ea73c8) — dist-20261130-124051Z · 코드 40b6ccc(0027·0028 파일 있음) · 이관 · 설정 KOORM_AUTO_* 셋. 87 에 보낸 알림 자체는 저장소에 기록 없음 |
| cad-revision-loop-1212 체크리스트 23 | 답 초안을 포털에 회신(바로잡음 다섯) | 맥락 노트:53(8ebc61a9) 「회신을 그대로 받아 v0.2」 · HWAXPortal docs/cad-revision-loop/contract.md:43,516 에 DynaForge 제안 반영 |
| cad-revision-loop-1212 체크리스트 24 | pykoocae-53 평가 주인·덱 변수 정본 | 맥락 노트:54(8ebc61a9) 합의 확정 · pyKooCAE docs/design_study_20261212/PLAN.md:43 「평가 주인 — KCR」 · deck_variants 458a459e |
| cad-revision-loop-1212 체크리스트 25 | stepforge-d4 role·기저·plan_key | 맥락 노트:56-57 · HWAXPortal contract.md:99,516 — role 17+unknown · plan_key 확정. 계획 판은 2 그대로(맥락 12-23)라 판 3 조건은 안 생김 |
| cad-revision-loop-1212 체크리스트 27 | 포털 계약 v1 뒤 꼴 다시 대 보기 | 맥락 노트:57(v1 대조) · :67 12-15 v1.7 대조(8ebc61a9) |
| console-ux-1203 체크리스트 23 | 적대 검토·대응표 빈칸 0·시험·올림 | 7a 검토 5ead2b01 · ui_coverage.json 에 "planned" 칸 0 · 7d --release 초록 기록 · 올림 cae00 §1-25(f966868e, dist-20261214-115835Z) |
| console-ux-1203 체크리스트 43 | 7c-2 한 판으로 올림 | f966868e §1-25(콘솔 UX 포함) · 코드 16cf0538 |
| drop-twin-1028 체크리스트 43 | postprocess 연산·args_schema·rc3 경고 | catalog.get_operation("postprocess") True · args_json_schema 칸 12(venv 로 돌림) · worker/postprocess_return.py:199-207 rc 3 경고 · test_postprocess_return.py · 4ff9a79/e62f601 |
| dropline-1112 체크리스트 33 | dist·재기동·스모크·포털 끝 알림 | 0d7ce64 는 8b49d2a 의 조상 · corelink-src08-11.plan.md:165,1145-1151 — dist-20261115-093042Z · 끝 알림 10:09 · health 8b49d2a |
| dropline-1112 체크리스트 36 | main push·Drive 멈춤(판 고정) | 해제됨 — hwax-request-1125.checklist 7b 「동결 해제 뒤 main 6a90a41 · dist-20261125-161932Z」 · 99eba022 |
| finish-all-1203 체크리스트 16 | 합치기·회귀·빌드·스모크·올림·알림 | f966868e §1-25(§1-23 은 긴급 판이 씀) — dist-20261214-115835Z · 코드 16cf053 · 바이너리 448b2dbc |
| mcp-figure-png-1102 체크리스트 30 | 운영 Drive 게시(사용자 승인) | a7904f7·4be66a5·84715c6 모두 40b6ccc 의 조상 · 40b6ccc = dist-20261130-124051Z(새 mcp.sif, §1-18). 운영 확인은 26 줄 |
| next-binary-1223 계획 13 | refine 뒤 겉면 셸 떨어짐 | 커밋 6f640dfff · `test_refine_split_shapes` |
| next-binary-1223 계획 22 | 이완 카드 지울 때 경고 | `src/commands/dr_curves.cpp` 의 경고 |
| next-binary-1223 계획 23 | SIDR 2 곡선 남음 경고 | `src/commands/dr_curves.cpp` 의 경고 |
| next-binary-1223 계획 24 | 인클루드 안 이완 카드 | `src/commands/dr_curves.cpp` 가 인클루드도 본다 |
| next-binary-1223 계획 25 | assemble DR 의 IDRFLG | `ModelAssembler.cpp` 가 IDRFLG 를 적는다 |
| next-binary-1223 계획 29 | 단독 op target_pid·pid 별칭 | 직접 돌림: implicit·modal·explicit·strip·meshfix·load 에 target_pid, warpage·wrap·refine 에 pid → 모두 rc 1 과 안내 · b1d9c5ba · tools/regress/test_pid_selection 통과 |
| next-binary-1223 계획 30 | map --target-pids x | 돌려서 확인 — 「수로 읽지 못했다」 |
| next-binary-1223 계획 31 | load select: tied 상대 면 하중 | 4dde2aaa(사용자 결정: 제 파트만) · tools/regress/test_load_tied_select 통과 |
| next-binary-1223 계획 32 | replace 10절점 사면체 안내 | a1ad002b 「까닭과 고칠 단계」 · tools/regress/test_replace_second_order 통과 |
| next-binary-1223 계획 36 | refine 쐐기·피라미드 | 커밋 6f640dfff · `test_refine_split_shapes` |
| next-binary-1223 계획 37 | KFileReader 임시 파일 0644 | include/util/TempDeck.h(0600·O_EXCL·pid) · KFileReader.cpp:190 · cbfb6f21 · tools/regress/test_temp_decks 통과 |
| next-binary-1223 계획 38 | ITYP0·matdb 제목·*END·초속·굽은셸 | 73570b75 · 2f9f64ba · 3ac94791 · 034b1666 · 91c064e6 — test_node_line_cards·matdb_match_exact·matdb_part_variants·strict_gate·new_part_velocity·modelmeta_shell_thickness 통과 |
| next-binary-1223 계획 40 | Guide 의 map 쓰는 법 옛 꼴 | 93d607d4 · docs/KooRemapper_Guide.txt 7절 = 인자 셋·--target-pids·YAML |
| q8-drop-prep 계획 148 | SOLID 8칸 ID 8자리 미정의 0 | tools/regress/test_cleanup_nodes.py C-1·C-2 · tools/regress/test_extract_parts.py I-1·I-2 — 둘 다 지금 통과 |
| q8-drop-prep 계획 151 | *NODE·10칸 되읽어 값 보존 | tools/regress/test_extract_parts.py D-6 · cleanup B-9/B-10 통과 · 직접 추출: 산출 줄이 모두 입력 줄과 글자 같음 |
| q8-drop-prep 계획 153 | CRLF 보존(LF 단독 0) | tools/regress/test_cleanup_nodes.py D-2 · tools/regress/test_extract_parts.py G-2 통과 |
| q8-drop-prep 계획 154 | SECTION_TITLE 섹션 수 대조 | 직접 추출(SECTION_SOLID_TITLE 둘, 파트 2 선택) → 섹션 8 블록만 남고 참조 secid 8 · op 되읽기 미정의 0 |
| q8-drop-prep 계획 155 | SET_PART_LIST 멤버 수 대조 | tools/regress/test_extract_parts.py F-2 통과 |
| q8-drop-prep 계획 158 | cleanup bbox 전후 리포트·콘솔 | tools/regress/test_cleanup_nodes.py A-8·A-9 · 직접 돌림: 콘솔에 bbox before [..50..] / after [..4..] |
| q8-drop-prep 계획 159 | renumber:false ID 바이트 동일 | tools/regress/test_extract_parts.py A-9 · 직접 추출: 산출의 비주석 줄이 모두 입력 줄과 동일 |
| q8-drop-prep 계획 160 | info 두 bbox·고아 수·WARN | tools/regress/test_orphan_bbox.py A-5~A-7 통과 |
| q8-drop-prep 계획 161 | 기존 44 op 덱 바이트 불변 | q8 checklist A-7 「게시본 대비 44 op 0건」·B-7·C-8 실측 기록(794d5ed 판). 지금 다시 재지는 않음 |
| recipes-1026 체크리스트 39 | Drive 게시(레시피 SIF) | docs/04-report/hwax-request-1027.report.md:35-38 · dist-20261027-220420Z(api.sif numpy 포함). prod 반영 확인은 바깥 |

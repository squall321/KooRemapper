# DynaForge 미완료 기능 전부 완성(2026-12-03)

체크리스트 `finish-all-1203.checklist.md` · 맥락 `finish-all-1203.context-notes.md`. 사용자 「dynaforge에서 아직 미완료인 기능들도 전부
완성하도록 하자. 미리 다 완성해뒀으면 좋겠어」(12-03) · StepForge 가 전한 같은 뜻(cae00 이 이번 판을 받기 전에 두 리포 다 미리 개발).

## 0. 전수 목록(12-03 조사 — 계획 · 맥락 · 요청서 · 보고서 · 메모리 · 코드 표지)
- 바로 지을 것 18(B1 ~ B18) · 결정 거리 22(D1 ~ D22, D4 는 12-03 결정 「카드 없이」) · 바깥에 묶인 것 15(E1 ~ E15) · 낡은 것 아홉 · 뒤 판에서
  끝난 줄 여럿. 표는 맥락 노트 §1.

## 1. 나눔(서브에이전트 · 작업 트리마다 가지)
| 갈래 | 가지 | 맡는 것 |
|---|---|---|
| α | `feat-mcp-1203` | B1 R1 바뀐 것 목록(REST + MCP) · B4 캠페인 목록 · 하나 · 고침 · 지우기(REST + MCP) |
| β | `fix-small-1203` | B3 콘솔 다리 확정 · 지우기 화면 · B5 감독자 MCP 바인드 · B6 DataHub SIM 번호 · B8 F-09 이메일 노출 · B13 CAE 어휘 0.6 |
| γ | `cpp-1203` | B9 meshfix gmsh 시간 · 로그 상한 · B10 assemble subtract_existing · B11 배터리 no_impactor 빈 PART · B12 JSON BOM |
| δ | 다음 물결 | B15 코어 연결 모서리 사례 · B16 map 속도 · B17 휨 예응력 두께 방향 · B18 TetGen 경계 — α ~ γ 뒤(메모리 · 충돌) |
| 결정 뒤 | — | B2 C8 정직한 한도 · B7 비밀번호 바꾼 뒤 옛 토큰 · B14 후처리 project 검사 · D 항목 |

C++ 갈래(γ · δ 일부 · `section-yaml`)는 다음 바이너리 판에 함께 싣는다. 파이썬 갈래는 검토 · 회귀 뒤 파이썬 판으로 먼저 올릴 수 있다.

## 2. 규칙
- 서브에이전트가 지은 것은 내가 적대적으로 확인한 뒤 main(메모리 규칙). 시험은 scratch DB(공용 실행기 `pt_wt.py`) — dev DB 를 쓰지 않는다.
- 이 박스 메모리 — 동시에 셋까지 · C++ 빌드 -j4.

## 3. 올리기 차례(12-04 — 미완료 전부 + 콘솔 UX 한 판)
합칠 것은 둘 — `console-ux-1203`(main · 파이썬 갈래 전부 · 콘솔 U1 ~ U5)과 `cpp-int-1203`(main · C++ 갈래 전부 · `cpp-tet-1204` 를 합친 뒤).
12-04 시험 합치기 — 글자 충돌 0, 양쪽이 같이 고친 파일은 catalog_data.json 하나(콘솔 쪽은 B14 설명 한 줄).
1. 앞서 — 갈래 검토 끝(파이썬 고침 · 콘솔 · C++ 재검토) · 결정 기록 · SP 최신(키트 · coreapi) · StepForge 같은 SP 커밋.
2. 합치기 — `integrate-1204` 작업 트리(main 에서): console-ux → cpp-int. 백엔드 전체(새 바이너리 · scratch DB) · C++ 전체 회귀 ·
   `console-gate.sh --release`(planned 0 · 일회 DB · 알림 엄격) · MCP 계약(주 체크아웃 venv) · SP 시험장 · 카탈로그 대조.
3. 호환 빌드 — builder.sif 세 단계 -j8(헤더가 바뀌었다) · **TetGen 켬**(δ6b) · glibc 최댓값 ≤ 2.35(SmartTwinPreprocessor 상한) ·
   build/linux/bin · platform/backend/bin 에 설치 · build-cli.sh(cli.sif).
4. pyKooCAE — 굽는 중이 아닌지 묻고 `scripts/stage-to-appt313.sh --check` → 스테이징 → 굽기는 그쪽에 알린다(계산노드 SIF 는 그쪽 몫).
5. dev — 잡 확인(도는 잡 없음) → 워커 멈춤(받기 포함 — 13절) → backup-db.sh → migrate.sh(0030 ~ 0034) → build-frontend.sh(pnpm install — CodeMirror 6 새 의존) →
   API · 워커 재기동 → MCP stop → 목록에서 빠짐 확인 → `platform/infra/scripts/start.sh`(도구 135 + U5).
6. 스모크 — 여섯(도구 수 · 29 · 64 · 59 · 26 · 19) · allops(새 바이너리로 플랫폼 전 op) · 살아 있는 API(바뀐 것 목록 · 캠페인 · op 검사 ·
   계약 /me/tokens) · 콘솔 화면 Playwright(다섯 업무 · 캠페인 · op 편집기).
7. main — integrate 를 main 으로(SSH push) · 주 체크아웃 main 갱신.
8. Drive — `KOORM_DRIVE_RETAIN=4 bash platform/infra/scripts/dist-to-drive.sh` · BUILD_INFO · SHA256SUMS 를 앞 판과 견줌.
9. cae00 문서 §1-24(판 · 받기 · 마이그레이션 넷 · 새 설정 다섯 · 바뀐 것 · 확인 표 · 되돌릴 판) → main. §1-23 은 12-04 긴급 판(원본 리포트
   보기 iframe sandbox — main 2c8f7302 · 문서 8daa2e9e · Drive dist-20261204-230529Z)이 썼다. 합치기(2)에서 main 을 함께 합친다 — 그 iframe
   줄은 콘솔 갈래의 고침(모든 리포트 HTML 자리에 sandbox)과 만난다(콘솔 쪽을 따른다).
10. 알림 — 포털 71(B2 꼴 · D3 · D6 · R1 캐시 금지 · external.task_links · 낸 사람 읽기 · offset 422 · 콘솔) · StepForge(D15 rc · D11 ·
    D17 로 forms · mix · skip 덱 수가 바뀜 · `- \tx` · 제어 문자) · KooD3plotReader(0.6 바이트 그대로 · failure_mode) · AIDH(D19 사본) ·
    pyKooCAE(새 바이너리 · 쓰는 YAML 규칙) · SmartTwinMCP(새 바이너리).

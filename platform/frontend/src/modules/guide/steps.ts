// 대표 업무의 MCP 도구 차례를 콘솔 화면의 길로 — 도구 하나 → 어디서 무엇을 누르나 · 갈 화면. 표에 없는 도구는 「화면 연결 없음」 으로 드러난다
export interface ConsoleStep {
  /** 무엇을 하나(한 줄) */
  what: string
  /** 어디서(화면 · 칸 · 단추) */
  where: string
  to: string
  /** 아직 화면이 없거나 일부만 — 다음 판에서 채운다 */
  pending?: string
}

const SESSION = '/sessions'
export const STEP_MAP: Record<string, ConsoleStep> = {
  list_sessions: { what: '세션 고르기', where: '세션 목록 — 이름으로 찾기 · 내 세션/공유받은 세션', to: SESSION },
  create_session: { what: '세션 만들기', where: '세션 목록의 「새 세션」 — 이름 · 설명 · 공개 범위', to: `${SESSION}?new=1` },
  get_session: { what: '세션 열기', where: '세션 화면 — 「개요」 에서 먼저 볼 것을 보고 「파일」 · 「실행」 · 「비교」 · 「과제 · 개정」 · 「리포트」 로 갑니다', to: SESSION },
  upload_kfile: { what: '덱(K파일) 올리기', where: '세션 화면 「파일」 의 「업로드」(인클루드가 하위 폴더면 「폴더」). 빈 세션이면 「개요」 에 끌어 놓아도 됩니다', to: SESSION },
  deck_upload_instructions: { what: '파일 여럿 · 큰 덱 올리기', where: '세션 화면 「파일」 의 「폴더」(하위 경로를 살립니다) · 파일 여럿을 끌어 놓기. 큰 덱은 진행 막대가 뜹니다', to: SESSION },
  session_includes: { what: '*INCLUDE 빠짐 확인', where: '세션 화면 「개요」 의 「먼저 볼 것」 과 「파일」 위의 경고(빠진 인클루드 · 정의 안 된 참조)', to: SESSION },
  deck_overview: { what: '덱 한눈에 보기', where: '세션 화면의 「개요」 — 무엇을 푸는 덱인가 · 먼저 볼 것 · 시간 간격을 정하는 파트 · 돌릴 준비', to: SESSION },
  compare_decks: { what: '원본과 견주기', where: '세션 화면의 「비교」 — 부품 앱에서 돌아온 덱은 원본을 저절로 찾습니다. 다른 세션의 덱도 고를 수 있습니다', to: SESSION },
  list_operations: { what: '할 수 있는 일 보기', where: '오퍼레이션 목록 — 분류별 · 찾기', to: '/operations' },
  describe_operation: { what: '인자 · 옵션 알아보기', where: '오퍼레이션 목록에서 이름을 누르거나 세션 화면의 「실행」 에서 고르십시오', to: '/operations' },
  check_pressfit_files: { what: '억지끼움 부품 정보 검사', where: '세션 화면의 「억지끼움」 — 설치 정보와 부품 파일을 고르면 층 두께 · 압축 법칙 · 빠진 칸을 보입니다', to: SESSION },
  create_pressmap_config: { what: '누르기 설정 만들기', where: '세션 화면의 「억지끼움」 — 덱과 파트 번호를 고르고 만들면 설정 파일이 세션에 남습니다. 누르기는 「실행」 의 pressmap', to: SESSION },
  run_operation: { what: '오퍼레이션 실행', where: '세션 화면의 「실행」 — 고르고 · 칸을 채우고(「예제 채우기」) · 실행', to: SESSION },
  export_solver: { what: '다른 솔버 파일로 내보내기', where: '세션 화면의 「실행」 에서 export_solver — target 을 고르고 실행. 끝나면 산출 옆 「내보내기 보고 보기」. ansys 는 하중 파일(_loads.inp)이 하나 더 나올 수 있습니다', to: SESSION },
  get_job: { what: '작업 상태 보기', where: '작업 목록 · 작업 화면(끝나면 오른쪽 아래 알림)', to: '/jobs' },
  get_job_outputs: { what: '산출 보기', where: '작업 화면의 산출 — SVG 는 「그림 보기」', to: '/jobs' },
  download_result: { what: '결과 받기', where: '산출 파일 단추 · 「출력 모두 받기(zip)」', to: '/jobs' },
  find_reports: { what: '리포트 찾기', where: '리포트 찾기 — 종류 · 과제 · 단계 · 심각도 · 높이 … 로 세션을 건너 거릅니다(주소에 남습니다). 둘 이상 골라 「나란히 비교」', to: '/reports' },
  ingest_report: { what: '리포트 들이기', where: '세션 화면 「리포트」 의 「리포트 업로드」 · 「K 한 번에」(리포트 + 원본 K파일)', to: SESSION },
  report_headline: { what: '결론 읽기', where: '리포트 화면의 「개요」 — 어느 파트가 어느 방향에서 나쁜가 · 앞 리포트보다 나아졌나 · 어디까지 믿을 수 있나', to: '/reports' },
  report_summary: { what: '요약 읽기', where: '리포트 화면 머리 — 과제 · 방향 · 높이 · 케이스 수 · 가장 무거운 소견(리포트 찾기에서 여십시오)', to: '/reports' },
  report_worst_cases: { what: '최악 케이스', where: '리포트 화면의 「케이스」 — 지표(응력 · G · 변위 · 안전율) · 차례 · 쪽 넘김', to: '/reports' },
  report_part_risk: { what: '파트 위험도', where: '리포트 화면 「분석」 의 「파트 위험도」(?tab=parts)', to: '/reports' },
  report_directional: { what: '방향 취약도', where: '리포트 화면의 「방향 지도」, 갈래마다의 값은 「분석」 의 「방향 취약도」(?tab=directional)', to: '/reports' },
  report_findings: { what: '발견사항', where: '리포트 화면 「개요」 의 소견 — 위험 · 경고 · 정보, 펼치면 파트마다의 값과 권고', to: '/reports' },
  report_image: { what: '결과 이미지', where: '리포트 화면 「분석」 의 「결과 이미지」(?tab=media)', to: '/reports' },
  list_session_files: { what: '세션 파일 보기', where: '세션 화면의 「파일」', to: SESSION },
  inspect_file: { what: '덱 살펴보기', where: '파일 줄을 펼치십시오 — 노드 · 요소 · 파트 · bbox · 연결도', to: SESSION },
  mesh_surface_figure: { what: '겉모습 보기', where: '파일 줄의 상자 단추(3D 뷰어) — 돌려 보기 · 부품 찾기. 그림 파일은 오퍼레이션 surfview', to: SESSION },
  mesh_section_figure: { what: '단면 보기', where: '3D 뷰어의 단면 — 방향 · 넘겨 보기 · 그림 받기. 그림 파일은 오퍼레이션 section', to: SESSION },
  mesh_stack_diagram: { what: '층 모식도', where: '오퍼레이션 stackdiagram 실행 → 작업 화면에서 「그림 보기」', to: SESSION },
  import_session_files: { what: '다른 과제 덱 가져오기', where: '공유받은 세션 「파일」 의 「내 세션으로 가져오기」(3D 뷰어의 두 번째 덱은 가져오지 않고 바로 견줍니다)', to: SESSION },
  derive_session_from_carryover: { what: '개정 모델 짓기(파생)', where: '앞 세션 화면 「과제 · 개정」 의 「개정 따라가기」 — 이월 묶음(plan.json + 동반 파일)을 끌어 놓고 「파생 짓기」', to: SESSION },
  session_lineage: { what: '계보 · 적용 요약 보기', where: '파생 세션 화면 「과제 · 개정」 의 「개정 따라가기」 — 앞 세션 · 적용 잡 · 요약 · 거절 줄 · 계보의 머리', to: SESSION },
  build_set_deck: { what: '자리마다 상세를 켠 덱 짓기', where: '원본 덱 세션 화면 「과제 · 개정」 의 「세트 상세」 — StepForge 의 구성 파일과 부품 앱의 묶음을 끌어 놓고 「덱 짓기」', to: SESSION },
  get_set_deck: { what: '켜진 상세 보기', where: '켠 덱의 세션 화면 「과제 · 개정」 의 「세트 상세」 — 자리마다 부품 앱의 항목 · 판 · 파트 번호', to: SESSION },
  variant_candidates: { what: '변수 후보 고르기', where: '세션 화면 「과제 · 개정」 의 「설계 반복」 — 덱을 고르고 후보 표에서 변수를 고르십시오', to: SESSION },
  deck_variants: { what: '후보 덱 일괄 짓기', where: '「설계 반복」 — 변수마다 값을 적고 「일괄 짓기」(값의 격자가 후보)', to: SESSION },
  promote_variant: { what: '후보를 모델로 올리기', where: '「설계 반복」 의 후보 덱 표 — 「세션으로 올리기」', to: SESSION },
  auto_profiles: { what: '낙하 방향 수 고르기', where: '자동 파이프라인 ① 낙하 방향 수 — 촘촘함과 쓰는 코어', to: '/auto' },
  auto_changes: { what: '원천 세션 고르기', where: '자동 파이프라인 ② 원천 세션 — 과제별로 찾기(세션 화면 「과제 · 개정」 의 「자동 파이프라인으로 내기」 로도)', to: '/auto' },
  auto_check: { what: '제출 전 확인', where: '자동 파이프라인 ④ 확인 — 빠진 것마다 고칠 곳 링크', to: '/auto' },
  auto_submit: { what: '해석 내기', where: '자동 파이프라인 ⑤ 제출 — 두 번 눌러도 한 번만 돕니다', to: '/auto' },
  auto_status: { what: '진행 보기', where: '자동 파이프라인 「내 실행」 — 상태(끝나면 알림)', to: '/auto' },
  auto_result: { what: '판정 받기', where: '「내 실행」 에서 실행을 누르면 판정 · 기준에 얼마나 찼나 · 리포트', to: '/auto' },
}

// 업무마다 콘솔에서 알아 둘 것 — guide.json 의 note 는 MCP 도구 말로 적혀 있어 콘솔 말로 따로 둔다
export const CONSOLE_NOTE: Record<string, string> = {
  deck_ops: '*INCLUDE 가 빠지면 산출이 LS-DYNA 에서 깨집니다 — 실행 전에 「개요」 의 「먼저 볼 것」 을 보십시오. 큰 덱은 올리는 동안 진행 막대가 뜹니다.',
  report_review: '리포트 찾기가 세션을 건너 찾습니다 — 같은 그룹이 공유한 세션의 리포트도 열립니다(읽기만). 거르기와 보던 갈래는 주소에 남아 링크로 건넬 수 있습니다.',
  deck_view: '3D 뷰어 — 파일 줄의 상자 단추. 부품을 찾고 그 부품 단면을 넘겨 봅니다. 뷰어의 「두 번째 덱」 은 보이는 다른 세션(다른 과제)의 덱을 가져오지 않고 바로 견줍니다. 그림 오퍼레이션은 세션에 작업 · 산출 파일을 남깁니다.',
  revision_follow: '세션 화면 「과제 · 개정」 의 「개정 따라가기」 에 이월 묶음을 끌어 놓으면 새 세션이 서고 적용이 끝나면 산출 덱이 입력 덱이 됩니다. 「설계 반복」 은 후보 덱을 세션 안에 짓고(입력 덱으로 세지 않습니다) 고른 것만 세션이 됩니다.',
  auto_pipeline: '세션에 과제 · 개발 단계가 없으면 막힙니다 — 확인의 「고칠 곳」 링크가 세션의 「허브 과제 · 개발 단계」 칸으로 갑니다. 운영 스위치가 꺼져 있으면 확인이 「운영 설정」 으로 말하고 제출은 거절됩니다.',
}

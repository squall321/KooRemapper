// 화면에 보이는 코드값의 한글 이름 — 작업 상태 · 파일 종류 · 호출 꼴 · 설정 꼴 · 심각도 · 토큰 상태(원래 값은 툴팁으로 남긴다)
export const JOB_STATUS_LABEL: Record<string, string> = {
  queued: '대기', running: '실행 중', succeeded: '성공', failed: '실패', canceled: '취소됨',
}
export const FILE_KIND_LABEL: Record<string, string> = {
  input: '올린 파일', output: '산출', generated: '생성', report: '리포트', media: '결과 그림', scenario: '시뮬 조건',
  carryover: '이월 묶음', variant: '일괄 후보',
}
export const INVOCATION_LABEL: Record<string, string> = {
  positional: '인자 칸', yaml: 'YAML 설정', external: '외부 클러스터',
}
export const CONFIG_STYLE_LABEL: Record<string, string> = {
  structured: '칸별 입력', freeform: '설정 전체 작성',
}
export const SEVERITY_LABEL: Record<string, string> = {
  CRITICAL: '위험', WARNING: '경고', INFO: '정보',
}
export const SEVERITY_TONE: Record<string, string> = {
  CRITICAL: 'failed', WARNING: 'canceled', INFO: 'default',
}
export const TOKEN_STATUS_LABEL: Record<string, string> = {
  active: '사용 중', expired: '만료', revoked: '폐기됨',
}
export const REPORT_KIND_LABEL: Record<string, string> = {
  deep: '단건 심층', sphere: '전각도 낙하', impact: '전위치 부분충격',
}

/** 사전에 없으면 원래 값을 그대로 — 새 값이 생겨도 빈칸이 되지 않는다. */
export function label(map: Record<string, string>, v: string | null | undefined): string {
  if (v == null || v === '') return '—'
  return map[v] ?? v
}

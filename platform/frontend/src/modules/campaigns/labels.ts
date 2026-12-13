// 캠페인 작업대의 코드값 한글 이름 — 런 적재 상태 · 건강 판정과 까닭 · 삭제 허가와 까닭 · 비교 크기 · 설정 쌍 판정 · 여유 상태 · 설정 구역(원래 값은 툴팁) · 지도 그림 파일 이름
import type { SettingSection } from './api'

export const RUN_STATE_LABEL: Record<string, string> = { pending: '기다림', received: '받음', skipped: '건너뜀', rejected: '거절' }
export const RUN_STATE_TONE: Record<string, string> = { pending: 'queued', received: 'succeeded', skipped: 'default', rejected: 'failed' }

export const VALIDITY_LABEL: Record<string, string> = { valid: '유효', warn: '주의', invalid: '무효' }
export const VALIDITY_TONE: Record<string, string> = { valid: 'succeeded', warn: 'canceled', invalid: 'failed' }
/** 판정 · 제외 까닭(campaigns/health.py · analysis.py) */
export const REASON_LABEL: Record<string, string> = {
  no_report: '리포트 없음', health_missing: '건강 수치 없음', termination_unknown: '정상 종료 모름', abnormal_termination: '비정상 종료',
  json_incomplete: 'JSON 덜 씀', nan: 'NaN 발생', ke0_zero: '첫 KE 0', energy_ratio: '에너지비 넘음', hourglass: 'HG/IE 넘음',
  added_mass: '추가 질량 넘음', ke0_mismatch: 'KE 튐(½mv² 와 어긋남)', contact_energy: '접촉 에너지 낮음', superseded: '대체됨',
  provenance_missing: '출처 없음', other_generation: '다른 설정 세대', excluded_ke_jump: 'KE 튐으로 뺌', after_as_of: '기준 시각 뒤',
}

/** 런 건강 수치 칸(런 목록의 health) */
export const HEALTH_LABEL: Record<string, string> = {
  normal_termination: '정상 종료', scheduler_state: '스케줄러 상태', energy_ratio_max: '에너지비', hg_over_ie_max: 'HG/IE',
  added_mass_pct_device: '추가 질량 %(기기)', added_mass_pct_total: '추가 질량 %(전체)', ke0_measured: '첫 KE', ke0_expected: '½mv²',
  contact_energy_min_mJ: '접촉 에너지 mJ', nan_onset_ms: 'NaN ms', json_complete: 'JSON 다 씀',
}

export const CLEARANCE_LABEL: Record<string, string> = { allow: '삭제 허가', hold: '보류', deleted: '이미 지움' }
export const CLEARANCE_TONE: Record<string, string> = { allow: 'succeeded', hold: 'canceled', deleted: 'default' }
export const CLEARANCE_REASON_LABEL: Record<string, string> = {
  required_extractions_unset: '필수 추출 목록 없음', no_report: '리포트 없음', extraction_missing: '추출 목록 없음',
  extraction_incomplete: '추출 덜 됨', already_deleted: '이미 지움', extraction_lost: '추출을 잃음(다시 못 뽑습니다)',
  field_missing: '장 없음', parts_missing: '파트 빠짐', states_sampled: '표본 상태만', states_unknown: '상태 수 모름',
}

export const SIZE_LABEL: Record<string, string> = { high: '상', mid: '중', low: '하' }
export const PAIRS_VERDICT_LABEL: Record<string, string> = { pass: '통과', rerun_required: '재실행 필요', no_pairs: '쌍 없음' }
export const PAIRS_VERDICT_TONE: Record<string, string> = { pass: 'succeeded', rerun_required: 'failed', no_pairs: 'default' }
export const MARGIN_STATUS_LABEL: Record<string, string> = { ok: '기준 있음', criterion_unset: '기준 미지정', group_unknown: '모르는 무리' }

export const SECTION_LABEL: Record<SettingSection, string> = {
  health_thresholds: '건강 문턱', required_extractions: '필수 추출', part_groups: '부품 무리', criteria: '기준값', sites: '부분충격 자리',
  pair_rule: '설정 쌍 규칙', frame_offset: '틀 이동값',
}

/** 숫자 칸 보이기 — null 은 「—」, 큰 수 · 작은 수는 유효 숫자 넷 */
export function num(v: number | null | undefined, digits = 4): string {
  if (v == null || !Number.isFinite(v)) return '—'
  if (v !== 0 && (Math.abs(v) >= 1e6 || Math.abs(v) < 1e-3)) return v.toExponential(2)
  return Number(v.toPrecision(digits)).toString()
}
export function pct(v: number | null | undefined): string {
  return v == null || !Number.isFinite(v) ? '—' : `${(v * 100).toFixed(1)} %`
}

/** 지도 그림을 내려받을 파일 이름 — 조각(캠페인 이름 · 지도 종류 · 지표 · 무리 · 부품)을 _ 로 잇고 .svg 를 붙인다. 파일 이름에 못 쓰는 글자 · 빈칸은
 *  _ 로 바꾸고 빈 조각은 뺀다 — 사람이 알아볼 이름(사용자 결정 12-13 Q2 「단면 비교와 같은 octet-stream 「SVG 내려받기」 단추를 캠페인 지도
 *  둘(구면 위험도 · 부분충격 자리)에 단다.」 — 빈 조각이 이름에 `_` 로 남지 않게) */
export function mapFileName(parts: Array<string | null | undefined>): string {
  const safe = parts.map((p) => (p ?? '').replace(/[\\/:*?"<>|\s]+/g, '_').replace(/^[._]+|[._]+$/g, '')).filter(Boolean)
  return `${safe.join('_')}.svg`
}

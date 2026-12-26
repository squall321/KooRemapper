// 리포트의 조건(낙하 높이 · 방향을 고른 방법)과 단위 글자 — 생성기가 검출한 단위계를 따른다(적혀 있지 않으면 ton · mm · s 로 본다)
import type { Report } from '@/shared/api/types'
import { sig } from '@/shared/lib/quantity'

export interface ReportUnits { stress: string; disp: string; vel: string; energy: string }

const TON: ReportUnits = { stress: 'MPa', disp: 'mm', vel: 'mm/s', energy: 'mJ' }
const SI: ReportUnits = { stress: 'Pa', disp: 'm', vel: 'm/s', energy: 'J' }
const SETS: Record<string, ReportUnits> = {
  SI, si: SI, 'g-mm-ms': { ...TON, vel: 'mm/ms' }, 'kg-mm-ms': { stress: 'GPa', disp: 'mm', vel: 'mm/ms', energy: 'J' },
}

export function reportUnits(r: Pick<Report, 'summary' | 'sim_params'>): ReportUnits {
  const id = (r.summary as { unit_system?: { id?: string } } | null)?.unit_system?.id ?? (r.sim_params as { unit_system?: string } | null)?.unit_system
  return SETS[id ?? ''] ?? TON
}

/** 낙하 높이(mm)와 방향을 고른 방법을 사람 말로 */
export const fmtDrop = (mm: number) => (mm >= 1000 ? `${sig(mm / 1000)} m` : `${sig(mm)} mm`)
export function doeName(s: string): string {
  const n = s.match(/_(\d+)$/)?.[1]
  return s.startsWith('cuboid') && n ? `면 · 모서리 · 꼭짓점 ${n}방향` : s.startsWith('fibonacci') ? `고르게 편 ${n ? `${n}방향` : '방향'}` : s
}

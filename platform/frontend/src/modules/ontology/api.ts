// 온톨로지 관리 화면의 API — 과거 리포트의 과제 잇기 계획(GET /ontology/task-links · 누구나), 별칭 목록 · 붙이기 · 떼기(/ontology/aliases · 시스템 관리자)
import { api, unwrap } from '@/shared/api/client'

export type PlanVerdict = 'links' | 'proposal' | 'unmatched'
export interface PlanCandidate { key: string; label: string; why: string }
export interface PlanEntry {
  /** 리포트에 적힌 자유 문자열(과제 이름) */
  free: string
  reports: string[]
  n_reports: number
  codes: string[]
  task_key: string | null
  how: string | null
  unlinked: string[]
  verdict: PlanVerdict
  candidates?: PlanCandidate[]
  ambiguous?: boolean
  /** 사람이 붙인 별칭의 끝(과제)이 거울에 없다 — 그 별칭으로는 잇지 않았다 */
  alias_missing?: string
}
export interface PlanCounts {
  reports: number
  reports_without_a_name: number
  strings: number
  links: number
  proposal: number
  unmatched: number
  unlinked: number
  kept_merged?: number
}
export interface TaskLinksPlan {
  /** readable — 읽을 수 있는 리포트만 든 계획 · 수다(전사 수가 아니다) · all — 시스템 관리자 */
  scope: 'all' | 'readable'
  counts: PlanCounts
  plan: PlanEntry[]
  reports_without_a_name: string[]
}
export interface AliasRow { alias: string; key: string; type_slug: string; confirmed_by: string; confirmed_at: string | null; note: string }

export async function taskLinksPlan(): Promise<TaskLinksPlan> {
  return unwrap<TaskLinksPlan>((await api.get('/ontology/task-links')).data)
}
export async function listAliases(): Promise<AliasRow[]> {
  return unwrap<AliasRow[]>((await api.get('/ontology/aliases', { params: { limit: 2000 } })).data)
}
export async function confirmAlias(alias: string, key: string, note: string): Promise<{ ok: boolean; alias: string; key: string }> {
  return unwrap((await api.post('/ontology/aliases', { alias, key, note })).data)
}
export async function removeAlias(alias: string): Promise<{ alias: string; was: string; detail: string }> {
  return unwrap((await api.delete('/ontology/aliases', { params: { alias } })).data)
}
/** 붙는 것 적용(POST /ontology/task-links/apply · 시스템 관리자 — MCP 도구 없음: 계획 2절의 예외, 사용자 결정 12-04). 받기 뒤 자동 잇기와
 *  같은 길 · 같은 기계 출처 — 수의 단위는 리포트(strings 만 자유 문자열) */
export interface LinksApplied {
  strings: number
  reports: number
  linked: number
  already: number
  kept_manual: number
  kept_merged: number
  skipped_no_code: number
  skipped_unlinked: number
  refused: Array<{ report: string; why: string }>
}
export async function applyTaskLinks(): Promise<LinksApplied> {
  return unwrap<LinksApplied>((await api.post('/ontology/task-links/apply', {})).data)
}

export const VERDICT_LABEL: Record<PlanVerdict, string> = { links: '붙음', proposal: '후보 있음', unmatched: '못 붙임' }
export const VERDICT_TONE: Record<PlanVerdict, string> = { links: 'succeeded', proposal: 'running', unmatched: 'failed' }

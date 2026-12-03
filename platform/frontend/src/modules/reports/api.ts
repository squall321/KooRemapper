// 리포트 찾기 · 비교 · 리포트 화면 보강의 API — GET /reports(찾기) · /reports/facets · 케이스 쪽 넘김 · 하중경로 케이스 목록 · 블록 하나
import { api, unwrap } from '@/shared/api/client'
import type { ReportCase, ReportEnergy, ReportKind } from '@/shared/api/types'

/** 런마다 실제로 쓴 SIF — 역할(kmm · lsdyna · post)마다 판 · sha256 · 런 수, 읽은 런 수(후처리 예약 리포트에만) */
export interface ImagesUsed {
  sif?: Record<string, Array<{ version?: string | null; sha256?: string | null; n_runs?: number | null }>>
  runs?: { listed?: number | null; read?: number | null }
}

/** 찾기 결과 한 줄(ReportListItem) */
export interface ReportRow {
  id: string
  kind: ReportKind
  label: string | null
  focus: string | null
  project_name: string | null
  doe_strategy: string | null
  scenario_type: string | null
  drop_height: number | null
  worst_stress: number | null
  max_severity: string | null
  source_kfile_id: number | null
  eng_meta: { project?: string; dev_revision?: { code?: string }; design_variation?: string; doe?: unknown } | null
  n_cases: number
  created_at: string
  environment?: string
  images_used: ImagesUsed | null
}

export interface FacetValue<T = string> { value: T; count: number }
export interface ReportFacets {
  kind: FacetValue[]
  project: FacetValue[]
  dev_rev: FacetValue[]
  design_variation: FacetValue[]
  doe_strategy: FacetValue[]
  scenario_type: FacetValue[]
  focus: FacetValue[]
  max_severity: FacetValue[]
  drop_height: FacetValue<number>[]
}

/** 찾기 거르기 — 주소(?)의 이름과 REST 인자 이름이 같다 */
export const FIND_KEYS = [
  'q', 'kind', 'project', 'dev_rev', 'variation', 'focus', 'doe_strategy', 'scenario_type', 'severity',
  'drop_height', 'height_tol', 'min_worst_stress', 'min_worst_g', 'has_part', 'since', 'until', 'external_job_key',
  'sort', 'order',
] as const
export type FindKey = typeof FIND_KEYS[number]
export type FindFilters = Partial<Record<FindKey, string>>

/** 리포트 찾기 — 내 것 + 같은 소속 공유 + 보이는 세션(관리자는 전사). 서버는 전체 수를 주지 않는다 — limit + 1 을 물어 다음 쪽이 있는지 안다. */
export async function findReports(f: FindFilters, limit: number, offset: number): Promise<{ items: ReportRow[]; more: boolean }> {
  const params: Record<string, string | number> = { limit: limit + 1, offset }
  for (const k of FIND_KEYS) {
    const v = f[k]?.trim()
    if (v) params[k] = v
  }
  const { data } = await api.get('/reports', { params })
  const rows = unwrap<ReportRow[]>(data)
  return { items: rows.slice(0, limit), more: rows.length > limit }
}

export async function reportFacets(): Promise<ReportFacets> {
  const { data } = await api.get('/reports/facets')
  return unwrap<ReportFacets>(data)
}

/** 케이스 한 쪽 — sort ∈ max_stress · max_g · max_disp · min_safety_factor. 전체 수는 리포트의 n_cases. */
export async function listReportCasesPage(reportId: string, p: { sort: string; order: 'asc' | 'desc'; limit: number; offset: number }): Promise<ReportCase[]> {
  const { data } = await api.get(`/reports/${reportId}/cases`, { params: p })
  return unwrap<ReportCase[]>(data)
}

/** 하중경로 상세가 있는 케이스 열쇠 한 쪽(200 개 · available_case_keys_total · _truncated).
 *  REST 는 「상세가 없는 케이스를 물으면 상세가 있는 케이스를 offset 부터 싣는다」 — 케이스 열쇠(런 폴더 이름 · 위치 id)에 들 수 없는
 *  「/」 를 물어 목록만 받는다. */
export async function reportFlowCaseKeys(reportId: string, offset: number): Promise<ReportEnergy> {
  const { data } = await api.get(`/reports/${reportId}/energy`, { params: { case_key: '/', offset } })
  return unwrap<ReportEnergy>(data)
}

/** 블록 하나(또는 하위 경로) — 크면 잘랐다고 말한다(truncated) · 경로가 끊기면 found false 와 쓸 수 있는 키 */
export interface ReportBlockValue {
  name: string
  found: boolean
  path?: string | null
  walked?: string
  value?: unknown
  shape?: { type: string; count: number | null; sub_keys?: string[]; item_type?: string | null }
  bytes?: number
  read_by_parser?: boolean
  truncated?: { kind: 'limit' | 'bytes' | 'too_big'; returned?: number; total?: number; bytes?: number; max_bytes?: number }
  note?: string
  available?: string[]
}

export async function reportBlock(reportId: string, name: string, p: { path?: string; limit?: number; max_bytes?: number }): Promise<ReportBlockValue> {
  const { data } = await api.get(`/reports/${reportId}/blocks/${encodeURIComponent(name)}`, {
    params: { path: p.path || undefined, limit: p.limit || undefined, max_bytes: p.max_bytes },
  })
  return unwrap<ReportBlockValue>(data)
}

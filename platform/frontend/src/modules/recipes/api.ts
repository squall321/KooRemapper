// 레시피 화면의 API — 찾기 · 상세 · 내 실행 · 돌리기 · 실행 하나 · 평가 · 올리기 · 등록 · 내리기(/recipes/* — MCP recipe_* 와 같은 REST)
import { api, unwrap } from '@/shared/api/client'

export type RecipeStatus = 'draft' | 'candidate' | 'registered' | 'superseded'
export interface RecipeMeta {
  title?: string
  question?: string
  when_to_use?: string
  kinds?: string[]
  needs?: string[]
  inputs?: { min_reports?: number; max_reports?: number }
  params?: Record<string, string>
  tags?: string[]
}
export interface RecipeRow {
  name: string
  domain: string
  registered: boolean
  current_version: number | null
  meta: RecipeMeta
  useful_count: number
  has_draft: boolean
}
export interface RecipeSearch { items: RecipeRow[]; total: number; truncated: boolean; limit: number; offset: number }
export interface RecipeChecks {
  static_ok?: boolean
  selftest_ok?: boolean
  compat_ok?: boolean | null
  compat_base?: number | null
  errors?: string[]
  [k: string]: unknown
}
export interface RecipeVersionRow {
  version: number
  status: RecipeStatus
  meta: RecipeMeta
  checks: RecipeChecks | null
  gate: Record<string, unknown> | null
  /** 등록 · 물러난 판은 누구나, 등록 전 판(초안 · 후보)은 그 판을 올린 사람 · 레시피 주인 · 시스템 관리자만 — 아니면 null */
  code: string | null
  /** 내가 올린 판인가 */
  mine?: boolean
  created_at: string
  registered_at: string | null
}
export interface RecipeDetail {
  name: string
  domain: string
  origin: 'platform' | 'git' | string
  /** 레시피 주인(처음 만든 사람)인가 */
  mine: boolean
  /** 등록할 수 있나 — 레시피 주인 · 시스템 관리자(사용자 결정 12-04) */
  can_register?: boolean
  current_version: number | null
  deprecated_at: string | null
  deprecated_reason: string | null
  deprecated: boolean
  replaced_by?: string | null
  warning?: string
  versions: RecipeVersionRow[]
}
export type RunStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'canceled'
export interface MyRun {
  run_id: string
  version: number
  job_id: string | null
  session_id: string | null
  status: RunStatus
  report_ids: string[]
  elapsed_ms: number | null
  useful: boolean | null
  note: string | null
  created_at: string | null
  finished_at: string | null
  /** 내가 돌린 실행인가 — 시스템 관리자는 남의 실행도 받는다 */
  mine?: boolean
  user_email?: string | null
}
/** 실행 한 쪽 — 내 실행(scope mine), 시스템 관리자는 모든 실행(scope all · 사용자 결정 12-04) */
export interface RecipeRuns { name: string; items: MyRun[]; total: number; truncated: boolean; limit: number; offset: number; scope: 'mine' | 'all' }
export const RUNS_LIMIT = 20
export interface RecipeRunOut {
  run_id: string
  recipe_id: number
  version: number
  job_id: string | null
  status: RunStatus
  report_ids: string[]
  report_kinds: string[]
  params: Record<string, unknown>
  result: unknown
  result_truncated: boolean
  output_file_id: number | null
  error: string | null
  stdout_tail: string | null
  elapsed_ms: number | null
  sandbox: Record<string, unknown> | null
  useful: boolean | null
  note: string | null
}
export interface RunSubmitted { job_id: string; run_id: string; status: string; deprecated: boolean; replaced_by?: string | null; warning?: string }
export interface Proposed { name: string; version: number; status: RecipeStatus; checks: RecipeChecks; message: string; similar?: string[] }
export interface Registered { name: string; version: number; status: string; superseded: number | null; exported: string | null; message: string }

export const RECIPE_LIMIT = 50
/** 평가 글이 등록 근거로 세는 최소 길이(앞뒤 공백 뺌 — 백엔드 _MIN_NOTE) */
export const NOTE_MIN = 20

const seg = encodeURIComponent

export async function searchRecipes(p: { q?: string; kind?: string; tag?: string; offset?: number; limit?: number }): Promise<RecipeSearch> {
  const params = Object.fromEntries(Object.entries({ ...p, limit: p.limit ?? RECIPE_LIMIT }).filter(([, v]) => v !== '' && v != null))
  return unwrap<RecipeSearch>((await api.get('/recipes', { params })).data)
}
export async function getRecipe(name: string): Promise<RecipeDetail> {
  return unwrap<RecipeDetail>((await api.get(`/recipes/${seg(name)}`)).data)
}
export async function recipeRuns(name: string, offset = 0, limit = RUNS_LIMIT): Promise<RecipeRuns> {
  return unwrap<RecipeRuns>((await api.get(`/recipes/${seg(name)}/runs`, { params: { limit, offset } })).data)
}
export async function runRecipe(name: string, body: { session_id: string; report_ids: string[]; params: Record<string, unknown>; version?: number }): Promise<RunSubmitted> {
  return unwrap<RunSubmitted>((await api.post(`/recipes/${seg(name)}/run`, body)).data)
}
export async function getRecipeRun(runId: string): Promise<RecipeRunOut> {
  return unwrap<RecipeRunOut>((await api.get(`/recipes/runs/${seg(runId)}`)).data)
}
export async function evaluateRecipeRun(runId: string, useful: boolean, note: string): Promise<{ run_id: string; useful: boolean; note: string }> {
  return unwrap((await api.post(`/recipes/runs/${seg(runId)}/evaluate`, { useful, note })).data)
}
export async function proposeRecipe(body: { name: string; code: string; meta: RecipeMeta }): Promise<Proposed> {
  return unwrap<Proposed>((await api.post('/recipes/propose', body)).data)
}
export async function registerRecipe(name: string, version: number): Promise<Registered> {
  return unwrap<Registered>((await api.post(`/recipes/${seg(name)}/register`, { version })).data)
}
export async function deprecateRecipe(name: string, reason: string, replacedBy?: string): Promise<{ name: string; deprecated: boolean; reason: string; replaced_by: string | null }> {
  return unwrap((await api.post(`/recipes/${seg(name)}/deprecate`, { reason, ...(replacedBy ? { replaced_by: replacedBy } : {}) })).data)
}

export const STATUS_LABEL: Record<RecipeStatus, string> = { draft: '초안', candidate: '후보', registered: '등록', superseded: '물러남' }
export const STATUS_TONE: Record<RecipeStatus, string> = { draft: 'failed', candidate: 'running', registered: 'succeeded', superseded: 'default' }
export const RUN_DONE = new Set<RunStatus>(['succeeded', 'failed', 'canceled'])

/** 이름 규칙 — 소문자로 시작하는 소문자 · 숫자 · 밑줄 3~64자(백엔드 propose 와 같다) */
export const NAME_RE = /^[a-z][a-z0-9_]{2,63}$/

/** 쉼표 글 → 목록(빈 것 뺌) */
export function csv(t: string): string[] {
  return t.split(',').map((x) => x.trim()).filter(Boolean)
}

/** 인자 JSON 글 → 묶음. 비면 {}. 묶음이 아니면 오류 글. */
export function parseParams(text: string): { value?: Record<string, unknown>; error?: string } {
  const t = text.trim()
  if (!t) return { value: {} }
  try {
    const v: unknown = JSON.parse(t)
    if (v && typeof v === 'object' && !Array.isArray(v)) return { value: v as Record<string, unknown> }
    return { error: '인자는 JSON 묶음({ … })이어야 합니다' }
  } catch (e) {
    return { error: `JSON 으로 읽히지 않습니다 — ${(e as Error).message}` }
  }
}

/** 돌릴 수 있는 판 — 등록 · 물러난 판(누구나) · 등록 전 판(초안 · 후보)은 그 판을 올린 사람 · 레시피 주인 · 시스템 관리자(서버
 *  get_version_code 와 같은 규칙 — 서버가 그때만 code 를 싣는다). 새 판부터. */
export function runnableVersions(d: RecipeDetail): RecipeVersionRow[] {
  return d.versions.filter((v) => v.status === 'registered' || v.status === 'superseded' || v.code != null)
}

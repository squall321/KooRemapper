// 자동 파이프라인 화면의 API — 프로파일 · 확인 · 제출(idem_key) · 내 실행 목록 · 상태 · 결과 봉투 · 취소(GET/POST /auto/*), 판정 캠페인 목록(GET /campaigns)
import axios from 'axios'
import { api, unwrap } from '@/shared/api/client'
import type { Page } from '@/shared/api/types'

export interface AutoProfile {
  id: string
  title: string
  inputs: Array<{ kind: string; required: boolean }>
  cost: { cores: number | null; minutes: number | null; cluster: string | null }
  sync: boolean
  criteria_source: string
  outputs: string[]
}
export interface AutoProfiles { app_version: string; service_identity: boolean; profiles: AutoProfile[] }

/** subject — 원천 세션의 허브 과제 · 개발 단계 · 세션 id(auto/drop.py 의 subject 와 같은 꼴) */
export interface AutoSubject { project: string | null; revision: string | null; refs: { dynaforge: string } }

/** 빠진 것 한 줄 — kind 는 project_key · revision · input(name: session · deck · deck_include) · campaign · infra · permission */
export interface AutoMissing { kind: string; name?: string; why: string }
export interface AutoInput { kind: string; ref: string; name: string; sha256: string | null; at: string | null }
export interface AutoCheck { ready: boolean; missing: AutoMissing[]; inputs: AutoInput[] }
export interface AutoSubmitted { run_ref: string; state: string; created: boolean }
export type AutoState = 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
export interface AutoRun {
  run_ref: string
  idem_key: string
  profile: string
  subject: AutoSubject
  campaign_id: string | null
  report_id: string | null
  state: AutoState
  detail: string
  created_at: string | null
  updated_at: string | null
  finished_at: string | null
  /** 목록을 낼 때 이 실행의 사슬을 밀다 깨졌다(짧은 까닭) — 상태는 마지막으로 적힌 것 */
  advance_error?: string
}
export interface AutoStatus { state: AutoState; detail: string; progress: number | null; updated_at: string | null }
export interface AutoMetric {
  name: string; label: string; unit: string; value: number; limit: number | null; limit_source: string | null; verdict: 'pass' | 'fail' | 'unknown'
}
export interface AutoResult {
  run_ref: string
  subject: AutoSubject
  profile: string
  app_version: string
  verdict: 'pass' | 'fail' | 'unknown'
  criteria_source: string | null
  metrics: AutoMetric[]
  figures: unknown[]
  artifacts: Array<{ kind: string; location: string }>
  inputs: AutoInput[]
  notes: string[]
  finished_at: string | null
  report_id: string | null
}
export interface CampaignBrief { campaign_id: string; name: string; project: string | null; dev_rev: string | null; created_at: string }

/** 실패 봉투의 data — {error, detail, missing?}(계약 §0.3). 그런 실패가 아니면 null. */
export function autoErrorData(e: unknown): { error: string; detail: string; missing?: AutoMissing[] } | null {
  if (!axios.isAxiosError(e)) return null
  const d = (e.response?.data as { data?: unknown } | undefined)?.data as { error?: unknown; detail?: unknown; missing?: unknown } | undefined
  return d && typeof d.error === 'string' ? { error: d.error, detail: String(d.detail ?? ''), missing: Array.isArray(d.missing) ? d.missing as AutoMissing[] : undefined } : null
}

/** 제출 열쇠 — 64 자 소문자 16진수(계약 §2). 같은 열쇠로 다시 내면 같은 실행이 돌아온다. */
export function newIdemKey(): string {
  const b = new Uint8Array(32)
  crypto.getRandomValues(b)
  return Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('')
}

export async function autoProfiles(): Promise<AutoProfiles> {
  const { data } = await api.get('/auto/profiles')
  return unwrap<AutoProfiles>(data)
}
export async function autoCheck(body: { subject: AutoSubject; profile: string; campaign_id?: string | null }): Promise<AutoCheck> {
  const { data } = await api.post('/auto/check', { ...body, campaign_id: body.campaign_id || undefined })
  return unwrap<AutoCheck>(data)
}
export async function autoSubmit(body: { subject: AutoSubject; profile: string; idem_key: string; campaign_id?: string | null }): Promise<AutoSubmitted> {
  const { data } = await api.post('/auto/submit', { ...body, campaign_id: body.campaign_id || undefined })
  return unwrap<AutoSubmitted>(data)
}
export async function autoRuns(p: { limit?: number; offset?: number } = {}): Promise<Page<AutoRun>> {
  const { data } = await api.get('/auto/runs', { params: { limit: p.limit ?? 20, offset: p.offset ?? 0 } })
  return unwrap<Page<AutoRun>>(data)
}
export async function autoStatus(runRef: string): Promise<AutoStatus> {
  const { data } = await api.get(`/auto/runs/${encodeURIComponent(runRef)}/status`)
  return unwrap<AutoStatus>(data)
}
export async function autoResult(runRef: string): Promise<AutoResult> {
  const { data } = await api.get(`/auto/runs/${encodeURIComponent(runRef)}/result`)
  return unwrap<AutoResult>(data)
}
export async function autoCancel(runRef: string): Promise<{ run_ref: string; state: string }> {
  const { data } = await api.post(`/auto/runs/${encodeURIComponent(runRef)}/cancel`)
  return unwrap<{ run_ref: string; state: string }>(data)
}
/** 판정에 쓸 내 캠페인(만든 사람만 본다) — 최근 것부터 */
export async function myCampaigns(): Promise<{ total: number; campaigns: CampaignBrief[] }> {
  const { data } = await api.get('/campaigns', { params: { limit: 200 } })
  return unwrap<{ total: number; campaigns: CampaignBrief[] }>(data)
}

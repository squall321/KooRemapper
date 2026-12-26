// 전사 코퍼스 통계 API — 모델 규모 · 물성 카드 · 요소 정식 · 접촉 · 오퍼레이션 · 리포트 분포(GET /corpus/* — MCP corpus_summary 등과 같은 REST · 개인 식별 없음)
import { api, unwrap } from '@/shared/api/client'

export interface Dist { n: number; min?: number; median?: number; max?: number; total?: number }
export interface CorpusSummary {
  sessions: number
  files: number
  jobs: number
  mesh_scale: { nodes: Dist; elements: Dist; parts: Dist }
}
export interface MaterialUsage {
  n_files_scanned: number
  n_files_with_material: number
  materials: Array<{ card: string; files: number; occurrences: number }>
}
export interface OperationUsage {
  n_jobs: number
  operations: Array<{ operation: string; total: number; succeeded: number; failed: number; other: number }>
}
export interface SectionContactUsage {
  n_files_scanned: number
  sections: Array<{ card: string; files: number }>
  contacts: Array<{ card: string; files: number }>
}
export interface ReportCorpus {
  reports: number
  cases: number
  by_kind: Array<{ kind: string; reports: number }>
  findings_by_severity: Record<string, number>
  frequent_findings: Array<{ title: string; severity: string; reports: number; count: number }>
}

/** 목록 상한 — 백엔드 Query le=200(MCP CORPUS_LIMIT_MAX) */
export const CORPUS_LIMITS = [20, 30, 50, 100, 200] as const

export async function corpusSummary(): Promise<CorpusSummary> {
  return unwrap<CorpusSummary>((await api.get('/corpus/summary')).data)
}
export async function materialUsage(limit: number): Promise<MaterialUsage> {
  return unwrap<MaterialUsage>((await api.get('/corpus/materials', { params: { limit } })).data)
}
export async function operationUsage(): Promise<OperationUsage> {
  return unwrap<OperationUsage>((await api.get('/corpus/operations')).data)
}
export async function sectionContactUsage(limit: number): Promise<SectionContactUsage> {
  return unwrap<SectionContactUsage>((await api.get('/corpus/sections-contacts', { params: { limit } })).data)
}
export async function reportCorpus(): Promise<ReportCorpus> {
  return unwrap<ReportCorpus>((await api.get('/corpus/reports')).data)
}

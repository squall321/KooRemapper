// 작업(잡) 화면의 API — 전체 작업 목록(GET /jobs · 세션을 건너, 공유받은 세션 거름) · 로그 이어 받기(GET /jobs/{id}/logs/chunk)
import { api, unwrap } from '@/shared/api/client'
import type { Job, Page } from '@/shared/api/types'

export type JobStatusFilter = '' | 'active' | 'queued' | 'running' | 'succeeded' | 'failed' | 'canceled'
/** mine 내가 낸 작업(기본) · all 공유받은 세션의 작업 포함 · shared 공유받은 세션의 작업만 — 세션 목록 scope 와 같은 판정 */
export type JobScope = 'mine' | 'all' | 'shared'
/** 목록 줄 — 잡 칸 + 세션 이름 · 내가 낸 작업인가 */
export type JobRow = Job & { mine?: boolean }

export async function listMyJobs(p: { limit?: number; offset?: number; status?: JobStatusFilter; operation?: string; scope?: JobScope } = {}): Promise<Page<JobRow>> {
  const { data } = await api.get('/jobs', {
    params: {
      limit: p.limit ?? 50, offset: p.offset ?? 0, status: p.status || undefined, operation: p.operation || undefined,
      scope: p.scope && p.scope !== 'mine' ? p.scope : undefined,
    },
  })
  return unwrap<Page<JobRow>>(data)
}

/** 로그 한 조각 — from(읽기 시작한 바이트) · next(다음 offset) · size(지금 파일 크기) · eof · reset(파일이 새로 쓰여 처음부터) */
export interface LogPiece { from: number; next: number; size: number; text: string; eof: boolean; reset: boolean }
export interface LogChunk { status: string; stdout: LogPiece; stderr: LogPiece }

/** offset -1 은 꼬리(끝에서 maxBytes — 줄 머리부터). 다음 호출은 앞 조각의 next 를 준다. */
export async function getJobLogChunk(jobId: string, stdoutOffset: number, stderrOffset: number, maxBytes?: number): Promise<LogChunk> {
  const { data } = await api.get(`/jobs/${jobId}/logs/chunk`, {
    params: { stdout_offset: stdoutOffset, stderr_offset: stderrOffset, max_bytes: maxBytes },
  })
  return unwrap<LogChunk>(data)
}

/** 솔버 내보내기 보고(`<산출>_export.json`)에서 화면이 쓰는 칸 — 카드마다의 줄은 파일로 받거나 표 주소(OData)로 읽는다 */
export interface ExportCounts { exact: number; approx: number; dropped: number; ignored: number }
export interface ExportReport {
  format: string
  target: string
  output_written: boolean
  error: string | null
  /** 덱을 읽다 거절한 보고(못 찾은 인클루드 …)에는 summary · keywords 가 없고 error 만 있다 */
  summary?: ExportCounts & { blocks: number }
  keywords?: (ExportCounts & { keyword: string; why: string[] })[]
  /** ANSYS 의 하중 파일 이름 — 시간 하중 · 초기 속도 · 해석 설정이 없는 덱과 다른 대상은 null(옛 보고에는 칸이 없다) */
  loads_file?: string | null
  /** mechanical — ANSYS Mechanical(External Model)로는 오지 않는 것 */
  target_detail?: { mechanical?: { not_imported: { what: string; count: number; why: string }[] } } | null
}
export async function getExportReport(sessionId: string, fileId: number): Promise<ExportReport> {
  const { data } = await api.get(`/sessions/${sessionId}/files/${fileId}/download`, { responseType: 'json' })
  if (data?.format !== 'kooremapper.export_solver') throw new Error('내보내기 보고의 꼴이 아닙니다.')
  return data as ExportReport
}

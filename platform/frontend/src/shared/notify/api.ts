// 바뀐 것 목록(GET /changes — 포털 공통 계약 R1) 부르기 — 콘솔 알림이 커서로 이어 받는다
import { api, unwrap } from '@/shared/api/client'

export const JOB_FINISHED = 'dynaforge.job.finished'
export const REPORT_INGESTED = 'dynaforge.report.ingested'
export const AUTO_RUN_FINISHED = 'dynaforge.auto_run.finished'
export const WATCHED = [JOB_FINISHED, REPORT_INGESTED, AUTO_RUN_FINISHED]

/** 사건 한 줄 — 머리 칸(event · at · id · session_id)과 사건마다 싼 요약 칸 */
export interface ChangeEvent {
  event: string
  at: string
  id: string
  session_id: string | null
  operation?: string
  status?: string
  kind?: string
  label?: string | null
  state?: string
  profile?: string
  report_id?: string | null
}
export interface ChangesPage {
  events: ChangeEvent[]
  next_cursor: string | null
  truncated: boolean
  /** 아직 열린 트랜잭션 때문에 미룬 사건이 있으면 그 울타리 시각 — 커서는 이 시각을 넘지 않는다(다음 호출에 온다) */
  held_back_since: string | null
  held_back: string | null
}

/** 한 쪽 — cursor 가 있으면 그 뒤부터, 없으면 since 부터. serverDate 는 응답의 Date 머리(서버 시계 — 첫 「지금」 을 잡는다). */
export async function fetchChanges(p: { cursor?: string | null; since?: string | null; kinds?: string[]; limit?: number }):
  Promise<{ page: ChangesPage; serverDate: Date | null }> {
  const res = await api.get('/changes', {
    params: {
      cursor: p.cursor || undefined,
      since: p.cursor ? undefined : p.since || undefined,
      kinds: p.kinds?.join(',') || undefined,
      limit: p.limit ?? 100,
    },
  })
  const d = res.headers?.['date'] as string | undefined
  const serverDate = d ? new Date(d) : null
  return { page: unwrap<ChangesPage>(res.data), serverDate: serverDate && !Number.isNaN(serverDate.getTime()) ? serverDate : null }
}

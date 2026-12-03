// 작업(잡) 화면의 API — 전체 작업 목록(GET /jobs · 내가 낸 잡을 세션을 건너)
import { api, unwrap } from '@/shared/api/client'
import type { Job, Page } from '@/shared/api/types'

export type JobStatusFilter = '' | 'active' | 'queued' | 'running' | 'succeeded' | 'failed' | 'canceled'

export async function listMyJobs(p: { limit?: number; offset?: number; status?: JobStatusFilter; operation?: string } = {}): Promise<Page<Job>> {
  const { data } = await api.get('/jobs', {
    params: { limit: p.limit ?? 50, offset: p.offset ?? 0, status: p.status || undefined, operation: p.operation || undefined },
  })
  return unwrap<Page<Job>>(data)
}

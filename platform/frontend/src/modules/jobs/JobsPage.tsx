// 전체 작업 목록 — 내가 낸 작업을 세션을 건너 최신순으로(상태 · 오퍼레이션으로 거르기 · total 로 쪽 넘김 · 도는 것이 있으면 새로 고침)
import { Link, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { listOperations } from '@/shared/api/endpoints'
import type { Job } from '@/shared/api/types'
import { Card, CardBody, EmptyState, FormField, Select, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { JobStatusBadge } from '@/shared/components/Labels'
import { fmtDate } from '@/shared/lib/cn'
import { groupOps, opLabel, CAT_LABEL } from '@/shared/lib/operations'
import { listMyJobs, type JobStatusFilter } from './api'
import { jobDuration } from './parts'

const LIMIT = 30
const STATUS_OPTS: [JobStatusFilter, string][] = [
  ['', '모두'], ['active', '대기 · 실행 중'], ['succeeded', '성공'], ['failed', '실패'], ['canceled', '취소됨'],
]

export function JobsPage() {
  // 거르기 · 쪽은 주소에 — 새로 고침 · 뒤로 가기 · 링크 공유에 남는다
  const [sp, setSp] = useSearchParams()
  const status = (sp.get('status') ?? '') as JobStatusFilter
  const operation = sp.get('op') ?? ''
  const offset = Math.max(0, Number(sp.get('offset')) || 0)
  const set = (patch: Record<string, string | number | null>) => {
    const next = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === '' || v === 0) next.delete(k)
      else next.set(k, String(v))
    }
    setSp(next, { replace: true })
  }
  const ops = useQuery({ queryKey: ['operations'], queryFn: listOperations, staleTime: 300_000 })
  const jobs = useQuery({
    queryKey: ['my-jobs', status, operation, offset],
    queryFn: () => listMyJobs({ status, operation, offset, limit: LIMIT }),
    refetchInterval: (q) => ((q.state.data?.items as Job[] | undefined)?.some((j) => j.status === 'queued' || j.status === 'running') ? 5000 : false),
    placeholderData: (prev) => prev,
  })

  return (
    <div>
      <PageHeader title="작업 목록" desc="내가 낸 작업을 세션을 건너 최신순으로 봅니다. 공유받은 세션의 작업은 그 세션 화면에서 봅니다." />
      <Card className="mb-4">
        <CardBody className="flex flex-wrap items-end gap-3">
          <FormField label="상태" className="w-44">
            <Select value={status} onChange={(e) => set({ status: e.target.value, offset: null })}>
              {STATUS_OPTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </Select>
          </FormField>
          <FormField label="오퍼레이션" className="w-72 max-w-full">
            <Select value={operation} onChange={(e) => set({ op: e.target.value, offset: null })}>
              <option value="">모두</option>
              {groupOps(ops.data ?? []).map(([cat, list]) => (
                <optgroup key={cat} label={CAT_LABEL[cat] ?? cat}>
                  {list.map((o) => <option key={o.name} value={o.name}>{o.name} — {opLabel(o.name, o.summary)}</option>)}
                </optgroup>
              ))}
            </Select>
          </FormField>
          {jobs.isFetching && !jobs.isLoading && <Spinner className="mb-2 text-muted" />}
        </CardBody>
      </Card>

      {jobs.isLoading ? (
        <div className="p-10 text-center"><Spinner /></div>
      ) : jobs.isError ? (
        <QueryError error={jobs.error} onRetry={() => jobs.refetch()} what="작업 목록을 불러오지 못했습니다" />
      ) : !jobs.data?.items.length ? (
        <EmptyState title={status || operation ? '걸리는 작업이 없습니다' : '아직 낸 작업이 없습니다'}
                    hint={status || operation ? '거르기를 풀어 보세요.' : '세션에서 덱을 올리고 오퍼레이션을 실행하면 여기에 쌓입니다.'} />
      ) : (
        <>
          <Card>
            <ul className="divide-y divide-border">
              {jobs.data.items.map((j) => (
                <li key={j.id} className="px-4 py-2.5 text-sm flex flex-wrap items-center gap-x-3 gap-y-1">
                  <JobStatusBadge status={j.status} />
                  <Link to={`/jobs/${j.id}`} className="font-medium mono hover:text-primary hover:underline">{j.operation}</Link>
                  <span className="text-xs text-muted truncate max-w-[22rem]">{opLabel(j.operation)}</span>
                  <span className="flex-1" />
                  <Link to={`/sessions/${j.session_id}`} className="text-xs text-primary hover:underline truncate max-w-[14rem]">{j.session_name ?? j.session_id}</Link>
                  <span className="text-xs text-muted tabular-nums">{jobDuration(j) ?? '—'}</span>
                  <span className="text-xs text-muted">{fmtDate(j.created_at)}</span>
                </li>
              ))}
            </ul>
          </Card>
          <Pagination className="mt-3 flex items-center gap-2" offset={offset} limit={LIMIT} count={jobs.data.items.length}
                      total={jobs.data.total} onChange={(o) => set({ offset: o })} />
        </>
      )}
    </div>
  )
}

// 전체 작업 목록 — 작업을 세션을 건너 최신순으로(기본 내 작업 · 공유받은 세션 거름 · 상태 · 오퍼레이션으로 거르기 · total 로 쪽 넘김 · 도는 것이 있으면 새로 고침)
import { Link, useSearchParams } from 'react-router-dom'
import { Users } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { listOperations } from '@/shared/api/endpoints'
import { Badge, Card, CardBody, EmptyState, FormField, Select, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { JobStatusBadge } from '@/shared/components/Labels'
import { fmtDate } from '@/shared/lib/cn'
import { groupOps, opTitle, CAT_LABEL } from '@/shared/lib/operations'
import { OpName } from '@/shared/components/OpName'
import { fmtAgo } from '@/shared/lib/quantity'
import { listMyJobs, type JobRow, type JobScope, type JobStatusFilter } from './api'
import { jobDuration } from './parts'

const LIMIT = 30
/** 실패한 까닭의 첫 줄 — [ERROR] 가 붙은 줄이 있으면 그 줄 */
const firstLine = (t: string) => (t.split('\n').find((l) => l.includes('[ERROR]')) ?? t.split('\n').find((l) => l.trim()) ?? t).replace(/^.*\[ERROR\]\s*/, '')
const STATUS_OPTS: [JobStatusFilter, string][] = [
  ['', '모두'], ['active', '대기 · 실행 중'], ['succeeded', '성공'], ['failed', '실패'], ['canceled', '취소됨'],
]
// 사용자 결정 12-03 「내 잡 기본 + 공유 보기 거름」 — 세션 목록의 scope 와 같은 판정(같은 그룹 · 전사 공개로 보이는 남의 세션)
const SCOPES: [JobScope, string][] = [['mine', '내 작업'], ['all', '공유받은 세션 포함'], ['shared', '공유받은 세션만']]

export function JobsPage() {
  // 거르기 · 쪽은 주소에 — 새로 고침 · 뒤로 가기 · 링크 공유에 남는다
  const [sp, setSp] = useSearchParams()
  const status = (sp.get('status') ?? '') as JobStatusFilter
  const operation = sp.get('op') ?? ''
  const scope = (['all', 'shared'].includes(sp.get('scope') ?? '') ? sp.get('scope') : 'mine') as JobScope
  const offset = Math.max(0, Number(sp.get('offset')) || 0)
  const set = (patch: Record<string, string | number | null>) => {
    const next = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === '' || v === 0 || (k === 'scope' && v === 'mine')) next.delete(k)
      else next.set(k, String(v))
    }
    setSp(next, { replace: true })
  }
  const ops = useQuery({ queryKey: ['operations'], queryFn: listOperations, staleTime: 300_000 })
  const jobs = useQuery({
    queryKey: ['my-jobs', status, operation, scope, offset],
    queryFn: () => listMyJobs({ status, operation, scope, offset, limit: LIMIT }),
    refetchInterval: (q) => ((q.state.data?.items as JobRow[] | undefined)?.some((j) => j.status === 'queued' || j.status === 'running') ? 5000 : false),
    placeholderData: (prev) => prev,
  })

  return (
    <div>
      <PageHeader title="작업 목록" desc="작업을 세션을 건너 최신순으로 봅니다. 기본은 내가 낸 작업이고, 「공유받은 세션 포함」 이면 같은 그룹이 공유한 세션의 작업도 함께 봅니다." />
      <Card className="mb-4">
        <CardBody className="flex flex-wrap items-end gap-3">
          <div className="space-y-1">
            <div className="text-xs font-medium text-muted" id="jobs-scope">범위</div>
            <div className="flex rounded-md border border-border p-0.5 text-sm" role="radiogroup" aria-labelledby="jobs-scope">
              {SCOPES.map(([v, l]) => (
                <button key={v} type="button" role="radio" aria-checked={scope === v} onClick={() => set({ scope: v, offset: null })}
                        className={scope === v ? 'rounded px-2.5 py-1 bg-primary/15 text-primary font-medium' : 'rounded px-2.5 py-1 text-muted hover:text-fg'}>
                  {l}
                </button>
              ))}
            </div>
          </div>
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
                  {list.map((o) => <option key={o.name} value={o.name}>{opTitle(o.name, o.summary)} · {o.name}</option>)}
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
        <EmptyState title={status || operation ? '걸리는 작업이 없습니다' : scope === 'shared' ? '공유받은 세션의 작업이 없습니다' : '아직 낸 작업이 없습니다'}
                    hint={status || operation ? '거르기를 풀어 보십시오.' : scope === 'shared' ? '같은 그룹이 공유한 세션에 작업이 생기면 여기에 보입니다.' : '세션에서 덱을 올리고 오퍼레이션을 실행하면 여기에 쌓입니다.'} />
      ) : (
        <>
          <Card>
            <ul className="divide-y divide-border">
              {jobs.data.items.map((j) => (
                <li key={j.id} className="px-4 py-2.5 text-sm flex flex-wrap items-center gap-x-3 gap-y-1">
                  <JobStatusBadge status={j.status} />
                  {!!j.warnings?.length && <Badge tone="canceled" title={j.warnings.join('\n')}>경고</Badge>}
                  <Link to={`/jobs/${j.id}`} className="max-w-full truncate font-medium hover:text-primary hover:underline"><OpName op={j.operation} /></Link>
                  {j.mine === false && <Badge tone="running" title="공유받은 세션의 작업 — 보기 · 내려받기만"><Users size={11} className="mr-1" aria-hidden />공유받음</Badge>}
                  <span className="flex-1" />
                  <Link to={`/sessions/${j.session_id}`} className="text-xs text-primary hover:underline truncate max-w-[14rem]">{j.session_name ?? j.session_id}</Link>
                  <span className="text-xs text-muted tabular-nums">{jobDuration(j) ?? '—'}</span>
                  <span className="text-xs text-muted" title={fmtDate(j.created_at)}>{fmtAgo(j.created_at)}</span>
                  {j.status === 'failed' && j.error_summary && <p className="w-full truncate text-[13px] text-danger" title={j.error_summary}>{firstLine(j.error_summary)}</p>}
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

// 세션의 작업 이력 — 상태 · 로그 · 취소 · 산출(조각은 modules/jobs/parts.tsx) · 작업 화면(/jobs/:id)으로 가는 길
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ScrollText, Ban } from 'lucide-react'
import { cancelJob, listSessionJobs } from '@/shared/api/endpoints'
import type { Job } from '@/shared/api/types'
import { Button, Card, CardBody, CardHeader, EmptyState, Spinner } from '@/shared/ui/ui'
import { fmtDate } from '@/shared/lib/cn'
import { errorMessage } from '@/shared/api/client'
import { QueryError } from '@/shared/components/QueryError'
import { JobStatusBadge } from '@/shared/components/Labels'
import { opLabel } from '@/shared/lib/operations'
import { DiagnosticsActions, JobOutputs, JobWarnings, LogModal } from '@/modules/jobs/parts'

// readOnly — 공유받은 세션(같은 그룹 보기): 이력 · 기록 · 산출은 보고 취소는 숨긴다(서버가 주인에게만 연다)
export function JobPanel({ sessionId, readOnly = false }: { sessionId: string; readOnly?: boolean }) {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['jobs', sessionId],
    queryFn: () => listSessionJobs(sessionId),
    // poll while any job is active
    refetchInterval: (q) => {
      const jobs = q.state.data as Job[] | undefined
      return jobs?.some((j) => j.status === 'queued' || j.status === 'running') ? 1500 : false
    },
  })
  const [logsFor, setLogsFor] = useState<string | null>(null)

  return (
    <Card>
      <CardHeader className="font-medium text-sm">작업 히스토리</CardHeader>
      <CardBody className="p-0">
        {isLoading ? <div className="p-6 text-center"><Spinner /></div>
          : isError ? <QueryError className="m-3" error={error} onRetry={() => refetch()} what="작업 이력을 불러오지 못했습니다" />
          : !data?.length ? <EmptyState title="아직 실행한 작업이 없습니다" />
          : (
            <ul className="divide-y divide-border">
              {data.map((j) => <JobRow key={j.id} job={j} sessionId={sessionId} readOnly={readOnly} onLogs={() => setLogsFor(j.id)} />)}
            </ul>
          )}
      </CardBody>
      {logsFor && <LogModal jobId={logsFor} onClose={() => setLogsFor(null)} />}
    </Card>
  )
}

function JobRow({ job, sessionId, readOnly, onLogs }: { job: Job; sessionId: string; readOnly: boolean; onLogs: () => void }) {
  const qc = useQueryClient()
  const active = job.status === 'queued' || job.status === 'running'
  const cancel = useMutation({
    mutationFn: () => cancelJob(job.id),
    onSettled: () => qc.invalidateQueries({ queryKey: ['jobs', sessionId] }),
  })
  return (
    <li className="px-3 py-2 text-sm">
      <div className="flex items-center gap-2">
        <JobStatusBadge status={job.status} />
        {/* 작업 화면 — 인자 · 걸린 시간 · 로그 · 다시 돌리기 */}
        <Link to={`/jobs/${job.id}`} className="font-medium mono hover:text-primary hover:underline" title={`${opLabel(job.operation)} — 작업 화면 열기`}>
          {job.operation}
        </Link>
        {job.status === 'running' && <Spinner className="text-primary" />}
        <span className="flex-1" />
        {job.exit_code !== null && <span className="text-xs text-muted">exit {job.exit_code}</span>}
        <span className="text-xs text-muted">{fmtDate(job.created_at)}</span>
        <Button size="sm" variant="ghost" onClick={onLogs} aria-label="로그 보기" title="로그 보기"><ScrollText size={14} aria-hidden /></Button>
        {active && !readOnly && <Button size="sm" variant="ghost" disabled={cancel.isPending} onClick={() => cancel.mutate()} aria-label="작업 취소" title="작업 취소"><Ban size={14} aria-hidden /></Button>}
      </div>
      {job.status === 'running' && (
        <div className="mt-1.5 h-1.5 rounded-full bg-bg overflow-hidden">
          <div
            className="h-full bg-primary transition-all duration-500"
            style={{ width: `${job.progress ?? 8}%` }}
          />
        </div>
      )}
      {cancel.isError && <div className="text-xs text-danger mt-1 whitespace-pre-line">취소 실패: {errorMessage(cancel.error)}</div>}
      {job.status === 'failed' && job.error_summary && (
        <pre className="mono text-xs text-danger bg-bg rounded p-2 mt-1 max-h-24 overflow-auto whitespace-pre-wrap">{job.error_summary}</pre>
      )}
      {job.status === 'failed' && <DiagnosticsActions jobId={job.id} />}
      <JobWarnings job={job} />
      <JobOutputs job={job} />
    </li>
  )
}


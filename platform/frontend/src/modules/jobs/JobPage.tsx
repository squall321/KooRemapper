// 작업 하나의 화면 — 상태 · 쓴 인자 · 걸린 시간 · 산출(그림 보기 · 모두 받기) · 로그(도는 동안 새로 고침) · 외부 클러스터 상태 · 다시 돌리기
import { useEffect, useRef } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import yaml from 'js-yaml'
import { ArrowLeft, Ban, RefreshCw, RotateCcw, Server } from 'lucide-react'
import { cancelJob, getJob, getJobLogs, getSession } from '@/shared/api/endpoints'
import type { Job } from '@/shared/api/types'
import { Badge, Button, Card, CardBody, CardHeader, EmptyState, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { JobStatusBadge } from '@/shared/components/Labels'
import { errorMessage } from '@/shared/api/client'
import { fmtDate } from '@/shared/lib/cn'
import { opLabel } from '@/shared/lib/operations'
import { DiagnosticsActions, JobOutputs, JobWarnings, jobDuration } from './parts'

const isActive = (j?: Job) => j?.status === 'queued' || j?.status === 'running'

const EXTERNAL_KIND: Record<string, string> = { stcx_mcp: '전각도 낙하(stcx)', postprocess: '후처리 예약' }

export function JobPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const job = useQuery({
    queryKey: ['job', id],
    queryFn: () => getJob(id),
    refetchInterval: (q) => (isActive(q.state.data as Job | undefined) ? 2000 : false),
  })
  const j = job.data
  const session = useQuery({ queryKey: ['session', j?.session_id], queryFn: () => getSession(j!.session_id), enabled: !!j?.session_id })
  const cancel = useMutation({
    mutationFn: () => cancelJob(id),
    onSettled: () => { qc.invalidateQueries({ queryKey: ['job', id] }); qc.invalidateQueries({ queryKey: ['jobs', j?.session_id] }) },
  })

  if (job.isLoading) return <div className="p-10 text-center"><Spinner /></div>
  if (job.isError || !j) {
    const notFound = axios.isAxiosError(job.error) && job.error.response?.status === 404
    return (
      <div className="space-y-3">
        <Link to="/jobs" className="text-xs text-muted flex items-center gap-1"><ArrowLeft size={12} aria-hidden /> 작업 목록</Link>
        {notFound
          ? <EmptyState title="작업을 찾을 수 없습니다" hint="지워졌거나 볼 수 있는 범위 밖의 작업입니다." />
          : <QueryError error={job.error} onRetry={() => job.refetch()} what="작업을 불러오지 못했습니다" />}
      </div>
    )
  }

  const mine = session.data ? session.data.mine !== false : false
  const active = isActive(j)
  const dur = jobDuration(j)
  // 다시 돌리기 — 세션의 실행 칸을 같은 오퍼레이션 · 같은 인자로 채워 연다(바로 내지 않는다 — 살펴보고 실행)
  const rerun = () => navigate(`/sessions/${j.session_id}`, { state: { rerun: { operation: j.operation, args: j.args, from: j.id } } })

  return (
    <div className="space-y-4">
      <Link to={j.session_id ? `/sessions/${j.session_id}` : '/jobs'} className="text-xs text-muted flex items-center gap-1">
        <ArrowLeft size={12} aria-hidden /> {session.data?.name ?? j.session_name ?? '세션'}
      </Link>
      <PageHeader
        title={`${j.operation} 작업`}
        desc={opLabel(j.operation)}
        actions={
          <>
            {active && mine && (
              <Button variant="outline" onClick={() => cancel.mutate()} disabled={cancel.isPending}>
                <Ban size={15} aria-hidden /> 취소
              </Button>
            )}
            <Button variant="primary" onClick={rerun} disabled={!mine || j.operation === 'postprocess'}
                    title={!mine ? '공유받은 세션 — 내 세션으로 파일을 가져간 뒤 돌립니다' : j.operation === 'postprocess' ? '후처리 예약은 다시 돌리지 않습니다' : '같은 인자로 실행 칸을 채웁니다'}>
              <RotateCcw size={15} aria-hidden /> 다시 돌리기
            </Button>
          </>
        }
      />
      {cancel.isError && <div role="alert" className="text-xs text-danger whitespace-pre-line">취소 실패: {errorMessage(cancel.error)}</div>}
      {session.data && !mine && (
        <div className="text-xs text-muted">공유받은 세션의 작업입니다 — 보고 내려받을 수 있고, 다시 돌리려면 파일을 내 세션으로 가져가세요.</div>
      )}

      <Card>
        <CardBody className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
          <Info k="상태"><span className="inline-flex items-center gap-2"><JobStatusBadge status={j.status} />{active && <Spinner className="text-primary" />}</span></Info>
          <Info k="오퍼레이션"><code>{j.operation}</code></Info>
          <Info k="세션">{j.session_id ? <Link to={`/sessions/${j.session_id}`} className="text-primary hover:underline">{session.data?.name ?? j.session_name ?? j.session_id}</Link> : '—'}</Info>
          <Info k="낸 때">{fmtDate(j.created_at)}</Info>
          <Info k="시작">{fmtDate(j.started_at)}</Info>
          <Info k="끝">{fmtDate(j.finished_at)}</Info>
          <Info k="걸린 시간">{dur ?? '—'}{active && dur ? ' (도는 중)' : ''}</Info>
          <Info k="종료 코드">{j.exit_code ?? '—'}</Info>
          <Info k="작업 id"><span className="mono text-xs break-all">{j.id}</span></Info>
        </CardBody>
        {j.status === 'running' && (
          <div className="px-4 pb-3">
            <div className="h-1.5 rounded-full bg-bg overflow-hidden" role="progressbar" aria-valuenow={j.progress ?? undefined} aria-valuemin={0} aria-valuemax={100} aria-label="진행">
              <div className="h-full bg-primary transition-all duration-500" style={{ width: `${j.progress ?? 8}%` }} />
            </div>
          </div>
        )}
      </Card>

      {(j.status === 'failed' || !!j.warnings?.length) && (
        <Card>
          <CardHeader className="font-medium text-sm">{j.status === 'failed' ? '실패' : '경고'}</CardHeader>
          <CardBody className="text-sm">
            {j.status === 'failed' && j.error_summary && (
              <pre className="mono text-xs text-danger bg-bg rounded p-2 max-h-48 overflow-auto whitespace-pre-wrap">{j.error_summary}</pre>
            )}
            {j.status === 'failed' && <DiagnosticsActions jobId={j.id} />}
            <JobWarnings job={j} />
          </CardBody>
        </Card>
      )}

      {j.external && <PanelBoundary name="외부 클러스터"><ExternalCard job={j} /></PanelBoundary>}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader className="font-medium text-sm">쓴 인자</CardHeader>
          <CardBody className="space-y-2">
            {Object.keys(j.args ?? {}).length
              ? <pre className="mono text-xs bg-bg rounded p-2 max-h-80 overflow-auto whitespace-pre-wrap">{yaml.dump(j.args, { lineWidth: 120 })}</pre>
              : <div className="text-xs text-muted">인자 없이 돌렸습니다.</div>}
            {j.resolved_cmd && (
              <details className="text-xs">
                <summary className="cursor-pointer text-muted">KooRemapper 엔진에 넘긴 명령</summary>
                {j.resolved_cmd.argv && <pre className="mono bg-bg rounded p-2 mt-1 whitespace-pre-wrap break-all">{j.resolved_cmd.argv.join(' ')}</pre>}
                {!!j.resolved_cmd.written_files?.length && <div className="mt-1 text-muted">쓴 설정 파일: {j.resolved_cmd.written_files.join(', ')}</div>}
                {j.resolved_cmd.error && <div className="mt-1 text-danger">{j.resolved_cmd.error}</div>}
              </details>
            )}
          </CardBody>
        </Card>
        <Card>
          <CardHeader className="font-medium text-sm">산출</CardHeader>
          <CardBody className="text-sm">
            {j.status === 'succeeded'
              ? <PanelBoundary name="산출"><JobOutputs job={j} showEmpty /></PanelBoundary>
              : <div className="text-xs text-muted">{active ? '끝나면 산출 파일이 여기에 보입니다.' : '성공한 작업만 산출 파일이 있습니다.'}</div>}
          </CardBody>
        </Card>
      </div>

      <PanelBoundary name="로그"><LogCard job={j} /></PanelBoundary>
    </div>
  )
}

function Info({ k, children }: { k: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <div className="text-[11px] text-muted">{k}</div>
      <div className="break-words">{children}</div>
    </div>
  )
}

/** 로그 — 도는 동안 3초마다 새로 고침 · 맨 아래에 있으면 따라 내려간다. */
function LogCard({ job }: { job: Job }) {
  const active = isActive(job)
  const logs = useQuery({ queryKey: ['joblogs', job.id], queryFn: () => getJobLogs(job.id), refetchInterval: active ? 3000 : false })
  const box = useRef<HTMLPreElement>(null)
  const stick = useRef(true)
  // 끝나면 한 번 더 받는다(마지막 줄이 빠지지 않게)
  const wasActive = useRef(active)
  useEffect(() => { if (wasActive.current && !active) logs.refetch(); wasActive.current = active }, [active]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const el = box.current
    if (el && stick.current) el.scrollTop = el.scrollHeight
  }, [logs.data])
  return (
    <Card>
      <CardHeader className="flex items-center gap-2">
        <span className="font-medium text-sm">로그</span>
        {active && <span className="text-xs text-muted">도는 동안 3초마다 새로 고칩니다</span>}
        <span className="flex-1" />
        <Button size="sm" variant="ghost" onClick={() => logs.refetch()} disabled={logs.isFetching}>
          <RefreshCw size={13} className={logs.isFetching ? 'animate-spin' : ''} aria-hidden /> 새로 고침
        </Button>
      </CardHeader>
      <CardBody>
        {logs.isLoading ? <Spinner />
          : logs.isError ? <QueryError error={logs.error} onRetry={() => logs.refetch()} what="로그를 불러오지 못했습니다" />
          : (
            <pre ref={box} tabIndex={0} aria-label="작업 로그"
                 onScroll={(e) => { const el = e.currentTarget; stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40 }}
                 className="mono text-xs whitespace-pre-wrap break-all bg-bg rounded p-2 max-h-[28rem] overflow-auto">
              {logs.data || '(로그 없음)'}
            </pre>
          )}
      </CardBody>
    </Card>
  )
}

/** 외부 클러스터 잡(stcx · 후처리 예약) — 클러스터 상태 · 해석 온톨로지 꾸러미 · 이미지 출처 */
function ExternalCard({ job }: { job: Job }) {
  const x = job.external!
  return (
    <Card>
      <CardHeader className="font-medium text-sm flex items-center gap-2"><Server size={14} className="text-primary" aria-hidden /> 외부 클러스터</CardHeader>
      <CardBody className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
        <Info k="종류"><Badge title={x.kind}>{EXTERNAL_KIND[x.kind] ?? x.kind}</Badge></Info>
        <Info k="클러스터 상태"><span className="mono text-xs">{x.cluster_state ?? '—'}</span></Info>
        <Info k="해석 온톨로지 꾸러미">
          {x.ontology ? <span className="text-xs">{x.ontology.state ?? '—'}{x.ontology.why ? ` — ${x.ontology.why}` : ''}</span> : <span className="text-xs text-muted">—</span>}
        </Info>
        {x.images && (
          <div className="sm:col-span-3">
            <details className="text-xs">
              <summary className="cursor-pointer text-muted">이미지 출처(매니페스트가 실어 온 관측)</summary>
              <pre className="mono bg-bg rounded p-2 mt-1 whitespace-pre-wrap break-all">{JSON.stringify(x.images, null, 2)}</pre>
            </details>
          </div>
        )}
      </CardBody>
    </Card>
  )
}

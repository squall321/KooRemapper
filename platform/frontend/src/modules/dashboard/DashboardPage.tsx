// 대시보드 — 지금 볼 것 · 이어서 할 세션 · 최근 작업 · 최근 캠페인 · 대표 업무. 세션이 하나도 없는 사람에게는 시작하는 세 걸음을 먼저 보인다
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, KeyRound, Plus } from 'lucide-react'
import { getAttention, listSessions } from '@/shared/api/endpoints'
import { buttonClass, Card, CardBody, CardHeader, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { JobStatusBadge } from '@/shared/components/Labels'
import { fmtDate } from '@/shared/lib/cn'
import { fmtAgo } from '@/shared/lib/quantity'
import { opLabel } from '@/shared/lib/operations'
import { listMyJobs } from '@/modules/jobs/api'
import { getGuide } from '@/modules/guide/api'
import { GettingStarted } from '@/modules/guide/GettingStarted'
import { listCampaigns } from '@/modules/campaigns/api'
import { SessionRow } from '@/modules/sessions/SessionRow'
import { AttentionPanel } from './AttentionPanel'

export function DashboardPage() {
  const sessions = useQuery({ queryKey: ['sessions', 'recent'], queryFn: () => listSessions({ limit: 6, brief: true }) })
  const attention = useQuery({ queryKey: ['attention'], queryFn: getAttention, refetchInterval: (q) => (q.state.data?.running.length ? 5000 : 60_000) })
  const fresh = sessions.data?.total === 0
  return (
    <div className="space-y-4">
      <PageHeader
        title="대시보드"
        desc="LS-DYNA 덱을 고치고 만들고, 낙하 · 충격 해석 리포트를 판독합니다."
        actions={<Link to="/sessions?new=1" className={buttonClass('primary')}><Plus size={16} aria-hidden /> 새 세션</Link>}
      />
      {fresh ? <PanelBoundary name="처음이라면"><GettingStarted compact /></PanelBoundary> : (
        <>
          <PanelBoundary name="지금 볼 것">
            {attention.isError ? <QueryError error={attention.error} onRetry={() => attention.refetch()} what="지금 볼 것을 모으지 못했습니다" />
              : attention.data ? <AttentionPanel data={attention.data} /> : <Card><CardBody><Spinner /></CardBody></Card>}
          </PanelBoundary>
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
            <PanelBoundary name="최근 세션">
              <Panel title="최근 세션" total={sessions.data?.total} to="/sessions">
                {sessions.isLoading ? <CardBody><Spinner /></CardBody>
                  : sessions.isError ? <CardBody><QueryError error={sessions.error} onRetry={() => sessions.refetch()} what="세션 목록을 불러오지 못했습니다" /></CardBody>
                  : <ul className="divide-y divide-border">{sessions.data?.items.map((s) => <li key={s.id}><SessionRow s={s} /></li>)}</ul>}
              </Panel>
            </PanelBoundary>
            <div className="space-y-4">
              <PanelBoundary name="최근 작업"><RecentJobs /></PanelBoundary>
              <PanelBoundary name="최근 캠페인"><RecentCampaigns /></PanelBoundary>
            </div>
          </div>
        </>
      )}
      <PanelBoundary name="대표 업무"><Workflows /></PanelBoundary>
      <p className="text-xs text-muted flex items-center gap-1.5">
        <KeyRound size={12} aria-hidden /> Claude 에서도 같은 일을 하려면 <Link to="/tokens" className="text-primary hover:underline">MCP / Claude 연결</Link>
      </p>
    </div>
  )
}

function Panel({ title, total, to, more = '전체 보기', children }: { title: string; total?: number; to: string; more?: string; children: ReactNode }) {
  return (
    <Card className="overflow-hidden">
      <CardHeader className="flex items-center gap-2">
        <h2 className="text-base font-semibold">{title}</h2>
        {total != null && <span className="text-sm text-muted">{total.toLocaleString()}</span>}
        <Link to={to} className="ml-auto text-xs text-primary flex items-center gap-1">{more} <ArrowRight size={12} aria-hidden /></Link>
      </CardHeader>
      {children}
    </Card>
  )
}

function RecentJobs() {
  const jobs = useQuery({
    queryKey: ['my-jobs', 'recent'],
    queryFn: () => listMyJobs({ limit: 6 }),
    refetchInterval: (q) => (q.state.data?.items.some((j) => j.status === 'queued' || j.status === 'running') ? 5000 : false),
  })
  return (
    <Panel title="최근 작업" total={jobs.data?.total} to="/jobs">
      {jobs.isLoading ? <CardBody><Spinner /></CardBody>
        : jobs.isError ? <CardBody><QueryError error={jobs.error} onRetry={() => jobs.refetch()} what="작업 목록을 불러오지 못했습니다" /></CardBody>
        : !jobs.data?.items.length ? <CardBody className="text-sm text-muted">아직 낸 작업이 없습니다. 세션의 「실행」 에서 오퍼레이션을 고르십시오.</CardBody>
        : (
          <ul className="divide-y divide-border">
            {jobs.data.items.map((j) => (
              <li key={j.id}>
                <Link to={`/jobs/${j.id}`} className="block px-4 py-2.5 hover:bg-soft">
                  <span className="flex items-center gap-2 text-sm"><span className="mono truncate font-medium">{j.operation}</span><span className="flex-1" /><JobStatusBadge status={j.status} /></span>
                  <span className="block truncate text-[13px] text-muted">{opLabel(j.operation)}</span>
                  <span className="block truncate text-xs text-muted">{j.session_name} · <span title={fmtDate(j.created_at)}>{fmtAgo(j.created_at)}</span></span>
                </Link>
              </li>
            ))}
          </ul>
        )}
    </Panel>
  )
}

function RecentCampaigns() {
  const camps = useQuery({ queryKey: ['campaigns', 'recent'], queryFn: () => listCampaigns({ limit: 4, offset: 0 }) })
  return (
    <Panel title="최근 캠페인" total={camps.data?.total} to="/campaigns">
      {camps.isLoading ? <CardBody><Spinner /></CardBody>
        : camps.isError ? <CardBody><QueryError error={camps.error} onRetry={() => camps.refetch()} what="캠페인 목록을 불러오지 못했습니다" /></CardBody>
        : !camps.data?.campaigns.length ? (
          <CardBody className="text-sm text-muted">여러 런(각도 · 위치)의 리포트를 묶어 각도 분석과 기준값 판정을 합니다. <Link to="/campaigns?new=1" className="text-primary hover:underline">새 캠페인</Link></CardBody>
        ) : (
          <ul className="divide-y divide-border">
            {camps.data.campaigns.map((c) => (
              <li key={c.campaign_id}>
                <Link to={`/campaigns/${c.campaign_id}`} className="block px-4 py-2.5 hover:bg-soft">
                  <span className="block truncate text-sm font-medium">{c.name}</span>
                  <span className="block truncate text-xs text-muted">{[c.project && `${c.project}${c.dev_rev ? ` ${c.dev_rev}` : ''}`, `런 ${c.runs_listed ?? 0}개`, fmtAgo(c.created_at)].filter(Boolean).join(' · ')}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
    </Panel>
  )
}

function Workflows() {
  const guide = useQuery({ queryKey: ['guide'], queryFn: getGuide, staleTime: 600_000 })
  return (
    <Panel title="대표 업무" to="/guide" more="길잡이">
      <CardBody>
        {guide.isLoading ? <Spinner />
          : guide.isError ? <QueryError error={guide.error} onRetry={() => guide.refetch()} what="대표 업무 표를 불러오지 못했습니다" />
          : (
            <ul className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              {guide.data!.workflows.map((w) => (
                <li key={w.key}>
                  <Link to={`/guide#${w.key}`} className="block h-full rounded-lg border border-border p-3 hover:border-edge hover:bg-soft">
                    <div className="text-sm font-medium">{w.title}</div>
                    <div className="text-xs text-muted line-clamp-2 mt-0.5">{w.purpose}</div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
      </CardBody>
    </Panel>
  )
}

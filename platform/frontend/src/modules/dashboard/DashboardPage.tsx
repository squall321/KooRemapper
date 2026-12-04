// 대시보드 — 처음이라면(세 걸음) · 최근 세션 · 최근 작업(세션을 건너) · 최근 캠페인 · 대표 업무(길잡이). MCP / Claude 연결은 곁가지 링크로만
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, BookOpen, FolderOpen, KeyRound, ListChecks, Plus, Target } from 'lucide-react'
import { listSessions } from '@/shared/api/endpoints'
import { buttonClass, Card, CardBody, CardHeader, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { JobStatusBadge } from '@/shared/components/Labels'
import { fmtDate } from '@/shared/lib/cn'
import { opLabel } from '@/shared/lib/operations'
import { listMyJobs } from '@/modules/jobs/api'
import { getGuide } from '@/modules/guide/api'
import { GettingStarted } from '@/modules/guide/GettingStarted'
import { listCampaigns } from '@/modules/campaigns/api'

export function DashboardPage() {
  return (
    <div className="space-y-4">
      <PageHeader
        title="대시보드"
        desc="DynaForge — LS-DYNA K파일 덱을 고치고 만들고, 낙하 · 충격 해석 리포트를 판독합니다."
        actions={<Link to="/sessions?new=1" className={buttonClass('primary')}><Plus size={16} aria-hidden /> 새 세션</Link>}
      />
      <PanelBoundary name="처음이라면"><GettingStarted compact /></PanelBoundary>
      <div className="grid gap-4 lg:grid-cols-2">
        <PanelBoundary name="최근 세션"><RecentSessions /></PanelBoundary>
        <PanelBoundary name="최근 작업"><RecentJobs /></PanelBoundary>
      </div>
      <PanelBoundary name="최근 캠페인"><RecentCampaigns /></PanelBoundary>
      <PanelBoundary name="대표 업무"><Workflows /></PanelBoundary>
      <p className="text-xs text-muted flex items-center gap-1.5">
        <KeyRound size={12} aria-hidden /> Claude 에서도 같은 일을 하려면 <Link to="/tokens" className="text-primary hover:underline">MCP / Claude 연결</Link>
      </p>
    </div>
  )
}

function RecentSessions() {
  const sessions = useQuery({ queryKey: ['sessions', 'recent'], queryFn: () => listSessions({ limit: 6 }) })
  return (
    <Card className="h-full">
      <CardHeader className="flex items-center gap-2">
        <FolderOpen size={14} className="text-primary" aria-hidden />
        <h2 className="font-medium text-sm">최근 세션</h2>
        {sessions.data && <span className="text-xs text-muted">전체 {sessions.data.total}</span>}
        <Link to="/sessions" className="ml-auto text-xs text-primary flex items-center gap-1">전체 보기 <ArrowRight size={12} aria-hidden /></Link>
      </CardHeader>
      <CardBody>
        {sessions.isLoading ? <Spinner />
          : sessions.isError ? <QueryError error={sessions.error} onRetry={() => sessions.refetch()} what="세션 목록을 불러오지 못했습니다" />
          : !sessions.data?.items.length ? (
            <p className="text-sm text-muted">세션이 없습니다. <Link to="/sessions?new=1" className="text-primary">새로 만들기</Link></p>
          ) : (
            <ul className="divide-y divide-border">
              {sessions.data.items.map((s) => (
                <li key={s.id}>
                  <Link to={`/sessions/${s.id}`} className="flex items-center justify-between gap-2 py-2 text-sm hover:text-primary">
                    <span className="truncate">{s.name}{s.mine === false && <span className="text-xs text-muted"> · 공유받음</span>}</span>
                    <span className="shrink-0 text-xs text-muted">{s.file_count ?? 0} 파일 · {fmtDate(s.updated_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
      </CardBody>
    </Card>
  )
}

function RecentJobs() {
  const jobs = useQuery({
    queryKey: ['my-jobs', 'recent'],
    queryFn: () => listMyJobs({ limit: 8 }),
    refetchInterval: (q) => (q.state.data?.items.some((j) => j.status === 'queued' || j.status === 'running') ? 5000 : false),
  })
  return (
    <Card className="h-full">
      <CardHeader className="flex items-center gap-2">
        <ListChecks size={14} className="text-primary" aria-hidden />
        <h2 className="font-medium text-sm">최근 작업</h2>
        {jobs.data && <span className="text-xs text-muted">전체 {jobs.data.total}</span>}
        <Link to="/jobs" className="ml-auto text-xs text-primary flex items-center gap-1">전체 보기 <ArrowRight size={12} aria-hidden /></Link>
      </CardHeader>
      <CardBody>
        {jobs.isLoading ? <Spinner />
          : jobs.isError ? <QueryError error={jobs.error} onRetry={() => jobs.refetch()} what="작업 목록을 불러오지 못했습니다" />
          : !jobs.data?.items.length ? <p className="text-sm text-muted">아직 낸 작업이 없습니다.</p>
          : (
            <ul className="divide-y divide-border">
              {jobs.data.items.map((j) => (
                <li key={j.id} className="flex items-center gap-2 py-2 text-sm">
                  <JobStatusBadge status={j.status} />
                  <Link to={`/jobs/${j.id}`} className="mono hover:text-primary hover:underline" title={opLabel(j.operation)}>{j.operation}</Link>
                  <span className="truncate text-xs text-muted flex-1">{j.session_name}</span>
                  <span className="shrink-0 text-xs text-muted">{fmtDate(j.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
      </CardBody>
    </Card>
  )
}

function RecentCampaigns() {
  const camps = useQuery({ queryKey: ['campaigns', 'recent'], queryFn: () => listCampaigns({ limit: 5, offset: 0 }) })
  return (
    <Card>
      <CardHeader className="flex items-center gap-2">
        <Target size={14} className="text-primary" aria-hidden />
        <h2 className="font-medium text-sm">최근 캠페인</h2>
        {camps.data && <span className="text-xs text-muted">전체 {camps.data.total}</span>}
        <Link to="/campaigns" className="ml-auto text-xs text-primary flex items-center gap-1">전체 보기 <ArrowRight size={12} aria-hidden /></Link>
      </CardHeader>
      <CardBody>
        {camps.isLoading ? <Spinner />
          : camps.isError ? <QueryError error={camps.error} onRetry={() => camps.refetch()} what="캠페인 목록을 불러오지 못했습니다" />
          : !camps.data?.campaigns.length ? (
            <p className="text-sm text-muted">캠페인이 없습니다 — 여러 런(각도 · 위치)의 리포트를 묶어 건강 · 각도 분석 · 기준값 판정을 하려면 <Link to="/campaigns?new=1" className="text-primary">새 캠페인</Link>.</p>
          ) : (
            <ul className="divide-y divide-border">
              {camps.data.campaigns.map((c) => (
                <li key={c.campaign_id}>
                  <Link to={`/campaigns/${c.campaign_id}`} className="flex items-center justify-between gap-2 py-2 text-sm hover:text-primary">
                    <span className="truncate">{c.name}{c.project ? <span className="text-xs text-muted"> · {c.project}{c.dev_rev ? ` ${c.dev_rev}` : ''}</span> : null}</span>
                    <span className="shrink-0 text-xs text-muted">런 {c.runs_listed ?? 0} · {fmtDate(c.created_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
      </CardBody>
    </Card>
  )
}

function Workflows() {
  const guide = useQuery({ queryKey: ['guide'], queryFn: getGuide, staleTime: 600_000 })
  return (
    <Card>
      <CardHeader className="flex items-center gap-2">
        <BookOpen size={14} className="text-primary" aria-hidden />
        <h2 className="font-medium text-sm">대표 업무</h2>
        <Link to="/guide" className="ml-auto text-xs text-primary flex items-center gap-1">길잡이 <ArrowRight size={12} aria-hidden /></Link>
      </CardHeader>
      <CardBody>
        {guide.isLoading ? <Spinner />
          : guide.isError ? <QueryError error={guide.error} onRetry={() => guide.refetch()} what="대표 업무 표를 불러오지 못했습니다" />
          : (
            <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {guide.data!.workflows.map((w) => (
                <li key={w.key}>
                  <Link to={`/guide#${w.key}`} className="block h-full rounded-md border border-border p-3 hover:border-primary">
                    <div className="text-sm font-medium">{w.title}</div>
                    <div className="text-xs text-muted line-clamp-2 mt-0.5">{w.purpose}</div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
      </CardBody>
    </Card>
  )
}

// 세션 화면 — 왼쪽에 다른 세션, 오른쪽에 머리(이름 · 어디서 왔나 · 과제)와 갈래(개요 · 파일 · 실행 · 비교 · 개정 · 리포트)
import { useEffect, useState } from 'react'
import axios from 'axios'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, GitFork, Users, Wand2, Workflow } from 'lucide-react'
import { getSession, listReports } from '@/shared/api/endpoints'
import type { SessionDetail } from '@/shared/api/types'
import { Card, CardBody, CardHeader, EmptyState, Spinner } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'
import { Tabs, type TabDef } from '@/shared/components/Tabs'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { usePageTitle } from '@/shared/lib/title'
import { OpForm, type OpRequest } from '@/modules/opeditor/OpForm'
import { ComparePanel } from './ComparePanel'
import { firstDeck, isPressfitFile } from './decks'
import { DesignIterationPanel } from './DesignIterationPanel'
import { FilePanel } from './FilePanel'
import { JobPanel } from './JobPanel'
import { OverviewTab } from './OverviewTab'
import { PressfitPanel } from './PressfitPanel'
import { ReportsPanel } from './ReportsPanel'
import { RevisionFollowPanel } from './RevisionFollowPanel'
import { SessionActionButtons, SessionEditor } from './SessionActions'
import { SessionRail } from './SessionRail'
import { SessionSubjectPanel } from './SessionSubjectPanel'
import { SetDeckPanel } from './SetDeckPanel'
import { VisibilityControl } from './sharing'
import { useUpload } from './useUpload'

export function SessionDetailPage() {
  const { id = '' } = useParams()
  const session = useQuery({ queryKey: ['session', id], queryFn: () => getSession(id) })

  if (session.isLoading) return <div className="p-10 text-center"><Spinner /></div>
  // 404 는 「없다(또는 볼 수 없다)」, 그 밖의 실패는 못 읽은 것이다 — 둘을 같은 글로 내지 않는다
  if (session.isError || !session.data) {
    const notFound = axios.isAxiosError(session.error) && session.error.response?.status === 404
    return (
      <div className="space-y-3">
        <BackLink />
        {notFound
          ? <EmptyState title="세션을 찾을 수 없습니다" hint="지워졌거나 볼 수 있는 범위 밖의 세션입니다." />
          : <QueryError error={session.error} onRetry={() => session.refetch()} what="세션을 불러오지 못했습니다" />}
      </div>
    )
  }
  return (
    <div className="xl:grid xl:grid-cols-[272px_minmax(0,1fr)] xl:gap-6">
      <PanelBoundary name="다른 세션"><SessionRail current={session.data} /></PanelBoundary>
      <SessionView key={id} session={session.data} />
    </div>
  )
}

const BackLink = () => <Link to="/sessions" className="mb-2 flex w-fit items-center gap-1 text-xs text-muted hover:text-fg xl:hidden"><ArrowLeft size={12} aria-hidden /> 세션 목록</Link>

function SessionView({ session }: { session: SessionDetail }) {
  const id = session.id
  usePageTitle(session.name)
  const files = session.files ?? []
  // 공유받은 남의 세션(같은 그룹 공유 · 보기) — 파일 · 작업 결과 · 리포트는 보고 내려받고, 파일은 내 세션으로 가져간다. 실행 · 취소 ·
  // 고치기 · 지우기는 서버가 주인에게만 연다(404) — 그 단추는 그리지 않는다.
  const mine = session.mine !== false
  const own = useUpload(id)
  const upload = mine ? own : undefined
  const [editing, setEditing] = useState(false)
  const reports = useQuery({ queryKey: ['reports', id], queryFn: () => listReports(id) })

  // 실행 폼을 채우라는 요청 — 다시 돌리기(작업 화면 → 여기 · 주소의 state) 와 카탈로그의 「이 세션에서 돌리기」(?op=…&example=1).
  // 바로 내지 않는다(살펴보고 실행). state 와 example 은 한 번 쓰고 비운다(새로 고침 · 뒤로 가기로 다시 채우지 않게) — ?op= 는 남는다.
  const location = useLocation()
  const navigate = useNavigate()
  const [search, setSearch] = useSearchParams()
  const [request, setRequest] = useState<OpRequest | null>(null)
  useEffect(() => {
    const r = (location.state as { rerun?: { operation: string; args: Record<string, unknown>; from?: string } } | null)?.rerun
    if (r) {
      setRequest({ op: r.operation, args: r.args ?? {}, rerunFrom: r.from ?? '', nonce: Date.now() })
      navigate(`${location.pathname}?op=${encodeURIComponent(r.operation)}`, { replace: true, state: null })
      return
    }
    const op = search.get('op')
    if (op && (!request || request.op !== op)) {
      setRequest({ op, example: search.get('example') === '1', nonce: Date.now() })
      if (search.has('example')) { const next = new URLSearchParams(search); next.delete('example'); setSearch(next, { replace: true }) }
    }
  }, [location.state, search]) // eslint-disable-line react-hooks/exhaustive-deps
  // 폼에서 오퍼레이션을 고르면 주소의 ?op= 를 맞춘다(새로 고침 · 링크로 같은 오퍼레이션을 연다)
  const onOpChange = (op: string) => {
    const next = new URLSearchParams(search)
    if (op) next.set('op', op); else next.delete('op')
    next.set('tab', 'run')                     // ?op= 만 있는 링크로 왔을 때 고른 것을 비워도 이 갈래에 남는다
    next.delete('example')
    setRequest((cur) => (cur ? { ...cur, op } : cur))
    setSearch(next, { replace: true })
  }

  // 갈래 — 주소의 ?tab= 가 먼저다. 없으면 #subject(자동 파이프라인 「고칠 곳」)는 개정, ?op= 는 실행, 그 밖은 개요
  const tab = search.get('tab') ?? (location.hash === '#subject' ? 'revision' : mine && search.get('op') ? 'run' : 'overview')
  const go = (key: string, op?: string) => {
    const next = new URLSearchParams(search)
    next.set('tab', key)
    if (op) next.set('op', op)
    navigate({ pathname: location.pathname, search: `?${next}` }, { replace: true })
  }

  // 세트 상세 — 켠 덱이면 자리의 표가 넓어 맨 위에 놓고, 아니면 지을 때 쓰는 칸만 아래에 둔다
  const setOn = session.derived_from?.kind === 'setdeck' || files.some((f) => f.filename.endsWith('.setdeck.json'))
  const setPanel = <PanelBoundary name="세트 상세"><SetDeckPanel session={session} /></PanelBoundary>

  const tabs: TabDef[] = [
    { key: 'overview', label: '개요', panel: <PanelBoundary name="개요"><OverviewTab session={session} upload={upload} go={go} /></PanelBoundary> },
    { key: 'files', label: '파일', count: files.length, panel: <PanelBoundary name="파일"><FilePanel sessionId={id} files={files} upload={upload} mainId={session.main_deck?.file_id} /></PanelBoundary> },
    mine
      ? { key: 'run', label: '실행', panel: (
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
            <Card>
              <CardHeader className="flex items-center gap-2 text-sm font-semibold"><Wand2 size={14} className="text-primary" aria-hidden /> 오퍼레이션 실행</CardHeader>
              <CardBody><PanelBoundary name="오퍼레이션 실행"><OpForm sessionId={id} files={files} deckId={firstDeck(session).file?.id} request={request} onOpChange={onOpChange} /></PanelBoundary></CardBody>
            </Card>
            <PanelBoundary name="작업 이력"><JobPanel sessionId={id} /></PanelBoundary>
          </div>) }
      : { key: 'run', label: '작업', panel: <PanelBoundary name="작업 이력"><JobPanel sessionId={id} readOnly /></PanelBoundary> },
    ...(files.length ? [{ key: 'compare', label: '비교', panel: <PanelBoundary name="덱 비교"><ComparePanel session={session} files={files} /></PanelBoundary> }] : []),
    ...(files.some(isPressfitFile) ? [{ key: 'pressfit', label: '억지끼움', panel: <PanelBoundary name="억지끼움"><PressfitPanel session={session} files={files} readOnly={!mine} /></PanelBoundary> }] : []),
    { key: 'revision', label: mine ? '과제 · 개정' : '개정', panel: (
      <div className="grid items-start gap-4 lg:grid-cols-2">
        {setOn && <div className="lg:col-span-2">{setPanel}</div>}
        <div className="space-y-4">
          {mine && <PanelBoundary name="과제 · 개발 단계"><SessionSubjectPanel session={session} /></PanelBoundary>}
          <PanelBoundary name="개정 따라가기"><RevisionFollowPanel session={session} files={files} readOnly={!mine} /></PanelBoundary>
          {!setOn && firstDeck(session).file && setPanel}
        </div>
        {mine && <PanelBoundary name="설계 반복"><DesignIterationPanel sessionId={id} files={files} /></PanelBoundary>}
      </div>) },
    { key: 'reports', label: '리포트', count: reports.data?.length, panel: <PanelBoundary name="리포트"><ReportsPanel sessionId={id} files={files} readOnly={!mine} /></PanelBoundary> },
  ]

  return (
    <div className="min-w-0">
      <BackLink />
      <header className="mb-4 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1 basis-80">
          <h1 className="break-words text-2xl font-bold leading-tight">{session.name}</h1>
          {session.description && <p className="mt-1 max-w-3xl whitespace-pre-line text-sm text-muted">{session.description}</p>}
          <Origin session={session} />
        </div>
        {mine && (
          <div className="flex flex-wrap items-start justify-end gap-3">
            <VisibilityControl session={session} />
            <SessionActionButtons session={session} onEdit={() => setEditing(true)} />
          </div>
        )}
      </header>
      {editing && <SessionEditor key={id} session={session} onClose={() => setEditing(false)} />}
      {!mine && <SharedNote session={session} />}
      <Tabs id="session" label="세션 보기" tabs={tabs} value={tab} onChange={(k) => go(k)} />
    </div>
  )
}

/** 어디서 온 덱인가 · 어느 과제인가 — 이름으로 잇는다(원본을 볼 수 없으면 이름 대신 그렇다고 말한다). */
function Origin({ session }: { session: SessionDetail }) {
  const d = session.derived_from
  const src = useQuery({ queryKey: ['session', d?.session_id], queryFn: () => getSession(d!.session_id), enabled: !!d, retry: false, staleTime: 60_000 })
  if (!d && !session.task_key) return null
  const how = !d ? '' : d.kind === 'app' ? `${d.app}에서 고침${d.item || d.revision ? `(${[d.item, d.revision].filter(Boolean).join(' · ')})` : ''}` : d.kind === 'variant' ? '일괄 후보에서 고름' : d.kind === 'setdeck' ? '자리마다 상세를 켬' : '개정으로 이월'
  return (
    <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-muted">
      {d && (
        <span className="inline-flex min-w-0 flex-wrap items-center gap-1.5">
          <GitFork size={13} className="text-primary" aria-hidden />
          {src.data ? <Link to={`/sessions/${d.session_id}`} className="font-medium text-primary hover:underline">{src.data.name}</Link> : <span>{src.isLoading ? '원본 세션' : '볼 수 없는 원본 세션'}</span>}
          <ArrowRight size={12} aria-hidden /> <span>{how}</span> <ArrowRight size={12} aria-hidden /> <span className="text-fg">이 세션</span>
        </span>
      )}
      {session.task_key && <span className="inline-flex items-center gap-1.5" title="허브 과제 · 개발 단계"><Workflow size={13} aria-hidden /> {session.task_key}{session.dev_rev ? ` · ${session.dev_rev}` : ''}</span>}
    </div>
  )
}

function SharedNote({ session }: { session: SessionDetail }) {
  const owner = session.owner
  return (
    <div className="mb-4 flex gap-2.5 rounded-xl border border-edge bg-soft px-4 py-3 text-[13px]">
      <Users size={16} className="mt-0.5 shrink-0 text-primary" aria-hidden />
      <div>
        <div className="font-medium">공유받은 세션 — 주인 {owner?.display_name || owner?.email || '?'}{owner?.display_name ? ` (${owner.email})` : ''}</div>
        <div className="text-muted">파일 · 작업 결과 · 리포트를 보고 내려받을 수 있습니다. 고치거나 돌리려면 파일을 내 세션으로 가져가십시오.</div>
      </div>
    </div>
  )
}

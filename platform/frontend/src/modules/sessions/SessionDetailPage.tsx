import { useEffect, useRef, useState } from 'react'
import axios from 'axios'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Users, Wand2 } from 'lucide-react'
import { getSession } from '@/shared/api/endpoints'
import { Card, CardBody, CardHeader, EmptyState, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { FilePanel } from './FilePanel'
import { JobPanel } from './JobPanel'
import { ComparePanel } from './ComparePanel'
import { ReportsPanel } from './ReportsPanel'
import { SessionSubjectPanel } from './SessionSubjectPanel'
import { RevisionFollowPanel } from './RevisionFollowPanel'
import { DesignIterationPanel } from './DesignIterationPanel'
import { VisibilityControl } from './sharing'
import { SessionActionButtons, SessionEditor } from './SessionActions'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { OpForm, type OpRequest } from '@/modules/opeditor/OpForm'

export function SessionDetailPage() {
  const { id = '' } = useParams()
  const session = useQuery({ queryKey: ['session', id], queryFn: () => getSession(id) })

  // 실행 폼을 채우라는 요청 — 다시 돌리기(작업 화면 → 여기 · 주소의 state) 와 카탈로그의 「이 세션에서 돌리기」(?op=…&example=1).
  // 바로 내지 않는다(살펴보고 실행). state 와 example 은 한 번 쓰고 비운다(새로 고침 · 뒤로 가기로 다시 채우지 않게) — ?op= 는 남는다.
  const location = useLocation()
  const navigate = useNavigate()
  const [search, setSearch] = useSearchParams()
  const formRef = useRef<HTMLDivElement>(null)
  const [request, setRequest] = useState<OpRequest | null>(null)
  const [editing, setEditing] = useState(false)
  useEffect(() => {
    const r = (location.state as { rerun?: { operation: string; args: Record<string, unknown>; from?: string } } | null)?.rerun
    if (r) {
      setRequest({ op: r.operation, args: r.args ?? {}, rerunFrom: r.from ?? '', nonce: Date.now() })
      navigate(`${location.pathname}?op=${encodeURIComponent(r.operation)}`, { replace: true, state: null })
      setTimeout(() => formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50)
      return
    }
    const op = search.get('op')
    if (op && (!request || request.op !== op)) {
      setRequest({ op, example: search.get('example') === '1', nonce: Date.now() })
      if (search.has('example')) { const next = new URLSearchParams(search); next.delete('example'); setSearch(next, { replace: true }) }
      if (search.get('example') === '1') setTimeout(() => formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50)
    }
  }, [location.state, search]) // eslint-disable-line react-hooks/exhaustive-deps
  // 폼에서 오퍼레이션을 고르면 주소의 ?op= 를 맞춘다(새로 고침 · 링크로 같은 오퍼레이션을 연다)
  const onOpChange = (op: string) => {
    const next = new URLSearchParams(search)
    if (op) next.set('op', op); else next.delete('op')
    next.delete('example')
    setRequest((cur) => (cur ? { ...cur, op } : cur))
    setSearch(next, { replace: true })
  }

  // 주소의 #subject(자동 파이프라인 「고칠 곳」 링크) — 세션을 받은 뒤 그 칸으로 내려간다
  const loaded = !!session.data
  useEffect(() => {
    if (loaded && location.hash === '#subject') setTimeout(() => document.getElementById('subject')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50)
  }, [loaded, location.hash])

  if (session.isLoading) return <div className="p-10 text-center"><Spinner /></div>
  // 404 는 「없다(또는 볼 수 없다)」, 그 밖의 실패는 못 읽은 것이다 — 둘을 같은 글로 내지 않는다
  if (session.isError || !session.data) {
    const notFound = axios.isAxiosError(session.error) && session.error.response?.status === 404
    return (
      <div className="space-y-3">
        <Link to="/sessions" className="text-xs text-muted flex items-center gap-1"><ArrowLeft size={12} /> 세션 목록</Link>
        {notFound
          ? <EmptyState title="세션을 찾을 수 없습니다" hint="지워졌거나 볼 수 있는 범위 밖의 세션입니다." />
          : <QueryError error={session.error} onRetry={() => session.refetch()} what="세션을 불러오지 못했습니다" />}
      </div>
    )
  }

  const files = session.data.files ?? []
  // 공유받은 남의 세션(같은 그룹 공유 · 보기) — 파일 · 작업 결과 · 리포트는 보고 내려받고, 파일은 내 세션으로 가져간다. 실행 · 취소 ·
  // 고치기 · 지우기는 서버가 주인에게만 연다(404) — 그 단추는 그리지 않는다.
  const mine = session.data.mine !== false
  const owner = session.data.owner

  if (!mine) {
    return (
      <div>
        <Link to="/sessions" className="text-xs text-muted flex items-center gap-1 mb-2"><ArrowLeft size={12} /> 세션 목록</Link>
        <PageHeader title={session.data.name} desc={session.data.description ?? `${files.length}개 파일`} />
        <Card className="mb-4">
          <CardBody className="text-xs flex gap-2">
            <Users size={14} className="text-primary shrink-0 mt-0.5" />
            <div className="space-y-0.5">
              <div className="font-medium">공유받은 세션 — 주인 {owner?.display_name || owner?.email || '?'}{owner?.display_name ? ` (${owner.email})` : ''}</div>
              <div className="text-muted">파일 · 작업 결과 · 리포트를 보고 내려받고, 파일은 내 세션으로 가져갈 수 있습니다. 오퍼레이션 실행 · 고치기 · 지우기는 주인만 — 돌리려면 가져간 내 세션에서.</div>
            </div>
          </CardBody>
        </Card>
        <div className="grid lg:grid-cols-2 gap-4">
          <div className="space-y-4">
            <PanelBoundary name="파일"><FilePanel sessionId={id} files={files} readOnly /></PanelBoundary>
            <PanelBoundary name="개정 따라가기"><RevisionFollowPanel session={session.data} files={files} readOnly /></PanelBoundary>
            {files.length > 0 && <PanelBoundary name="덱 비교"><ComparePanel key={id} session={session.data} files={files} /></PanelBoundary>}
          </div>
          <PanelBoundary name="작업 이력"><JobPanel sessionId={id} readOnly /></PanelBoundary>
        </div>
        <div className="mt-4">
          <PanelBoundary name="리포트"><ReportsPanel sessionId={id} files={files} readOnly /></PanelBoundary>
        </div>
      </div>
    )
  }

  return (
    <div>
      <Link to="/sessions" className="text-xs text-muted flex items-center gap-1 mb-2"><ArrowLeft size={12} /> 세션 목록</Link>
      <PageHeader title={session.data.name} desc={session.data.description ?? `${files.length}개 파일`}
                  actions={<div className="flex flex-wrap items-start gap-3">
                    <SessionActionButtons session={session.data} onEdit={() => setEditing(true)} />
                    <VisibilityControl session={session.data} />
                  </div>} />
      {editing && <SessionEditor key={session.data.id} session={session.data} onClose={() => setEditing(false)} />}

      <div className="grid lg:grid-cols-2 gap-4">
        <div className="space-y-4">
          <div id="subject" className="scroll-mt-4"><PanelBoundary name="과제 · 개발 단계"><SessionSubjectPanel session={session.data} /></PanelBoundary></div>
          <PanelBoundary name="파일"><FilePanel sessionId={id} files={files} /></PanelBoundary>
          <PanelBoundary name="개정 따라가기"><RevisionFollowPanel session={session.data} files={files} /></PanelBoundary>
          <PanelBoundary name="설계 반복"><DesignIterationPanel sessionId={id} files={files} /></PanelBoundary>
          {files.length > 0 && <PanelBoundary name="덱 비교"><ComparePanel key={id} session={session.data} files={files} /></PanelBoundary>}
          <PanelBoundary name="작업 이력"><JobPanel sessionId={id} /></PanelBoundary>
        </div>

        <Card className="self-start" ref={formRef}>
          <CardHeader className="font-medium text-sm flex items-center gap-2"><Wand2 size={14} className="text-primary" aria-hidden /> 오퍼레이션 실행</CardHeader>
          <CardBody>
            <PanelBoundary name="오퍼레이션 실행"><OpForm sessionId={id} files={files} request={request} onOpChange={onOpChange} /></PanelBoundary>
          </CardBody>
        </Card>
      </div>

      {/* 리포트는 2열 그리드 밖에 둔다 — 방향 산포·시계열은 폭이 곧 가독성이라,
          431px 컬럼에 넣으면 케이스 키와 방향 라벨이 전부 잘린다(실측). */}
      <div className="mt-4">
        <PanelBoundary name="리포트"><ReportsPanel sessionId={id} files={files} /></PanelBoundary>
      </div>
    </div>
  )
}

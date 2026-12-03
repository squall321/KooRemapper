import { useEffect, useMemo, useRef, useState } from 'react'
import axios from 'axios'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Play, Users, Wand2 } from 'lucide-react'
import { createJob, getOperation, getSession, listOperations } from '@/shared/api/endpoints'
import type { OperationDetail } from '@/shared/api/types'
import { Badge, Button, Card, CardBody, CardHeader, EmptyState, Select, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { errorMessage } from '@/shared/api/client'
import { QueryError } from '@/shared/components/QueryError'
import { FilePanel } from './FilePanel'
import { JobPanel } from './JobPanel'
import { ComparePanel } from './ComparePanel'
import { ReportsPanel } from './ReportsPanel'
import { SessionSubjectPanel } from './SessionSubjectPanel'
import { VisibilityControl } from './sharing'
import { SessionActionButtons, SessionEditor } from './SessionActions'
import { SchemaForm, type ArgValues } from './SchemaForm'
import { OptionReference } from '@/modules/operations/OptionReference'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { CAT_LABEL, groupOps, opLabel } from '@/shared/lib/operations'
import { InvocationBadges } from '@/shared/components/Labels'

export function SessionDetailPage() {
  const { id = '' } = useParams()
  const qc = useQueryClient()
  const session = useQuery({ queryKey: ['session', id], queryFn: () => getSession(id) })
  const ops = useQuery({ queryKey: ['operations'], queryFn: listOperations })

  const [opName, setOpName] = useState('')
  const opDetail = useQuery<OperationDetail>({
    queryKey: ['operation', opName], queryFn: () => getOperation(opName), enabled: !!opName,
  })
  const [args, setArgs] = useState<ArgValues>({})
  const [err, setErr] = useState<string | null>(null)
  const [formKey, setFormKey] = useState(0)  // bump to remount SchemaForm (re-init YAML editors)

  const run = useMutation({
    mutationFn: () => createJob(id, opName, args),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ['jobs', id] }) },
    onError: (e) => setErr(errorMessage(e)),
  })

  const grouped = useMemo(() => groupOps(ops.data ?? []), [ops.data])

  function selectOp(name: string) {
    setRerunFrom(null)
    setOpName(name)
    setArgs({})
    setErr(null)
    setFormKey((k) => k + 1)
  }
  function fillExample() {
    if (opDetail.data) { setArgs(opDetail.data.example.args as ArgValues); setFormKey((k) => k + 1) }
  }

  // 다시 돌리기(작업 화면 → 여기) — 같은 오퍼레이션 · 같은 인자로 칸을 채운다. 바로 내지 않는다(살펴보고 실행).
  // 주소의 state 는 한 번 쓰고 비운다(새로 고침 · 뒤로 가기로 다시 채우지 않게).
  const location = useLocation()
  const navigate = useNavigate()
  const formRef = useRef<HTMLDivElement>(null)
  const [rerunFrom, setRerunFrom] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  useEffect(() => {
    const r = (location.state as { rerun?: { operation: string; args: ArgValues; from?: string } } | null)?.rerun
    if (!r) return
    selectOp(r.operation)
    setArgs(r.args ?? {})
    setRerunFrom(r.from ?? '')
    navigate(location.pathname, { replace: true, state: null })
    setTimeout(() => formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50)
  }, [location.state]) // eslint-disable-line react-hooks/exhaustive-deps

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
              <div className="text-muted">파일 · 작업 결과 · 리포트를 보고 내려받고, 파일은 내 세션으로 가져갈 수 있다. 오퍼레이션 실행 · 고치기 · 지우기는 주인만 — 돌리려면 가져간 내 세션에서.</div>
            </div>
          </CardBody>
        </Card>
        <div className="grid lg:grid-cols-2 gap-4">
          <div className="space-y-4">
            <PanelBoundary name="파일"><FilePanel sessionId={id} files={files} readOnly /></PanelBoundary>
            {files.length >= 2 && <PanelBoundary name="비교"><ComparePanel files={files} /></PanelBoundary>}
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
          {files.length >= 2 && <PanelBoundary name="비교"><ComparePanel files={files} /></PanelBoundary>}
          <PanelBoundary name="작업 이력"><JobPanel sessionId={id} /></PanelBoundary>
        </div>

        <Card className="self-start" ref={formRef}>
          <CardHeader className="font-medium text-sm flex items-center gap-2"><Wand2 size={14} className="text-primary" aria-hidden /> 오퍼레이션 실행</CardHeader>
          <CardBody className="space-y-3">
            {rerunFrom != null && opName && (
              <div className="rounded border border-primary/40 bg-primary/10 px-2 py-1.5 text-xs">
                다시 돌리기 — {rerunFrom ? <Link to={`/jobs/${rerunFrom}`} className="underline">작업 {rerunFrom.slice(-6)}</Link> : '앞 작업'} 의 인자를 채웠습니다. 살펴보고 실행하세요.
              </div>
            )}
            <Select value={opName} onChange={(e) => selectOp(e.target.value)} aria-label="오퍼레이션 고르기">
              <option value="">오퍼레이션 선택…</option>
              {grouped.map(([cat, list]) => (
                <optgroup key={cat} label={CAT_LABEL[cat] ?? cat}>
                  {list.map((o) => <option key={o.name} value={o.name} title={o.summary}>{opLabel(o.name, o.summary)} · {o.name}</option>)}
                </optgroup>
              ))}
            </Select>

            {ops.isError && <QueryError error={ops.error} onRetry={() => ops.refetch()} what="오퍼레이션 목록을 불러오지 못했습니다" />}
            {opName && opDetail.isLoading && <Spinner />}
            {opDetail.isError && <QueryError error={opDetail.error} onRetry={() => opDetail.refetch()} what="오퍼레이션 설명을 불러오지 못했습니다" />}
            {opDetail.data && (
              <>
                <div className="flex items-center gap-2 text-xs text-muted">
                  <InvocationBadges invocation={opDetail.data.invocation} configStyle={opDetail.data.config_style} />
                  {opDetail.data.requires_gmsh && <Badge tone="canceled">gmsh 필요</Badge>}
                  <span className="flex-1" />
                  <Button size="sm" variant="ghost" onClick={fillExample}>예제 채우기</Button>
                </div>
                <p className="text-xs text-muted">{opDetail.data.description}</p>
                <SchemaForm key={formKey} op={opDetail.data} files={files} value={args} onChange={setArgs} />
                {(opDetail.data.keys?.length || opDetail.data.presets?.length) ? (
                  <OptionReference keys={opDetail.data.keys} presets={opDetail.data.presets} collapsible />
                ) : null}
                {opDetail.data.notes && <p className="text-[11px] text-muted">💡 {opDetail.data.notes}</p>}
                {err && <div className="text-xs text-danger whitespace-pre-wrap">{err}</div>}
                <Button variant="primary" className="w-full" onClick={() => run.mutate()} disabled={run.isPending || opDetail.isLoading}>
                  <Play size={15} /> {run.isPending ? '제출 중…' : '실행'}
                </Button>
              </>
            )}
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

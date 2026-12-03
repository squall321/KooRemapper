import { useMemo, useState } from 'react'
import axios from 'axios'
import { Link, useParams } from 'react-router-dom'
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
import { SchemaForm, type ArgValues } from './SchemaForm'
import { OptionReference } from '@/modules/operations/OptionReference'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'

const CAT_LABEL: Record<string, string> = {
  core: '코어', deform: '변형', mesh: '메쉬', material: '재료', analysis: '해석', bc: '하중/경계', model: '모델',
}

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

  const grouped = useMemo(() => {
    const by: Record<string, typeof ops.data> = {}
    for (const o of ops.data ?? []) (by[o.category] ??= []).push(o)
    return by
  }, [ops.data])

  function selectOp(name: string) {
    setOpName(name)
    setArgs({})
    setErr(null)
    setFormKey((k) => k + 1)
  }
  function fillExample() {
    if (opDetail.data) { setArgs(opDetail.data.example.args as ArgValues); setFormKey((k) => k + 1) }
  }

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
                  actions={<VisibilityControl session={session.data} />} />

      <div className="grid lg:grid-cols-2 gap-4">
        <div className="space-y-4">
          <PanelBoundary name="과제 · 개발 단계"><SessionSubjectPanel session={session.data} /></PanelBoundary>
          <PanelBoundary name="파일"><FilePanel sessionId={id} files={files} /></PanelBoundary>
          {files.length >= 2 && <PanelBoundary name="비교"><ComparePanel files={files} /></PanelBoundary>}
          <PanelBoundary name="작업 이력"><JobPanel sessionId={id} /></PanelBoundary>
        </div>

        <Card className="self-start">
          <CardHeader className="font-medium text-sm flex items-center gap-2"><Wand2 size={14} className="text-primary" /> 오퍼레이션 실행</CardHeader>
          <CardBody className="space-y-3">
            <Select value={opName} onChange={(e) => selectOp(e.target.value)}>
              <option value="">오퍼레이션 선택…</option>
              {Object.entries(grouped).map(([cat, list]) => (
                <optgroup key={cat} label={CAT_LABEL[cat] ?? cat}>
                  {list!.map((o) => <option key={o.name} value={o.name}>{o.name} — {o.summary}</option>)}
                </optgroup>
              ))}
            </Select>

            {ops.isError && <QueryError error={ops.error} onRetry={() => ops.refetch()} what="오퍼레이션 목록을 불러오지 못했습니다" />}
            {opName && opDetail.isLoading && <Spinner />}
            {opDetail.isError && <QueryError error={opDetail.error} onRetry={() => opDetail.refetch()} what="오퍼레이션 설명을 불러오지 못했습니다" />}
            {opDetail.data && (
              <>
                <div className="flex items-center gap-2 text-xs text-muted">
                  <Badge>{opDetail.data.invocation}</Badge>
                  {opDetail.data.config_style && <Badge>{opDetail.data.config_style}</Badge>}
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

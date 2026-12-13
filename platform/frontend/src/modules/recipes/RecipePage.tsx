// 레시피 하나 /recipes/:name — 판 · 검사 · 코드(recipe_get), 내 세션 리포트로 돌리기 · 결과(recipe_run), 평가(recipe_evaluate), 등록(recipe_register), 내리기(recipe_deprecate)
import { useEffect, useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, ArrowLeft, ChevronRight, Play, ShieldCheck, ThumbsUp, Trash2 } from 'lucide-react'
import { Badge, Button, Card, CardBody, CardHeader, EmptyState, FormField, Input, Select, Spinner, Textarea } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { ConfirmDialog } from '@/shared/components/ConfirmDialog'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { JobStatusBadge } from '@/shared/components/Labels'
import { errorMessage } from '@/shared/api/client'
import { listReports } from '@/shared/api/endpoints'
import { useAuth } from '@/shared/auth/AuthContext'
import { REPORT_KIND_LABEL, label } from '@/shared/lib/labels'
import { fmtDate } from '@/shared/lib/cn'
import { SessionPicker } from '@/modules/sessions/SessionPicker'
import {
  NOTE_MIN, RUNS_LIMIT, RUN_DONE, STATUS_LABEL, STATUS_TONE, deprecateRecipe, evaluateRecipeRun, getRecipe, getRecipeRun, parseParams,
  recipeRuns, registerRecipe, runRecipe, runnableVersions, type RecipeDetail, type RecipeVersionRow,
} from './api'
import { Pagination } from '@/shared/components/Pagination'

export function RecipePage() {
  const { name = '' } = useParams()
  const [sp, setSp] = useSearchParams()
  const runId = sp.get('run') ?? ''
  const proposed = Number(sp.get('proposed')) || null
  const setParam = (k: string, v: string | null) => {
    const next = new URLSearchParams(sp)
    if (v) next.set(k, v)
    else next.delete(k)
    setSp(next, { replace: true })
  }
  const detail = useQuery({ queryKey: ['recipe', name], queryFn: () => getRecipe(name) })

  if (detail.isLoading) return <div className="p-6 text-center"><Spinner /></div>
  if (detail.isError || !detail.data) {
    return (
      <div>
        <PageHeader title={`레시피 ${name}`} />
        <QueryError error={detail.error} onRetry={() => detail.refetch()} what="레시피를 불러오지 못했습니다" />
      </div>
    )
  }
  const d = detail.data
  const cur = d.versions.find((v) => v.version === d.current_version) ?? d.versions[0]
  const justProposed = proposed ? d.versions.find((v) => v.version === proposed) : undefined

  return (
    <div>
      <Link to="/recipes" className="text-xs text-muted hover:text-primary inline-flex items-center gap-1 mb-2"><ArrowLeft size={12} aria-hidden /> 레시피 찾기</Link>
      <PageHeader title={`레시피 ${d.name}`}
                  desc={<>
                    {cur?.meta.title && <span className="text-fg">{cur.meta.title}</span>}
                    {cur?.meta.question && <span> — {cur.meta.question}</span>}
                  </>}
                  actions={<div className="flex flex-wrap items-center gap-1">
                    {d.current_version != null ? <Badge tone="succeeded">등록 v{d.current_version}</Badge> : <Badge tone="running">등록 전</Badge>}
                    <Badge title={d.origin === 'git' ? '리포 씨앗 · 내보낸 파일에서 읽었습니다' : '이 플랫폼에서 올렸습니다'}>{d.origin === 'git' ? '씨앗' : '플랫폼'}</Badge>
                    {d.mine && <Badge tone="running">내가 올림</Badge>}
                  </div>} />

      {d.deprecated && (
        <div role="alert" className="mb-4 rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-sm flex items-start gap-2">
          <AlertTriangle size={16} className="text-warning mt-0.5 shrink-0" aria-hidden />
          <div>
            <div>{d.warning ?? '내린 레시피입니다.'}</div>
            <div className="text-xs text-muted">찾기에서는 빠졌지만 이름으로는 재현을 위해 그대로 돕니다{d.deprecated_at ? ` · 내린 때 ${fmtDate(d.deprecated_at)}` : ''}.
              {d.replaced_by && <> 대신 쓸 레시피 — <Link className="text-primary hover:underline" to={`/recipes/${encodeURIComponent(d.replaced_by)}`}>{d.replaced_by}</Link></>}
            </div>
          </div>
        </div>
      )}

      {justProposed && (
        <div role="status" className={`mb-4 rounded-md border px-3 py-2 text-sm ${justProposed.status === 'candidate' ? 'border-success/40 bg-success/10' : 'border-danger/40 bg-danger/10'}`}>
          v{justProposed.version} 을 올렸습니다 — {justProposed.status === 'candidate'
            ? '자기 시험을 통과해 후보가 됐습니다. 내 세션 리포트로 돌리고 「쓸모 있었습니다」 평가를 남기면 등록할 수 있습니다.'
            : '자기 시험이 깨져 초안으로 남았습니다. 아래 판의 검사 결과를 보고 고쳐 다시 올리십시오.'}
          <button type="button" className="ml-2 text-xs underline" onClick={() => setParam('proposed', null)}>닫기</button>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-4 min-w-0">
          <PanelBoundary name="돌리기" resetKey={name}><RunCard d={d} onRun={(id) => setParam('run', id)} /></PanelBoundary>
          {runId && <PanelBoundary name="실행 결과" resetKey={runId}><RunResult name={name} runId={runId} onClose={() => setParam('run', null)} /></PanelBoundary>}
          <Card>
            <CardHeader className="text-sm font-medium">판 {d.versions.length}개(새 것부터)</CardHeader>
            <CardBody className="p-0">
              <ul className="divide-y divide-border">
                {d.versions.map((v) => <VersionRow key={v.version} v={v} open={v.version === (proposed ?? cur?.version)} />)}
              </ul>
            </CardBody>
          </Card>
        </div>
        <div className="space-y-4">
          <PanelBoundary name="내 실행" resetKey={name}><MyRuns name={name} current={runId} onPick={(id) => setParam('run', id)} /></PanelBoundary>
          <PanelBoundary name="등록 · 내리기" resetKey={name}><ManageCard d={d} /></PanelBoundary>
        </div>
      </div>
    </div>
  )
}

function YesNo({ v, yes = '통과', no = '실패' }: { v: boolean | null | undefined; yes?: string; no?: string }) {
  if (v == null) return <span className="text-muted">없음</span>
  return v ? <span className="text-success">{yes}</span> : <span className="text-danger">{no}</span>
}

/** 판 하나 — 상태 · 메타 · 검사(정적 · 자기 시험 · 앞 판 호환) · 등록 근거 · 코드(보이는 판만) */
function VersionRow({ v, open: initial }: { v: RecipeVersionRow; open: boolean }) {
  const [open, setOpen] = useState(initial)
  const ck = v.checks ?? {}
  const m = v.meta ?? {}
  const gate = v.gate as { evidence_evals?: Array<{ run_id: string; note: string }>; evidence_runs?: string[] } | null
  return (
    <li className="text-sm">
      <button type="button" className="w-full flex flex-wrap items-center gap-2 px-4 py-2 text-left" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <ChevronRight size={14} className={open ? 'rotate-90 transition' : 'transition'} aria-hidden />
        <span className="font-medium">v{v.version}</span>
        <Badge tone={STATUS_TONE[v.status] ?? 'default'}>{STATUS_LABEL[v.status] ?? v.status}</Badge>
        {v.mine && <Badge tone="running">내가 올린 판</Badge>}
        <span className="text-xs text-muted">올림 {fmtDate(v.created_at)}{v.registered_at ? ` · 등록 ${fmtDate(v.registered_at)}` : ''}</span>
      </button>
      {open && (
        <div className="px-4 pb-3 space-y-2 text-xs">
          <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[8rem_1fr]">
            {m.when_to_use && <><dt className="text-muted">쓸 때</dt><dd>{m.when_to_use}</dd></>}
            <dt className="text-muted">리포트 종류</dt><dd>{(m.kinds ?? []).map((k) => label(REPORT_KIND_LABEL, k)).join(' · ') || '—'}</dd>
            <dt className="text-muted">리포트 수</dt><dd>{m.inputs?.min_reports ?? 1} ~ {m.inputs?.max_reports ?? 8}개{(m.needs ?? []).includes('data') ? ' · 원본 데이터도 받습니다' : ''}</dd>
            {Object.keys(m.params ?? {}).length > 0 && <><dt className="text-muted">인자</dt>
              <dd><ul>{Object.entries(m.params ?? {}).map(([k, t]) => <li key={k}><span className="mono">{k}</span> — {String(t)}</li>)}</ul></dd></>}
            {(m.tags ?? []).length > 0 && <><dt className="text-muted">태그</dt><dd>{(m.tags ?? []).map((t) => `#${t}`).join(' ')}</dd></>}
            <dt className="text-muted">검사</dt>
            <dd>정적 검사 <YesNo v={ck.static_ok as boolean | undefined} /> · 자기 시험 <YesNo v={ck.selftest_ok as boolean | undefined} />
              {ck.compat_base != null && <> · 앞 판(v{String(ck.compat_base)}) 호환 <YesNo v={ck.compat_ok as boolean | null} /></>}</dd>
            {gate?.evidence_evals?.length ? <><dt className="text-muted">등록 근거</dt>
              <dd><ul className="list-disc pl-4">{gate.evidence_evals.map((e) => <li key={e.run_id}>{e.note} <span className="text-muted mono">({e.run_id})</span></li>)}</ul></dd></> : null}
          </dl>
          {typeof ck.error === 'string' && ck.error && <pre className="rounded bg-danger/10 p-2 whitespace-pre-wrap text-danger">{ck.error}</pre>}
          {typeof ck.stdout_tail === 'string' && ck.stdout_tail && (
            <details><summary className="cursor-pointer text-muted">자기 시험 출력 꼬리</summary><pre className="rounded bg-bg p-2 whitespace-pre-wrap">{ck.stdout_tail}</pre></details>
          )}
          {v.code != null
            ? <details open={initial}><summary className="cursor-pointer text-muted">코드</summary><pre className="rounded bg-bg p-2 overflow-x-auto mono text-[11px] leading-relaxed">{v.code}</pre></details>
            : <div className="text-muted">남이 올린 등록 전 판이라 코드가 보이지 않습니다.</div>}
        </div>
      )}
    </li>
  )
}

/** 돌리기 — 판 · 내 세션 · 그 세션의 리포트(레시피가 받는 종류 · 개수) · 인자(JSON). 내면 잡이 생기고 주소에 run 이 남는다. */
function RunCard({ d, onRun }: { d: RecipeDetail; onRun: (runId: string) => void }) {
  const qc = useQueryClient()
  const versions = runnableVersions(d)
  const [version, setVersion] = useState<string>(d.current_version != null ? String(d.current_version) : String(versions[0]?.version ?? ''))
  const v = versions.find((x) => String(x.version) === version)
  const m = v?.meta ?? {}
  const kinds = m.kinds ?? ['sphere', 'impact', 'deep']
  const min = m.inputs?.min_reports ?? 1
  const max = m.inputs?.max_reports ?? 8
  const [sid, setSid] = useState('')
  const [picked, setPicked] = useState<string[]>([])
  const [params, setParams] = useState('{}')
  const [err, setErr] = useState<string | null>(null)
  const [warn, setWarn] = useState<string | null>(null)
  const reports = useQuery({ queryKey: ['reports', sid], queryFn: () => listReports(sid), enabled: !!sid })
  useEffect(() => { setPicked([]) }, [sid])
  const parsed = parseParams(params)
  const problems: string[] = []
  if (!v) problems.push(versions.length ? '돌릴 판을 고르십시오' : '돌릴 수 있는 판이 없습니다 — 등록 판이 없고 볼 수 있는 등록 전 판도 없습니다')
  if (picked.length < Math.max(1, min) || picked.length > max) problems.push(`리포트를 ${Math.max(1, min)} ~ ${max}개 고르십시오(지금 ${picked.length}개)`)
  if (parsed.error) problems.push(parsed.error)

  const run = useMutation({
    mutationFn: () => runRecipe(d.name, { session_id: sid, report_ids: picked, params: parsed.value ?? {}, version: v?.version }),
    onSuccess: (r) => {
      setErr(null)
      setWarn(r.warning ?? null)
      qc.invalidateQueries({ queryKey: ['recipe-runs', d.name] })
      onRun(r.run_id)
    },
    onError: (e) => setErr(errorMessage(e)),
  })
  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]))

  return (
    <Card>
      <CardHeader className="text-sm font-medium flex items-center gap-2"><Play size={14} className="text-primary" aria-hidden /> 내 세션의 리포트로 돌리기</CardHeader>
      <CardBody className="space-y-3 text-sm">
        <p className="text-xs text-muted">격리 샌드박스에서 플랫폼 잡으로 돕니다(하나에 기본 180초까지). 결과 파일은 고른 세션의 산출로 남습니다. 등록 전 판(초안 · 후보)은 그 판을 올린 사람과 레시피 주인 · 시스템 관리자만 돌립니다.</p>
        <div className="flex flex-wrap gap-3 items-end">
          <FormField label="판" className="w-48">
            <Select value={version} onChange={(e) => setVersion(e.target.value)}>
              {!versions.length && <option value="">돌릴 판 없음</option>}
              {versions.map((x) => <option key={x.version} value={x.version}>v{x.version} · {STATUS_LABEL[x.status]}</option>)}
            </Select>
          </FormField>
          <div className="space-y-1">
            <div className="text-xs font-medium text-muted">내 세션</div>
            <SessionPicker scope="mine" value={sid} onChange={(id) => setSid(id)} placeholder="리포트가 든 내 세션…" />
          </div>
        </div>
        {sid && (
          <fieldset className="space-y-1">
            <legend className="text-xs font-medium text-muted">리포트({kinds.map((k) => label(REPORT_KIND_LABEL, k)).join(' · ')} · {Math.max(1, min)} ~ {max}개)</legend>
            {reports.isLoading ? <Spinner />
              : reports.isError ? <QueryError error={reports.error} onRetry={() => reports.refetch()} what="리포트 목록을 불러오지 못했습니다" />
              : !reports.data?.length ? <div className="text-xs text-muted">이 세션에 리포트가 없습니다 — 세션 화면에서 리포트를 먼저 반입하십시오.</div>
              : (
                <ul className="max-h-48 overflow-y-auto rounded border border-border divide-y divide-border">
                  {reports.data.map((r) => {
                    const ok = kinds.includes(r.kind)
                    return (
                      <li key={r.id} className="px-2 py-1 text-xs">
                        <label className={`flex items-center gap-2 ${ok ? '' : 'opacity-50'}`} title={ok ? undefined : '이 레시피가 받지 않는 종류입니다'}>
                          <input type="checkbox" checked={picked.includes(r.id)} disabled={!ok} onChange={() => toggle(r.id)} />
                          <Badge>{label(REPORT_KIND_LABEL, r.kind)}</Badge>
                          <span className="truncate">{r.label || r.project_name || r.id}</span>
                          <span className="text-muted">{r.n_cases} 케이스</span>
                        </label>
                      </li>
                    )
                  })}
                </ul>
              )}
          </fieldset>
        )}
        <FormField label="인자(JSON 묶음)" hint={Object.keys(m.params ?? {}).length
          ? `받는 인자 — ${Object.entries(m.params ?? {}).map(([k, t]) => `${k}: ${String(t)}`).join(' · ')}`
          : '비우거나 {} 면 레시피의 기본값입니다. 받는 키는 코드의 params.get(...) 을 보십시오.'}>
          <Textarea rows={3} value={params} onChange={(e) => setParams(e.target.value)} spellCheck={false} className="text-xs" />
        </FormField>
        {sid && problems.length > 0 && <ul className="text-xs text-warning list-disc pl-5">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
        {warn && <div role="status" className="text-xs text-warning">{warn}</div>}
        {err && <div role="alert" className="text-xs text-danger whitespace-pre-wrap">{err}</div>}
        <Button variant="primary" disabled={!sid || problems.length > 0 || run.isPending} onClick={() => run.mutate()}>
          {run.isPending ? <Spinner /> : <Play size={14} aria-hidden />} 돌리기
        </Button>
      </CardBody>
    </Card>
  )
}

/** 실행 하나 — 끝날 때까지 2초마다 묻는다. 결과 · 오류 · 샌드박스 · 평가 폼. */
function RunResult({ name, runId, onClose }: { name: string; runId: string; onClose: () => void }) {
  const qc = useQueryClient()
  const run = useQuery({
    queryKey: ['recipe-run', runId],
    queryFn: () => getRecipeRun(runId),
    refetchInterval: (q) => (q.state.data && RUN_DONE.has(q.state.data.status) ? false : 2000),
  })
  const done = !!run.data && RUN_DONE.has(run.data.status)
  useEffect(() => { if (done) qc.invalidateQueries({ queryKey: ['recipe-runs', name] }) }, [done]) // eslint-disable-line react-hooks/exhaustive-deps
  const r = run.data
  const resultText = useMemo(() => (r?.result === undefined || r?.result === null ? null : JSON.stringify(r.result, null, 2)), [r?.result])

  return (
    <Card>
      <CardHeader className="flex items-center justify-between gap-2 flex-wrap">
        <span className="text-sm font-medium flex items-center gap-2">실행 <span className="mono text-xs">{runId}</span>{r && <JobStatusBadge status={r.status} />}</span>
        <Button size="sm" variant="ghost" onClick={onClose}>닫기</Button>
      </CardHeader>
      <CardBody className="space-y-3 text-sm">
        {run.isLoading ? <Spinner />
          : run.isError || !r ? <QueryError error={run.error} onRetry={() => run.refetch()} what="실행을 불러오지 못했습니다" />
          : (
            <>
              <div className="text-xs text-muted flex flex-wrap gap-x-4">
                <span>판 v{r.version}</span>
                <span>리포트 {r.report_ids.length}개({r.report_kinds.map((k) => label(REPORT_KIND_LABEL, k)).join(' · ')})</span>
                {r.elapsed_ms != null && <span>걸린 시간 {(r.elapsed_ms / 1000).toFixed(1)}초</span>}
                {r.job_id && <Link to={`/jobs/${r.job_id}`} className="text-primary hover:underline">작업 화면(로그 · 산출 받기)</Link>}
              </div>
              {!done && <div role="status" className="text-xs text-muted flex items-center gap-2"><Spinner /> 샌드박스에서 도는 중입니다 — 끝나면 결과가 여기에 나옵니다.</div>}
              {r.error && <pre role="alert" className="rounded bg-danger/10 p-2 whitespace-pre-wrap text-xs text-danger">{r.error}</pre>}
              {resultText != null && (
                <div className="space-y-1">
                  <div className="text-xs font-medium text-muted">결과{r.result_truncated ? ' — 커서 앞부분 안내만 실었습니다. 전체는 작업 화면의 산출 파일로 받으십시오' : ''}</div>
                  <pre aria-label="레시피 결과" className="rounded bg-bg p-2 overflow-auto max-h-80 text-[11px] mono">{resultText}</pre>
                </div>
              )}
              {r.stdout_tail && <details><summary className="cursor-pointer text-xs text-muted">출력 꼬리</summary><pre className="rounded bg-bg p-2 text-[11px] whitespace-pre-wrap">{r.stdout_tail}</pre></details>}
              {r.status === 'succeeded' && <EvaluateForm runId={runId} name={name} useful={r.useful} note={r.note} />}
            </>
          )}
      </CardBody>
    </Card>
  )
}

/** 평가 — 「쓸모 있었다」 + 20자 이상의 글이 등록 관문의 근거다. 같은 실행에 다시 내면 앞 평가를 덮는다. */
function EvaluateForm({ runId, name, useful, note }: { runId: string; name: string; useful: boolean | null; note: string | null }) {
  const qc = useQueryClient()
  const [u, setU] = useState<boolean>(useful ?? true)
  const [text, setText] = useState(note ?? '')
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const n = text.trim().length
  const save = useMutation({
    mutationFn: () => evaluateRecipeRun(runId, u, text),
    onSuccess: () => {
      setErr(null)
      setMsg(u && n >= NOTE_MIN ? '평가를 남겼습니다 — 등록 근거로 셉니다.' : '평가를 남겼습니다 — 등록 근거로는 세지 않습니다(「쓸모 있었습니다」 와 글 20자 이상이 필요합니다).')
      qc.invalidateQueries({ queryKey: ['recipe-run', runId] })
      qc.invalidateQueries({ queryKey: ['recipe-runs', name] })
    },
    onError: (e) => setErr(errorMessage(e)),
  })
  return (
    <fieldset className="rounded border border-border p-3 space-y-2">
      <legend className="px-1 text-xs font-medium text-muted">평가</legend>
      <div className="flex gap-4 text-xs">
        <label className="inline-flex items-center gap-1"><input type="radio" name={`useful-${runId}`} checked={u} onChange={() => setU(true)} /> 쓸모 있었습니다</label>
        <label className="inline-flex items-center gap-1"><input type="radio" name={`useful-${runId}`} checked={!u} onChange={() => setU(false)} /> 쓸모없었습니다</label>
      </div>
      <FormField label="까닭(무엇을 보여 줬는지 구체적으로)" hint={`${n}자 — 등록 근거는 ${NOTE_MIN}자 이상 · 최대 2000자`}>
        <Textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} className="text-xs font-sans" />
      </FormField>
      {msg && <div role="status" className="text-xs text-success">{msg}</div>}
      {err && <div role="alert" className="text-xs text-danger whitespace-pre-wrap">{err}</div>}
      <Button size="sm" variant="primary" disabled={save.isPending} onClick={() => save.mutate()}>
        {save.isPending ? <Spinner /> : <ThumbsUp size={13} aria-hidden />} 평가 남기기
      </Button>
    </fieldset>
  )
}

/** 이 레시피의 실행 — 내가 돌린 실행, 시스템 관리자는 모든 실행(누가 돌렸는지와 함께 · 사용자 결정 12-04). 새 것부터 한 쪽 · 전체 수.
 *  고르면 결과 · 평가가 열린다. */
function MyRuns({ name, current, onPick }: { name: string; current: string; onPick: (runId: string) => void }) {
  const [offset, setOffset] = useState(0)
  const runs = useQuery({ queryKey: ['recipe-runs', name, offset], queryFn: () => recipeRuns(name, offset) })
  const d = runs.data
  const items = d?.items ?? []
  const all = d?.scope === 'all'
  return (
    <Card>
      <CardHeader className="text-sm font-medium">{all ? '모든 실행(시스템 관리자)' : '내 실행'} {d ? `${d.total}개` : ''}</CardHeader>
      <CardBody className="p-0">
        {runs.isLoading ? <div className="p-4 text-center"><Spinner /></div>
          : runs.isError ? <QueryError className="m-3" error={runs.error} onRetry={() => runs.refetch()} what="실행 목록을 불러오지 못했습니다" />
          : !items.length ? <EmptyState title="아직 돌린 적이 없습니다" hint="왼쪽 「돌리기」 로 내 세션의 리포트에 돌리십시오." />
          : (
            <ul className="divide-y divide-border text-xs">
              {items.map((x) => (
                <li key={x.run_id}>
                  <button type="button" onClick={() => onPick(x.run_id)} aria-current={x.run_id === current ? 'true' : undefined}
                          className={`w-full text-left px-3 py-2 hover:bg-bg ${x.run_id === current ? 'bg-primary/10' : ''}`}>
                    <div className="flex items-center gap-2"><span>v{x.version}</span><JobStatusBadge status={x.status} />
                      {x.useful === true && <Badge tone="succeeded">쓸모 있음</Badge>}{x.useful === false && <Badge>쓸모없음</Badge>}
                      <span className="text-muted ml-auto">{fmtDate(x.created_at)}</span></div>
                    {all && x.mine === false && <div className="text-muted truncate mt-0.5">돌린 사람 {x.user_email ?? '—'}</div>}
                    {x.note && <div className="text-muted truncate mt-0.5" title={x.note}>{x.note}</div>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        {d && <Pagination className="flex items-center gap-2 px-3 py-2 border-t border-border" offset={d.offset} limit={d.limit ?? RUNS_LIMIT}
                          count={items.length} total={d.total} onChange={setOffset} />}
      </CardBody>
    </Card>
  )
}

/** 등록(후보 판 — 자동 관문 · 레시피 주인 · 시스템 관리자) · 내리기(주인 · 시스템 관리자). 서버가 같은 검사를 다시 한다. */
function ManageCard({ d }: { d: RecipeDetail }) {
  const { user } = useAuth()
  const qc = useQueryClient()
  const candidates = d.can_register ? d.versions.filter((v) => v.status === 'candidate') : []
  // 남의 레시피에 올린 내 후보 — 보고 돌리고 평가는 내가, 등록은 주인이 한다(사용자 결정 12-04)
  const myWaiting = d.can_register ? [] : d.versions.filter((v) => v.status === 'candidate' && v.mine)
  const [ver, setVer] = useState<string>(candidates[0] ? String(candidates[0].version) : '')
  const [regMsg, setRegMsg] = useState<string | null>(null)
  const [regErr, setRegErr] = useState<string | null>(null)
  const canDeprecate = !d.deprecated && (d.mine || !!user?.is_system_admin)
  const [reason, setReason] = useState('')
  const [alt, setAlt] = useState('')
  const [asking, setAsking] = useState(false)
  const [depErr, setDepErr] = useState<string | null>(null)
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['recipe', d.name] })
    qc.invalidateQueries({ queryKey: ['recipes'] })
  }
  const register = useMutation({
    mutationFn: () => registerRecipe(d.name, Number(ver)),
    onSuccess: (r) => { setRegErr(null); setRegMsg(`v${r.version} 을 등록했습니다${r.superseded != null ? ` — 앞 등록 판 v${r.superseded} 은 물러났습니다` : ''}.`); refresh() },
    onError: (e) => { setRegMsg(null); setRegErr(errorMessage(e)) },
  })
  const deprecate = useMutation({
    mutationFn: () => deprecateRecipe(d.name, reason.trim(), alt.trim() || undefined),
    onSuccess: () => { setDepErr(null); refresh() },
    onError: (e) => setDepErr(errorMessage(e)),
  })
  if (!candidates.length && !canDeprecate && !regMsg && !myWaiting.length) return null
  return (
    <Card>
      <CardHeader className="text-sm font-medium">등록 · 내리기</CardHeader>
      <CardBody className="space-y-4 text-sm">
        {(candidates.length > 0 || regMsg) && (
          <div className="space-y-2">
            <p className="text-xs text-muted">관문 — 정적 검사 · 자기 시험 · (있으면) 앞 판 호환 통과, 이 판으로 성공한 실행 1건 이상, 그 실행에 「쓸모 있었습니다」 평가(글 {NOTE_MIN}자 이상) 1건 이상.
              넘으면 사람 승인 없이 바로 모두가 찾고 돌립니다.</p>
            {candidates.length > 0 && (
              <div className="flex items-end gap-2">
                <FormField label="등록할 후보 판" className="w-32">
                  <Select value={ver} onChange={(e) => setVer(e.target.value)}>
                    {candidates.map((v) => <option key={v.version} value={v.version}>v{v.version}</option>)}
                  </Select>
                </FormField>
                <Button variant="primary" size="sm" disabled={!ver || register.isPending} onClick={() => register.mutate()}>
                  {register.isPending ? <Spinner /> : <ShieldCheck size={14} aria-hidden />} 등록(관문)
                </Button>
              </div>
            )}
            {regMsg && <div role="status" className="text-xs text-success">{regMsg}</div>}
            {regErr && <div role="alert" className="text-xs text-danger whitespace-pre-wrap">{regErr}</div>}
          </div>
        )}
        {myWaiting.length > 0 && (
          <p className="text-xs text-muted">내가 올린 후보 {myWaiting.map((v) => `v${v.version}`).join(' · ')} 은 {d.origin === 'git'
            ? '시스템 관리자가 등록합니다(씨앗 레시피라 주인이 없습니다)' : '레시피 주인 · 시스템 관리자가 등록합니다'} —
            그 판으로 돌린 실행과 「쓸모 있었습니다」 평가(관문 근거)는 내가 남길 수 있습니다.</p>
        )}
        {canDeprecate && (
          <div className="space-y-2 border-t border-border pt-3">
            <p className="text-xs text-muted">레시피 전체를 내립니다 — 찾기에서 빠지고 판 기록은 남습니다. 이름으로 부르면 재현을 위해 경고와 함께 그대로 돕니다. 되살리는 길은 없습니다.</p>
            <FormField label="내리는 까닭"><Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={1000} placeholder="틀린 결과 · 더 나은 레시피로 대체" /></FormField>
            <FormField label="대신 쓸 레시피(선택)"><Input value={alt} onChange={(e) => setAlt(e.target.value.trim())} maxLength={64} className="mono" /></FormField>
            {depErr && <div role="alert" className="text-xs text-danger whitespace-pre-wrap">{depErr}</div>}
            <Button variant="danger" size="sm" disabled={!reason.trim() || deprecate.isPending} onClick={() => setAsking(true)}>
              {deprecate.isPending ? <Spinner /> : <Trash2 size={13} aria-hidden />} 레시피 내리기
            </Button>
          </div>
        )}
      </CardBody>
      <ConfirmDialog open={asking} danger title="레시피 내리기" confirmLabel="내리기"
                     message={`'${d.name}' 을 내립니다. 찾기에서 빠지고 되살릴 수 없습니다(이름으로는 경고와 함께 돕니다).`}
                     onConfirm={() => { setAsking(false); deprecate.mutate() }} onCancel={() => setAsking(false)} />
    </Card>
  )
}

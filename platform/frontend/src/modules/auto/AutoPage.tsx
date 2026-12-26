// 자동 파이프라인 /auto — 프로파일 → 원천 세션(과제 · 개발 단계 · 덱) → 판정 캠페인(선택) → 확인(빠진 것과 고칠 곳) → 제출(idem_key) → 내 실행 목록 · 상태 · 결과 봉투 · 취소
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Ban, CheckCircle2, ClipboardCheck, ExternalLink, KeyRound, Play, RefreshCw, Workflow, XCircle } from 'lucide-react'
import { getReport, getSession } from '@/shared/api/endpoints'
import { Badge, Button, Card, CardBody, CardHeader, EmptyState, FormField, Select, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { errorMessage } from '@/shared/api/client'
import { cn, fmtDate } from '@/shared/lib/cn'
import { SessionPicker } from '@/modules/sessions/SessionPicker'
import {
  autoCancel, autoCheck, autoErrorData, autoProfiles, autoResult, autoRuns, autoStatus, autoSubmit,
  type AutoCheck, type AutoMissing, type AutoRun, type AutoState, type AutoSubject, type AutoSubmitted,
} from './api'
import { useIdemKey } from './idem'
import { useCampaignOptions } from '@/modules/campaigns/CampaignChoices'

// 실행 상태 다섯 낱말(계약) · 판정 — 화면 이름(원래 낱말은 툴팁)
const STATE_LABEL: Record<AutoState, string> = { queued: '대기', running: '실행 중', done: '끝남', failed: '실패', cancelled: '취소됨' }
const STATE_TONE: Record<AutoState, string> = { queued: 'queued', running: 'running', done: 'succeeded', failed: 'failed', cancelled: 'canceled' }
const VERDICT_LABEL: Record<string, string> = { pass: '통과', fail: '불합격', unknown: '판정 없음' }
const VERDICT_TONE: Record<string, string> = { pass: 'succeeded', fail: 'failed', unknown: 'default' }
const TERMINAL = new Set<AutoState>(['done', 'failed', 'cancelled'])
const RUNS_LIMIT = 10

function StateBadge({ state }: { state: AutoState }) {
  return <Badge tone={STATE_TONE[state] ?? 'default'} title={state}>{STATE_LABEL[state] ?? state}</Badge>
}

/** 빠진 것 한 줄 → 고칠 곳(있으면) */
function fixLink(m: AutoMissing, sessionId: string | null): { to: string; label: string } | null {
  if ((m.kind === 'project_key' || m.kind === 'revision') && sessionId) return { to: `/sessions/${sessionId}#subject`, label: '세션의 「허브 과제 · 개발 단계」 에서 정하기' }
  if (m.kind === 'input' && sessionId && m.name !== 'session') return { to: `/sessions/${sessionId}?tab=files`, label: '세션의 「파일」 에서 덱 고치기' }
  if (m.kind === 'campaign') return { to: '/campaigns', label: '캠페인' }
  if (m.kind === 'human_input' && sessionId) return { to: `/sessions/${sessionId}?tab=revision#attachment`, label: '세션의 「개정 따라가기」 에서 쓸 덱 정하기' }
  if (m.kind === 'infra' || m.kind === 'permission') return { to: '/system', label: '시스템 상태(운영이 정합니다)' }
  return null
}
const MISSING_LABEL: Record<string, string> = {
  project_key: '허브 과제', revision: '개발 단계', input: '입력', campaign: '판정 캠페인', infra: '운영 설정', permission: '제출 계정', human_input: '사람 판정',
}

export function AutoPage() {
  const [sp, setSp] = useSearchParams()
  const setParam = (k: string, v: string | null) => { const n = new URLSearchParams(sp); if (v) n.set(k, v); else n.delete(k); setSp(n, { replace: true }) }
  const sessionId = sp.get('session') ?? ''
  const runRef = sp.get('run')

  return (
    <div className="space-y-4">
      <PageHeader title="자동 파이프라인"
                  desc="세션의 덱을 정해진 프로파일로 전각도 낙하 해석에 냅니다 — 프로파일 → 원천 세션 → 확인 → 제출 → 상태 → 판정. 포털 자동 파이프라인과 같은 길(auto_*)입니다." />
      <div className="grid gap-4 lg:grid-cols-2">
        <PanelBoundary name="새 실행"><NewRun sessionId={sessionId} initialCampaign={sp.get('campaign') ?? ''} onSession={(id) => setParam('session', id || null)} onRun={(r) => setParam('run', r)} /></PanelBoundary>
        <PanelBoundary name="내 실행"><RunList selected={runRef} onPick={(r) => setParam('run', r)} /></PanelBoundary>
      </div>
      {runRef && <PanelBoundary name="실행" resetKey={runRef}><RunDetail runRef={runRef} onClose={() => setParam('run', null)} /></PanelBoundary>}
    </div>
  )
}

function NewRun({ sessionId, initialCampaign, onSession, onRun }: { sessionId: string; initialCampaign: string; onSession: (id: string) => void; onRun: (runRef: string) => void }) {
  const qc = useQueryClient()
  const profiles = useQuery({ queryKey: ['auto-profiles'], queryFn: autoProfiles, staleTime: 60_000 })
  const session = useQuery({ queryKey: ['session', sessionId], queryFn: () => getSession(sessionId), enabled: !!sessionId, retry: false })
  const [profile, setProfile] = useState('')
  const [campaign, setCampaign] = useState(initialCampaign)
  const camps = useCampaignOptions({ selected: [campaign] })            // 판정에 쓸 내 캠페인 — 찾기 · 쪽(첫 200 개에 갇히지 않게)
  const [checked, setChecked] = useState<{ key: string; out: AutoCheck } | null>(null)
  const [submitted, setSubmitted] = useState<AutoSubmitted[]>([])
  const [err, setErr] = useState<string | null>(null)
  const [refused, setRefused] = useState<AutoMissing[] | null>(null)
  useEffect(() => { if (!profile && profiles.data?.profiles.length) setProfile(profiles.data.profiles[0].id) }, [profiles.data, profile])

  const s = session.data
  // subject 는 세션 칸에서 짓는다(auto/drop.py subject 와 같은 꼴) — 비면 null, 짐작하지 않는다
  const subject: AutoSubject | null = s ? { project: s.task_key || null, revision: s.dev_rev || null, refs: { dynaforge: s.id } } : null
  const inputsKey = JSON.stringify([subject, profile, campaign])
  const check = checked?.key === inputsKey ? checked.out : null       // 고른 것이 바뀌면 확인을 다시 한다
  // 제출 열쇠 — 같은 입력이면 그대로(두 번 눌러도 한 번), 세션 · 프로파일 · 캠페인을 바꾸면 새 열쇠 · 앞 제출 결과도 비운다
  const [idem, renewIdem] = useIdemKey(inputsKey)
  useEffect(() => { setSubmitted([]) }, [inputsKey])
  const decks = (s?.files ?? []).filter((f) => f.kind === 'input' && /\.(k|key|dyn)$/i.test(f.filename))

  const doCheck = useMutation({
    mutationFn: () => autoCheck({ subject: subject!, profile, campaign_id: campaign }),
    onSuccess: (out) => { setErr(null); setRefused(null); setChecked({ key: inputsKey, out }) },
    onError: (e) => setErr(errorMessage(e)),
  })
  const submit = useMutation({
    mutationFn: () => autoSubmit({ subject: subject!, profile, idem_key: idem, campaign_id: campaign }),
    onSuccess: (out) => {
      setErr(null); setRefused(null)
      setSubmitted((old) => [out, ...old].slice(0, 5))
      qc.invalidateQueries({ queryKey: ['auto-runs'] })
      onRun(out.run_ref)
    },
    onError: (e) => {
      const d = autoErrorData(e)
      setRefused(d?.missing ?? null)
      setErr(d ? `${d.error} — ${d.detail}` : errorMessage(e))
    },
  })

  return (
    <Card className="self-start">
      <CardHeader className="font-medium text-sm flex items-center gap-2"><Workflow size={14} className="text-primary" aria-hidden /> 새 실행</CardHeader>
      <CardBody className="space-y-4 text-sm">
        {/* ① 프로파일 */}
        <section className="space-y-1.5" aria-labelledby="auto-step-profile">
          <div id="auto-step-profile" className="text-xs font-medium text-muted">① 프로파일</div>
          {profiles.isLoading ? <Spinner /> : profiles.isError ? (
            <QueryError error={profiles.error} onRetry={() => profiles.refetch()} what="프로파일을 불러오지 못했습니다" />
          ) : (
            <>
              <div className="grid gap-2 sm:grid-cols-2" role="radiogroup" aria-label="프로파일">
                {profiles.data!.profiles.map((p) => (
                  <button key={p.id} type="button" role="radio" aria-checked={profile === p.id} onClick={() => setProfile(p.id)}
                          className={cn('rounded-md border px-3 py-2 text-left', profile === p.id ? 'border-primary bg-primary/10' : 'border-border hover:border-primary/60')}>
                    <div className="font-medium text-sm">{p.title}</div>
                    <div className="text-xs text-muted mono">{p.id}</div>
                    <div className="text-xs text-muted">코어 {p.cost.cores ?? '?'} · {p.cost.cluster ?? '?'}{p.cost.minutes != null ? ` · 약 ${p.cost.minutes}분` : ''}</div>
                  </button>
                ))}
              </div>
              {!profiles.data!.service_identity && (
                <div role="alert" className="text-xs text-warning">제출 계정이 정해지지 않아 지금은 낼 수 없습니다(KOORM_AUTO_SUBMIT_EMAIL — 운영이 정합니다). 확인은 됩니다.</div>
              )}
              <div className="text-[11px] text-muted">판정 기준 — {profiles.data!.profiles.find((p) => p.id === profile)?.criteria_source}</div>
            </>
          )}
        </section>

        {/* ② 원천 세션 */}
        <section className="space-y-1.5" aria-labelledby="auto-step-session">
          <div id="auto-step-session" className="text-xs font-medium text-muted">② 원천 세션 — 덱 하나 · 허브 과제 · 개발 단계가 붙은 세션</div>
          <SessionPicker value={sessionId} onChange={(id) => onSession(id)} groupByTask placeholder="세션 고르기…" />
          {sessionId && session.isLoading && <Spinner />}
          {session.isError && <QueryError error={session.error} onRetry={() => session.refetch()} what="세션을 불러오지 못했습니다" />}
          {s && (
            <div className="rounded border border-border px-3 py-2 text-xs space-y-1">
              <div className="flex flex-wrap gap-x-4 gap-y-0.5">
                <span>세션 <Link to={`/sessions/${s.id}`} className="text-primary hover:underline">{s.name}</Link></span>
                <span>허브 과제 {s.task_key ? <b>{s.task_key}</b> : <span className="text-danger">비었음</span>}</span>
                <span>개발 단계 {s.dev_rev ? <b>{s.dev_rev}</b> : <span className="text-danger">비었음</span>}</span>
              </div>
              <div className="text-muted">덱 {decks.length ? decks.map((f) => f.filename).join(', ') : '없음'}</div>
              <details>
                <summary className="cursor-pointer text-muted">보낼 subject</summary>
                <pre className="mono bg-bg rounded p-2 mt-1 whitespace-pre-wrap break-all">{JSON.stringify(subject, null, 1)}</pre>
              </details>
            </div>
          )}
        </section>

        {/* ③ 판정 캠페인 */}
        <section className="space-y-1.5">
          <FormField label="③ 판정 캠페인(선택) — 그 캠페인의 기준값 묶음으로 통과 · 불합격을 냅니다" className="max-w-md">
            <Select value={campaign} onChange={(e) => setCampaign(e.target.value)}>
              <option value="">판정 없이(수치만 — 판정 없음)</option>
              {camps.options.map((c) => (
                <option key={c.campaign_id} value={c.campaign_id}>{c.name}{c.project ? ` · ${c.project}` : ''}{c.dev_rev ? ` ${c.dev_rev}` : ''}</option>
              ))}
            </Select>
          </FormField>
          <div className="max-w-md">{camps.controls}</div>
          <div className="flex flex-wrap gap-x-4 text-xs">
            {campaign
              ? <Link to={`/campaigns/${campaign}?tab=settings`} className="text-primary hover:underline">이 캠페인의 기준값 보기 · 고치기 →</Link>
              : <span className="text-muted">판정하려면 캠페인 설정 탭에서 기준값을 두십시오.</span>}
            <Link to="/campaigns" className="text-primary hover:underline">캠페인 목록 →</Link>
          </div>

        </section>

        {/* ④ 확인 */}
        <section className="space-y-1.5">
          <div className="flex items-center gap-2">
            <Button variant="outline" disabled={!subject || !profile || doCheck.isPending} onClick={() => doCheck.mutate()}>
              {doCheck.isPending ? <Spinner /> : <ClipboardCheck size={15} aria-hidden />} ④ 확인
            </Button>
            <span className="text-xs text-muted">읽기만 합니다 — 아무것도 만들지 않습니다.</span>
          </div>
          {check && <CheckView out={check} sessionId={s?.id ?? null} />}
        </section>

        {/* ⑤ 제출 */}
        <section className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <KeyRound size={13} className="text-muted" aria-hidden />
            <span className="text-muted">제출 열쇠(idem_key)</span>
            <code className="mono break-all" title={idem}>{idem.slice(0, 16)}…{idem.slice(-8)}</code>
            <Button size="sm" variant="ghost" onClick={() => { renewIdem(); setSubmitted([]) }} disabled={submit.isPending}>새 열쇠</Button>
          </div>
          <div className="text-[11px] text-muted">같은 열쇠로 다시 내면 새로 돌지 않고 처음 낸 실행이 그대로 돌아옵니다 — 두 번 눌러도 한 번만 돕니다. 세션 · 프로파일 · 캠페인을 바꾸면 새 열쇠를 짓습니다.</div>
          <Button variant="primary" disabled={!subject || !profile || !check?.ready || submit.isPending} onClick={() => submit.mutate()}
                  title={!check ? '먼저 확인하십시오' : !check.ready ? '빠진 것을 채운 뒤 다시 확인하십시오' : undefined}>
            {submit.isPending ? <Spinner /> : <Play size={15} aria-hidden />} {submitted.length ? '⑤ 같은 열쇠로 다시 내기' : '⑤ 제출'}
          </Button>
          {submitted.map((x, i) => (
            <div key={i} role={i === 0 ? 'status' : undefined} className={cn('rounded border px-2 py-1.5 text-xs', x.created ? 'border-success/40 bg-success/10' : 'border-primary/40 bg-primary/10')}>
              {x.created
                ? <>새 실행을 만들었습니다 — <button className="mono underline" onClick={() => onRun(x.run_ref)}>{x.run_ref}</button> ({STATE_LABEL[x.state as AutoState] ?? x.state})</>
                : <>같은 열쇠의 실행을 돌려받았습니다(새로 만들지 않음) — <button className="mono underline" onClick={() => onRun(x.run_ref)}>{x.run_ref}</button> ({STATE_LABEL[x.state as AutoState] ?? x.state})</>}
            </div>
          ))}
          {submitted.length > 1 && submitted.every((x) => x.run_ref === submitted[0].run_ref) && (
            <div className="text-[11px] text-success">{submitted.length}번 냈고 실행은 하나입니다.</div>
          )}
          {err && <div role="alert" className="text-xs text-danger whitespace-pre-line">제출하지 못했습니다 — {err}</div>}
          {refused && <CheckView out={{ ready: false, missing: refused, inputs: [] }} sessionId={s?.id ?? null} />}
        </section>
      </CardBody>
    </Card>
  )
}

function CheckView({ out, sessionId }: { out: AutoCheck; sessionId: string | null }) {
  return (
    <div className={cn('rounded border px-3 py-2 text-xs space-y-1.5', out.ready ? 'border-success/40 bg-success/10' : 'border-danger/40 bg-danger/10')} role="status">
      <div className={cn('font-medium flex items-center gap-1', out.ready ? 'text-success' : 'text-danger')}>
        {out.ready ? <CheckCircle2 size={14} aria-hidden /> : <XCircle size={14} aria-hidden />}
        {out.ready ? '낼 수 있습니다' : `빠진 것 ${out.missing.length}개 — 채운 뒤 다시 확인하십시오`}
      </div>
      {out.missing.length > 0 && (
        <ul className="space-y-1">
          {out.missing.map((m, i) => {
            const fix = fixLink(m, sessionId)
            return (
              <li key={i} className="space-y-0.5">
                <div className="flex items-baseline gap-2">
                  <Badge tone="failed" className="shrink-0" title={m.kind + (m.name ? ` · ${m.name}` : '')}>{MISSING_LABEL[m.kind] ?? m.kind}</Badge>
                  <span className="min-w-0 break-words">{m.why}</span>
                </div>
                {fix && <Link to={fix.to} className="inline-block pl-1 text-primary hover:underline">{fix.label} →</Link>}
              </li>
            )
          })}
        </ul>
      )}
      {out.inputs.map((x) => (
        <div key={x.ref} className="text-muted">덱 <b className="text-fg">{x.name}</b> · sha256 <span className="mono">{(x.sha256 ?? '—').slice(0, 16)}</span></div>
      ))}
    </div>
  )
}

function RunList({ selected, onPick }: { selected: string | null; onPick: (r: string) => void }) {
  const [offset, setOffset] = useState(0)
  // 끝나지 않은 실행이 있으면 5 초마다 — 끝남은 알림(바뀐 것 목록)이 와도 새로 받는다
  const runs = useQuery({
    queryKey: ['auto-runs', offset], queryFn: () => autoRuns({ limit: RUNS_LIMIT, offset }),
    refetchInterval: (q) => ((q.state.data?.items as AutoRun[] | undefined)?.some((r) => !TERMINAL.has(r.state)) ? 5000 : false),
    placeholderData: (prev) => prev,
  })
  return (
    <Card className="self-start">
      <CardHeader className="flex items-center gap-2">
        <span className="font-medium text-sm">내 실행</span>
        {runs.data && <span className="text-xs text-muted">전체 {runs.data.total}</span>}
        <span className="flex-1" />
        <Button size="sm" variant="ghost" onClick={() => runs.refetch()} disabled={runs.isFetching} aria-label="내 실행 새로 고침">
          <RefreshCw size={13} className={runs.isFetching ? 'animate-spin' : ''} aria-hidden />
        </Button>
      </CardHeader>
      {runs.isLoading ? <CardBody><Spinner /></CardBody> : runs.isError ? (
        <CardBody><QueryError error={runs.error} onRetry={() => runs.refetch()} what="실행 목록을 불러오지 못했습니다" /></CardBody>
      ) : !runs.data?.items.length ? (
        <EmptyState title="낸 실행이 없습니다" hint="왼쪽에서 프로파일과 원천 세션을 고르고 확인 → 제출하십시오." />
      ) : (
        <>
          <ul className="divide-y divide-border">
            {runs.data.items.map((r) => (
              <li key={r.run_ref}>
                <button onClick={() => onPick(r.run_ref)} aria-current={selected === r.run_ref}
                        className={cn('w-full text-left px-4 py-2.5 text-sm hover:bg-bg', selected === r.run_ref && 'bg-primary/10')}>
                  <div className="flex flex-wrap items-center gap-2">
                    <StateBadge state={r.state} />
                    <span className="mono text-xs">{r.profile}</span>
                    <span className="text-xs">{r.subject.project ?? '과제 없음'}{r.subject.revision ? ` · ${r.subject.revision}` : ''}</span>
                    <span className="flex-1" />
                    <span className="text-xs text-muted">{fmtDate(r.created_at)}</span>
                  </div>
                  <div className="text-xs text-muted truncate" title={r.detail}>{r.detail}</div>
                  {r.advance_error && <div className="text-xs text-warning truncate" title={r.advance_error}>상태를 새로 잴 수 없었습니다 — {r.advance_error}(마지막으로 적힌 상태입니다)</div>}
                </button>
              </li>
            ))}
          </ul>
          <div className="px-4 py-2"><Pagination className="flex items-center gap-2" offset={offset} limit={RUNS_LIMIT} count={runs.data.items.length}
                                                total={runs.data.total} onChange={setOffset} /></div>
        </>
      )}
    </Card>
  )
}

function RunDetail({ runRef, onClose }: { runRef: string; onClose: () => void }) {
  const qc = useQueryClient()
  // 상태 — 부를 때마다 서버가 사슬을 한 걸음 민다(auto_status). 끝나지 않았으면 3 초마다.
  const status = useQuery({
    queryKey: ['auto-run', runRef], queryFn: () => autoStatus(runRef),
    refetchInterval: (q) => (q.state.data && !TERMINAL.has(q.state.data.state) ? 3000 : false),
  })
  const st = status.data?.state
  const result = useQuery({ queryKey: ['auto-result', runRef], queryFn: () => autoResult(runRef), enabled: st === 'done', retry: false })
  const run = useMemo(() => (qc.getQueriesData<{ items: AutoRun[] }>({ queryKey: ['auto-runs'] })
    .flatMap(([, d]) => d?.items ?? []).find((r) => r.run_ref === runRef)), [qc, runRef, status.data]) // eslint-disable-line react-hooks/exhaustive-deps
  // 상태가 바뀌면 목록도 새로
  useEffect(() => { if (st) qc.invalidateQueries({ queryKey: ['auto-runs'] }) }, [st, qc])
  const cancel = useMutation({
    mutationFn: () => autoCancel(runRef),
    onSettled: () => { qc.invalidateQueries({ queryKey: ['auto-run', runRef] }); qc.invalidateQueries({ queryKey: ['auto-runs'] }) },
  })
  const notFound = status.isError && autoErrorData(status.error)?.error === 'not_found'

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-sm">실행 <span className="mono">{runRef}</span></span>
        {st && <StateBadge state={st} />}
        {st && !TERMINAL.has(st) && <Spinner className="text-primary" />}
        <span className="flex-1" />
        {st === 'queued' && (
          <Button size="sm" variant="outline" onClick={() => cancel.mutate()} disabled={cancel.isPending}>
            <Ban size={13} aria-hidden /> 취소
          </Button>
        )}
        <Button size="sm" variant="ghost" onClick={onClose}>닫기</Button>
      </CardHeader>
      <CardBody className="space-y-3 text-sm">
        {status.isLoading ? <Spinner /> : notFound ? (
          <EmptyState title="실행을 찾을 수 없습니다" hint="내가 낸 실행만 보입니다." />
        ) : status.isError ? (
          <QueryError error={status.error} onRetry={() => status.refetch()} what="실행 상태를 불러오지 못했습니다" />
        ) : status.data && (
          <>
            <div className="text-xs">{status.data.detail}</div>
            {cancel.isError && <div role="alert" className="text-xs text-danger">취소하지 못했습니다 — {autoErrorData(cancel.error)?.detail ?? errorMessage(cancel.error)}</div>}
            {st === 'running' && <div className="text-[11px] text-muted">stcx 에 낸 뒤에는 여기서 취소하지 않습니다(클러스터 잡은 KooSlurm 에서).</div>}
            {run && (
              <div className="grid gap-x-6 gap-y-1 text-xs sm:grid-cols-2">
                <div><span className="text-muted">프로파일 </span><span className="mono">{run.profile}</span></div>
                <div><span className="text-muted">과제 · 단계 </span>{run.subject.project ?? '—'} · {run.subject.revision ?? '—'}</div>
                <div><span className="text-muted">원천 세션 </span><Link to={`/sessions/${run.subject.refs.dynaforge}`} className="text-primary hover:underline mono">{run.subject.refs.dynaforge}</Link></div>
                <div><span className="text-muted">판정 캠페인 </span>{run.campaign_id ? <span className="mono">{run.campaign_id}</span> : '없음'}</div>
                <div><span className="text-muted">낸 때 </span>{fmtDate(run.created_at)}</div>
                <div><span className="text-muted">끝난 때 </span>{fmtDate(run.finished_at)}</div>
                <div className="sm:col-span-2"><span className="text-muted">제출 열쇠 </span><span className="mono break-all">{run.idem_key}</span></div>
              </div>
            )}
            {st === 'done' && (result.isLoading ? <Spinner /> : result.isError
              ? <QueryError error={result.error} onRetry={() => result.refetch()} what="결과 봉투를 불러오지 못했습니다" />
              : result.data && <ResultView r={result.data} />)}
          </>
        )}
      </CardBody>
    </Card>
  )
}

function ResultView({ r }: { r: NonNullable<Awaited<ReturnType<typeof autoResult>>> }) {
  // 리포트는 실행 세션(제출 계정 소유)에 들어온다 — 낸 사람이 못 여는 박스가 있다. 열 수 있는지 먼저 본다.
  const rep = useQuery({ queryKey: ['report', r.report_id], queryFn: () => getReport(r.report_id!), enabled: !!r.report_id, retry: false })
  const hidden = rep.isError && axios.isAxiosError(rep.error) && rep.error.response?.status === 404
  return (
    <div className="space-y-3 border-t border-border pt-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs text-muted">판정</span>
        <Badge tone={VERDICT_TONE[r.verdict]} title={r.verdict} className="text-xs px-2.5">{VERDICT_LABEL[r.verdict] ?? r.verdict}</Badge>
        <span className="text-xs text-muted">기준 출처 — {r.criteria_source ?? '없음(캠페인을 주지 않았습니다)'}</span>
      </div>
      {r.metrics.length > 0 ? (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="text-muted">
              <tr className="text-left border-b border-border">
                <th className="py-1 pr-2">수치</th>
                <th className="py-1 px-2 text-right">값</th>
                <th className="py-1 px-2">단위</th>
                <th className="py-1 px-2 text-right">기준</th>
                <th className="py-1 px-2">기준 출처</th>
                <th className="py-1 px-2">판정</th>
              </tr>
            </thead>
            <tbody>
              {r.metrics.map((m) => (
                <tr key={m.name} className="border-t border-border/60">
                  <td className="py-1 pr-2"><span title={m.name}>{m.label}</span></td>
                  <td className="py-1 px-2 text-right tabular-nums">{m.value}</td>
                  <td className="py-1 px-2">{m.unit}</td>
                  <td className="py-1 px-2 text-right tabular-nums">{m.limit ?? '—'}</td>
                  <td className="py-1 px-2 text-muted">{m.limit_source ?? '—'}</td>
                  <td className="py-1 px-2"><Badge tone={VERDICT_TONE[m.verdict]} title={m.verdict}>{VERDICT_LABEL[m.verdict] ?? m.verdict}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <div className="text-xs text-muted">실을 수 있는 수치가 없습니다.</div>}
      {r.notes.length > 0 && (
        <ul className="list-disc pl-5 text-xs text-muted space-y-0.5">{r.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
      )}
      <div className="grid gap-x-6 gap-y-1 text-xs sm:grid-cols-2">
        <div><span className="text-muted">산출 </span>{r.artifacts.length ? r.artifacts.map((a) => <span key={a.location} className="mono break-all">{a.kind} {a.location}</span>) : '—'}</div>
        <div><span className="text-muted">입력 </span>{r.inputs.map((x) => `${x.name} (${(x.sha256 ?? '').slice(0, 12)})`).join(', ') || '—'}</div>
        <div><span className="text-muted">앱 판 </span><span className="mono">{r.app_version}</span></div>
        <div><span className="text-muted">끝난 때 </span>{fmtDate(r.finished_at)}</div>
      </div>
      {r.report_id && (
        <div className="text-xs">
          {rep.isLoading ? <Spinner /> : hidden ? (
            <span className="text-muted">리포트 <span className="mono">{r.report_id}</span> 는 제출 계정의 실행 세션에 있어 이 계정으로는 열 수 없습니다(운영이 공개 범위를 정합니다).</span>
          ) : rep.isError ? (
            <QueryError error={rep.error} onRetry={() => rep.refetch()} what="리포트를 확인하지 못했습니다" />
          ) : (
            <Link to={`/reports/${r.report_id}`} className="inline-flex items-center gap-1 text-primary hover:underline">
              <ExternalLink size={13} aria-hidden /> 리포트 열기 — {rep.data?.label ?? rep.data?.project_name ?? r.report_id}
            </Link>
          )}
        </div>
      )}
    </div>
  )
}

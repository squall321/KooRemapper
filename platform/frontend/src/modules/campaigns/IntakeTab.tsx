// 캠페인 반입 탭 — 런 목록(매니페스트 CSV · JSON) 올리기(미리 보기 · 검사 뒤) · 런마다 적재 상태와 거절 까닭(상태 거르기 · 쪽) · 런 하나에 리포트 반입(campaign_id · run_key)
import { useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { FileUp, Upload } from 'lucide-react'
import { reportIntake, type UploadProgress } from '@/shared/api/endpoints'
import { Button, EmptyState, FormField, Select, Spinner, Textarea } from '@/shared/ui/ui'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { UploadBar } from '@/shared/components/UploadBar'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { fmtDate } from '@/shared/lib/cn'
import { SessionPicker } from '@/modules/sessions/SessionPicker'
import { ingestStatus, RUN_STATES, uploadManifest, type Campaign } from './api'
import { parseManifest, type Parsed } from './parse'
import { RUN_STATE_LABEL } from './labels'
import { Section, StateBadge, useCampaignRefresh } from './parts'
import { CampaignRunFields } from './CampaignRunFields'

const LIMIT = 100
const TEMPLATE = 'run_key,doe,pitch,roll,config_generation,health.normal_termination,health.energy_ratio_max,provenance.wrapper_name\n'
  + 'stcx:4512:p000r000,1,0,0,g1,true,1.01,KooChainRun\n'

export function IntakeTab({ campaign: c }: { campaign: Campaign }) {
  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <PanelBoundary name="런 목록 올리기"><ManifestUpload campaign={c} /></PanelBoundary>
        <PanelBoundary name="리포트 반입"><RunIntake campaign={c} /></PanelBoundary>
      </div>
      <PanelBoundary name="적재 상태"><IngestTable campaign={c} /></PanelBoundary>
    </div>
  )
}

function ManifestUpload({ campaign: c }: { campaign: Campaign }) {
  const refresh = useCampaignRefresh(c.campaign_id)
  const fileRef = useRef<HTMLInputElement>(null)
  const [text, setText] = useState('')
  const [name, setName] = useState<string | null>(null)
  const parsed: Parsed<Record<string, unknown>> | null = text.trim() ? parseManifest(text) : null
  const up = useMutation({
    mutationFn: (runs: Record<string, unknown>[]) => uploadManifest(c.campaign_id, runs),
    onSuccess: refresh,
  })
  const pick = async (f: File | undefined) => {
    if (!f) return
    setName(f.name)
    setText(await f.text())
    up.reset()
  }
  return (
    <Section title="런 목록(매니페스트) 올리기" right={
      <>
        <input ref={fileRef} type="file" accept=".csv,.json,text/csv,application/json" hidden aria-label="매니페스트 파일"
               onChange={(e) => { void pick(e.target.files?.[0]); e.target.value = '' }} />
        <Button size="sm" variant="outline" onClick={() => fileRef.current?.click()}><FileUp size={13} aria-hidden /> 파일 고르기</Button>
      </>
    }>
      <p className="text-xs text-muted">
        리포트를 받기 전에 「무엇이 올 것인가」 를 적습니다. 새 run_key 는 기다림으로 더하고, 있는 런은 상태 · 리포트를 둔 채 보낸 칸만 맞춥니다(다시 올려도 됩니다 ·
        목록에서 빼는 길은 없습니다). CSV 머리는 run_key · doe · pitch · roll · config_generation · superseded_by 와 점으로 쓴 안쪽 칸
        (health.normal_termination · extraction.peak_source · provenance.wrapper_name …), 충격 구간(impacts) 같은 목록은 JSON 으로 올리십시오.
      </p>
      <FormField label={`매니페스트 내용(CSV 또는 JSON)${name ? ` — ${name}` : ''}`}>
        <Textarea rows={6} value={text} onChange={(e) => { setText(e.target.value); setName(null); up.reset() }} placeholder={TEMPLATE} spellCheck={false} />
      </FormField>
      {parsed && (
        parsed.errors.length ? (
          <div role="alert" className="rounded border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">
            <div className="font-medium">올리기 전에 고칠 것 {parsed.errors.length}개</div>
            <ul className="list-disc pl-4">{parsed.errors.slice(0, 30).map((e, i) => <li key={i}>{e}</li>)}</ul>
          </div>
        ) : (
          <div className="text-xs space-y-1" role="status">
            <div>런 <b>{parsed.rows.length}</b>개({parsed.format.toUpperCase()}) — 처음 몇 줄</div>
            <ul className="mono text-[11px] text-muted space-y-0.5">
              {parsed.rows.slice(0, 5).map((r, i) => <li key={i} className="truncate">{String(r.run_key)} · {Object.keys(r).filter((k) => k !== 'run_key').join(', ') || '칸 없음'}</li>)}
            </ul>
          </div>
        )
      )}
      <div className="flex items-center gap-2">
        <Button variant="primary" disabled={!parsed || !!parsed.errors.length || up.isPending} onClick={() => parsed && up.mutate(parsed.rows)}>
          {up.isPending ? <Spinner /> : <Upload size={15} aria-hidden />} 런 목록 올리기{parsed && !parsed.errors.length ? ` (${parsed.rows.length})` : ''}
        </Button>
        <details className="text-xs text-muted">
          <summary className="cursor-pointer">본보기 CSV</summary>
          <pre className="mono mt-1 whitespace-pre-wrap break-all bg-bg rounded p-2">{TEMPLATE}</pre>
        </details>
      </div>
      {up.isSuccess && (
        <div role="status" className="rounded border border-success/40 bg-success/10 px-3 py-2 text-xs">
          런 목록을 올렸습니다 — 새로 {up.data.added} · 고침 {up.data.updated} · 그대로 {up.data.unchanged} · 목록 전체 {up.data.listed}
        </div>
      )}
      {up.isError && <QueryError error={up.error} what="런 목록을 올리지 못했습니다" />}
    </Section>
  )
}

function RunIntake({ campaign: c }: { campaign: Campaign }) {
  const refresh = useCampaignRefresh(c.campaign_id)
  const [runKey, setRunKey] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [kfile, setKfile] = useState<File | null>(null)
  const [sessionId, setSessionId] = useState('')
  const [prog, setProg] = useState<UploadProgress | null>(null)
  const abort = useRef<AbortController | null>(null)
  const intake = useMutation({
    mutationFn: () => {
      const ac = new AbortController()
      abort.current = ac
      setProg({ loaded: 0, total: (file?.size ?? 0) + (kfile?.size ?? 0) || null })
      return reportIntake({
        file: file!, kfile, session_id: sessionId || undefined, session_name: sessionId ? undefined : `${c.name} 반입`,
        project: c.project ?? undefined, dev_rev: c.dev_rev ?? undefined, campaign_id: c.campaign_id, run_key: runKey,
      }, { onProgress: setProg, signal: ac.signal })
    },
    onSettled: () => { setProg(null); refresh() },   // 거절도 런에 까닭을 남긴다 — 실패해도 새로
    onSuccess: (r) => { setFile(null); setKfile(null); setRunKey(''); if (!sessionId) setSessionId(r.session_id) },
  })
  const cancelled = intake.isError && axios.isCancel(intake.error)
  return (
    <Section title="리포트 반입(런 하나)">
      <p className="text-xs text-muted">
        런 목록에 있는 run_key 로 리포트 HTML(.gz · 묶음 zip 도)을 받습니다. 세션을 고르지 않으면 「{c.name} 반입」 세션을 새로 만들고, 다음 반입은 그 세션에 넣습니다.
        세션 화면 「리포트」 의 「K 한 번에」 에서도 캠페인 · 런 열쇠를 고를 수 있습니다.
      </p>
      <CampaignRunFields fixedCampaign campaignId={c.campaign_id} runKey={runKey} onRunKey={setRunKey} />
      <FormField label="리포트 HTML">
        <input type="file" accept=".html,.htm,.gz,.zip,.tar,.tgz" className="text-xs" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      </FormField>
      <FormField label="원본 K파일(선택)">
        <input type="file" accept=".k,.key,.dyn,.gz" className="text-xs" onChange={(e) => setKfile(e.target.files?.[0] ?? null)} />
      </FormField>
      <div className="space-y-1">
        <div className="text-xs font-medium text-muted">넣을 세션(비우면 새로)</div>
        <SessionPicker scope="mine" value={sessionId} onChange={(id) => setSessionId(id)} placeholder="새 세션 만들기" />
      </div>
      {intake.isPending && <UploadBar progress={prog} label="리포트를 올리는 중" onCancel={() => abort.current?.abort()} />}
      <Button variant="primary" disabled={!file || !runKey || intake.isPending} onClick={() => intake.mutate()}>
        {intake.isPending ? <Spinner /> : <Upload size={15} aria-hidden />} 반입
      </Button>
      {intake.isSuccess && (
        <div role="status" className="rounded border border-success/40 bg-success/10 px-3 py-2 text-xs">
          {intake.data.ingest_state === 'skipped'
            ? <>런 {intake.data.run_key} 은 같은 내용의 리포트를 이미 가졌습니다 — 건너뛰었습니다. </>
            : <>런 {intake.data.run_key} 의 리포트로 받았습니다. </>}
          <Link to={`/reports/${intake.data.report_id}`} className="text-primary underline">리포트 열기</Link>
        </div>
      )}
      {cancelled ? <div role="alert" className="text-xs text-warning">올리기를 멈췄습니다.</div>
        : intake.isError && <QueryError error={intake.error} what="반입하지 못했습니다(거절이면 런에 까닭이 남습니다)" />}
    </Section>
  )
}

function IngestTable({ campaign: c }: { campaign: Campaign }) {
  const [sp, setSp] = useSearchParams()
  const state = sp.get('state') ?? ''
  const offset = Math.max(0, Number(sp.get('offset')) || 0)
  const set = (k: string, v: string | number | null) => { const n = new URLSearchParams(sp); if (v === null || v === '' || v === 0) n.delete(k); else n.set(k, String(v)); if (k !== 'offset') n.delete('offset'); setSp(n, { replace: true }) }
  const st = useQuery({
    queryKey: ['campaign-ingest', c.campaign_id, state, offset],
    queryFn: () => ingestStatus(c.campaign_id, { state, limit: LIMIT, offset }),
    placeholderData: (p) => p,
  })
  const counts = st.data?.counts
  return (
    <Section title="적재 상태" right={
      <FormField label="상태" className="w-48">
        <Select value={state} onChange={(e) => set('state', e.target.value)}>
          <option value="">모두{counts ? ` (${counts.listed})` : ''}</option>
          {RUN_STATES.map((s) => <option key={s} value={s}>{RUN_STATE_LABEL[s]}{counts ? ` (${counts[s]})` : ''}</option>)}
        </Select>
      </FormField>
    }>
      {st.isLoading ? <Spinner /> : st.isError ? <QueryError error={st.error} onRetry={() => st.refetch()} what="적재 상태를 불러오지 못했습니다" />
        : !st.data?.runs.length ? (
          state ? <EmptyState title={`「${RUN_STATE_LABEL[state] ?? state}」 런이 없습니다`} />
            : <EmptyState title="런 목록이 비었습니다" hint="위에서 매니페스트를 올리십시오." />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-xs" aria-label="적재 상태 표">
                <thead className="text-muted">
                  <tr className="text-left border-b border-border">
                    <th className="py-1.5 pr-2">run_key</th><th className="px-2">DOE</th><th className="px-2 text-right">pitch</th><th className="px-2 text-right">roll</th>
                    <th className="px-2">상태</th><th className="px-2">리포트</th><th className="px-2">지문</th><th className="px-2">받은 때</th><th className="px-2">거절 까닭</th>
                  </tr>
                </thead>
                <tbody>
                  {st.data.runs.map((r) => (
                    <tr key={r.run_key} className="border-t border-border/60 align-top">
                      <td className="py-1.5 pr-2 mono break-all">{r.run_key}</td>
                      <td className="px-2">{r.doe ?? '—'}</td>
                      <td className="px-2 text-right tabular-nums">{r.pitch ?? '—'}</td>
                      <td className="px-2 text-right tabular-nums">{r.roll ?? '—'}</td>
                      <td className="px-2"><StateBadge state={r.ingest_state} /></td>
                      <td className="px-2">{r.report_id ? <Link to={`/reports/${r.report_id}`} className="text-primary hover:underline mono">{r.report_id.slice(-8)}</Link> : '—'}</td>
                      <td className="px-2 mono" title={r.content_sha256 ?? undefined}>{r.content_sha256 ? r.content_sha256.slice(0, 12) : '—'}</td>
                      <td className="px-2 whitespace-nowrap text-muted">{fmtDate(r.ingested_at)}</td>
                      <td className="px-2 text-danger break-words max-w-[24rem]">{r.reject_reason ?? ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination className="flex items-center gap-2" offset={offset} limit={LIMIT} count={st.data.runs.length} total={st.data.matched}
                        onChange={(o) => set('offset', o)} />
          </>
        )}
    </Section>
  )
}

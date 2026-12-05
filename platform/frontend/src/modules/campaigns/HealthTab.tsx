// 캠페인 건강 탭 — 건강 문턱(고치기 · 기본값으로) · 런 건강 표(머리 줄 · 판정 · 제외 까닭) · 출처(설정 세대 · 섞임 · 출처 빈 런) · 필수 추출(고치기) · d3plot 삭제 허가(조회만)
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Plus, RotateCcw, Save, Trash2 } from 'lucide-react'
import { Badge, Button, EmptyState, FormField, Input, Select, Spinner } from '@/shared/ui/ui'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { label } from '@/shared/lib/labels'
import {
  deletionClearance, healthTable, provenance, setRequired, setThresholds, THRESHOLD_INFO, THRESHOLD_KEYS,
  type Campaign, type RequiredItem, type ThresholdKey,
} from './api'
import { CLEARANCE_LABEL, CLEARANCE_REASON_LABEL, CLEARANCE_TONE, HEALTH_LABEL, num, REASON_LABEL } from './labels'
import { Reasons, Section, useCampaignRefresh, ValidityBadge } from './parts'

const LIMIT = 100
const HEALTH_COLS: Array<[string, string]> = ['normal_termination', 'energy_ratio_max', 'hg_over_ie_max', 'added_mass_pct_device', 'ke0_measured',
  'ke0_expected', 'contact_energy_min_mJ', 'nan_onset_ms'].map((k) => [k, HEALTH_LABEL[k]])

export function HealthTab({ campaign: c }: { campaign: Campaign }) {
  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <PanelBoundary name="건강 문턱"><Thresholds campaign={c} /></PanelBoundary>
        <PanelBoundary name="필수 추출"><Required campaign={c} /></PanelBoundary>
      </div>
      <PanelBoundary name="런 건강 표"><Health campaign={c} /></PanelBoundary>
      <PanelBoundary name="출처"><ProvenanceView campaign={c} /></PanelBoundary>
      <PanelBoundary name="삭제 허가"><Clearance campaign={c} /></PanelBoundary>
    </div>
  )
}

function Thresholds({ campaign: c }: { campaign: Campaign }) {
  const refresh = useCampaignRefresh(c.campaign_id)
  const tb = c.health_thresholds
  const [vals, setVals] = useState<Record<ThresholdKey, string>>(() =>
    Object.fromEntries(THRESHOLD_KEYS.map((k) => [k, tb.changed.includes(k) ? String(tb.values[k]) : ''])) as Record<ThresholdKey, string>)
  const [errs, setErrs] = useState<string[]>([])
  const save = useMutation({ mutationFn: (body: Partial<Record<ThresholdKey, number>>) => setThresholds(c.campaign_id, body), onSuccess: refresh })
  const submit = (reset = false) => {
    const body: Partial<Record<ThresholdKey, number>> = {}
    const e: string[] = []
    if (!reset) {
      for (const k of THRESHOLD_KEYS) {
        const t = vals[k].trim()
        if (!t) continue
        const n = Number(t)
        const info = THRESHOLD_INFO[k]
        if (!Number.isFinite(n)) e.push(`${info.label}: 수가 아닙니다`)
        else if (info.min === 'gt0' && !(n > 0)) e.push(`${info.label}: 0 보다 커야 합니다`)
        else if (info.min === 'ge0' && n < 0) e.push(`${info.label}: 0 이상이어야 합니다`)
        else body[k] = n
      }
    }
    setErrs(e)
    if (e.length) return
    if (reset) setVals(Object.fromEntries(THRESHOLD_KEYS.map((k) => [k, ''])) as Record<ThresholdKey, string>)
    save.mutate(body)
  }
  return (
    <Section title="건강 문턱" right={<span className="mono text-[11px] text-muted" title="문턱 묶음 이름표 — 런의 thresholds_ref">{tb.ref}</span>}>
      <p className="text-xs text-muted">판정은 읽을 때 셉니다 — 바꾸면 곧바로 건강 표 · 분석에 듭니다. 빈 칸은 기본값입니다. 미끄럼 에너지는 문턱이 없습니다.</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {THRESHOLD_KEYS.map((k) => (
          <FormField key={k} label={THRESHOLD_INFO[k].label} hint={`${THRESHOLD_INFO[k].hint} · 기본 ${tb.defaults[k]}`}>
            <Input type="number" step="any" value={vals[k]} placeholder={`기본 ${tb.defaults[k]}`} onChange={(e) => setVals((o) => ({ ...o, [k]: e.target.value }))} />
          </FormField>
        ))}
      </div>
      {errs.length > 0 && <ul role="alert" className="list-disc pl-5 text-xs text-danger">{errs.map((e) => <li key={e}>{e}</li>)}</ul>}
      <div className="flex gap-2">
        <Button variant="primary" disabled={save.isPending} onClick={() => submit()}>{save.isPending ? <Spinner /> : <Save size={14} aria-hidden />} 문턱 저장</Button>
        <Button variant="ghost" disabled={save.isPending} onClick={() => submit(true)}><RotateCcw size={14} aria-hidden /> 모두 기본값으로</Button>
      </div>
      {save.isSuccess && <div role="status" className="text-xs text-success">{save.data.thresholds.changed.length ? `문턱을 바꿨습니다 — ${save.data.thresholds.changed.map((k) => THRESHOLD_INFO[k].label).join(', ')}` : '문턱을 기본값으로 두었습니다'}</div>}
      {save.isError && <QueryError error={save.error} what="문턱을 저장하지 못했습니다" />}
    </Section>
  )
}

type ReqRow = { field: string; parts: string; states: 'all' | 'sampled' }
function Required({ campaign: c }: { campaign: Campaign }) {
  const refresh = useCampaignRefresh(c.campaign_id)
  const [rows, setRows] = useState<ReqRow[]>(() => (c.required_extractions ?? []).map((r) => ({ field: r.field, parts: (r.parts ?? []).join(', '), states: r.states })))
  const [errs, setErrs] = useState<string[]>([])
  const save = useMutation({ mutationFn: (items: RequiredItem[]) => setRequired(c.campaign_id, items), onSuccess: refresh })
  const upd = (i: number, patch: Partial<ReqRow>) => setRows((o) => o.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  const submit = () => {
    const e: string[] = []
    const items: RequiredItem[] = rows.map((r, i) => {
      const parts = r.parts.split(/[,\s;]+/).filter(Boolean).map(Number)
      if (!r.field.trim()) e.push(`${i + 1}번째: 장 이름이 비었습니다`)
      if (parts.some((n) => !Number.isInteger(n) || n <= 0)) e.push(`${i + 1}번째: 파트는 양의 정수를 쉼표로`)
      return { field: r.field.trim(), parts: parts.length ? [...new Set(parts)].sort((a, b) => a - b) : null, states: r.states }
    })
    setErrs(e)
    if (!e.length) save.mutate(items)
  }
  return (
    <Section title="필수 추출" right={<Button size="sm" variant="ghost" onClick={() => setRows((o) => [...o, { field: '', parts: '', states: 'all' }])}><Plus size={13} aria-hidden /> 항목</Button>}>
      <p className="text-xs text-muted">d3plot 을 지우기 전에 DynaForge 에 들어와 있어야 할 추출입니다. 목록이 없으면 모든 런의 삭제가 보류됩니다. 빈 목록으로 저장하면 지웁니다.</p>
      {!rows.length ? <div className="text-xs text-warning">필수 추출이 없습니다.</div> : (
        <ul className="space-y-2">
          {rows.map((r, i) => (
            <li key={i} className="flex flex-wrap items-end gap-2">
              <FormField label={`장 ${i + 1}`} className="w-40"><Input value={r.field} onChange={(e) => upd(i, { field: e.target.value })} placeholder="예 stress" /></FormField>
              <FormField label="파트(비우면 모두)" className="w-40"><Input value={r.parts} onChange={(e) => upd(i, { parts: e.target.value })} placeholder="예 12, 15" /></FormField>
              <FormField label="상태" className="w-32">
                <Select value={r.states} onChange={(e) => upd(i, { states: e.target.value as ReqRow['states'] })}>
                  <option value="all">모든 상태</option><option value="sampled">표본 상태</option>
                </Select>
              </FormField>
              <Button size="sm" variant="ghost" aria-label={`장 ${i + 1} 빼기`} onClick={() => setRows((o) => o.filter((_, j) => j !== i))}><Trash2 size={13} aria-hidden /></Button>
            </li>
          ))}
        </ul>
      )}
      {errs.length > 0 && <ul role="alert" className="list-disc pl-5 text-xs text-danger">{errs.map((e) => <li key={e}>{e}</li>)}</ul>}
      <Button variant="primary" disabled={save.isPending} onClick={submit}>{save.isPending ? <Spinner /> : <Save size={14} aria-hidden />} 필수 추출 저장</Button>
      {save.isSuccess && <div role="status" className="text-xs text-success">{save.data.required_extractions?.length ? `필수 추출 ${save.data.required_extractions.length}항목` : '필수 추출 목록을 지웠습니다 — 모든 런의 삭제가 보류됩니다'}</div>}
      {save.isError && <QueryError error={save.error} what="필수 추출을 저장하지 못했습니다" />}
    </Section>
  )
}

function Health({ campaign: c }: { campaign: Campaign }) {
  const [sp, setSp] = useSearchParams()
  const all = sp.get('all') === '1'
  const offset = Math.max(0, Number(sp.get('hoff')) || 0)
  const set = (k: string, v: string | null) => { const n = new URLSearchParams(sp); if (v) n.set(k, v); else n.delete(k); setSp(n, { replace: true }) }
  const h = useQuery({
    queryKey: ['campaign-health', c.campaign_id, all, offset],
    queryFn: () => healthTable(c.campaign_id, { include_invalid: all, limit: LIMIT, offset }),
    placeholderData: (p) => p,
  })
  const hd = h.data?.header
  return (
    <Section title="런 건강 표" right={
      <label className="text-xs inline-flex items-center gap-1.5">
        <input type="checkbox" checked={all} onChange={(e) => { const n = new URLSearchParams(sp); if (e.target.checked) n.set('all', '1'); else n.delete('all'); n.delete('hoff'); setSp(n, { replace: true }) }} />
        제외된 런도 보기(무효 · 대체 · 출처 없음)
      </label>
    }>
      {h.isLoading ? <Spinner /> : h.isError ? <QueryError error={h.error} onRetry={() => h.refetch()} what="건강 표를 불러오지 못했습니다" /> : hd && (
        <>
          <div role="status" className="text-xs">
            <b>유효 {hd.included} / 전체 {hd.total}</b>
            <span className="text-muted"> · 유효 {hd.valid} · 주의 {hd.warn} · 무효 {hd.invalid}</span>
            {Object.entries(hd.excluded_by).map(([k, n]) => <span key={k} className="text-muted"> · <span title={k}>{label(REASON_LABEL, k)}</span> {n}</span>)}
          </div>
          {!h.data!.runs.length ? <EmptyState title={all ? '런이 없습니다' : '통계에 넣는 런이 없습니다'} hint={all ? undefined : '「제외된 런도 보기」 로 까닭을 보십시오.'} /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs" aria-label="런 건강 표">
                <thead className="text-muted">
                  <tr className="text-left border-b border-border">
                    <th className="py-1.5 pr-2">run_key</th><th className="px-2">판정</th><th className="px-2">까닭</th><th className="px-2">제외</th>
                    {HEALTH_COLS.map(([k, l]) => <th key={k} className="px-2 text-right" title={k}>{l}</th>)}
                    <th className="px-2">세대</th><th className="px-2">리포트</th>
                  </tr>
                </thead>
                <tbody>
                  {h.data!.runs.map((r) => (
                    <tr key={r.run_key} className="border-t border-border/60 align-top">
                      <td className="py-1.5 pr-2 mono break-all">{r.run_key}</td>
                      <td className="px-2"><ValidityBadge status={r.validity.status} /></td>
                      <td className="px-2"><Reasons items={r.validity.reasons} /></td>
                      <td className="px-2"><Reasons items={r.excluded_by} /></td>
                      {HEALTH_COLS.map(([k]) => {
                        const v = r.health?.[k]
                        return <td key={k} className="px-2 text-right tabular-nums">{typeof v === 'boolean' ? (v ? '예' : '아니오') : typeof v === 'number' ? num(v) : '—'}</td>
                      })}
                      <td className="px-2">{r.config_generation ?? '—'}</td>
                      <td className="px-2">{r.report_id ? <Link to={`/reports/${r.report_id}`} className="text-primary hover:underline">열기</Link> : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination className="flex items-center gap-2" offset={offset} limit={LIMIT} count={h.data!.runs.length} total={h.data!.matched} onChange={(o) => set('hoff', o ? String(o) : null)} />
        </>
      )}
    </Section>
  )
}

function ProvenanceView({ campaign: c }: { campaign: Campaign }) {
  const [gen, setGen] = useState('')
  const [offset, setOffset] = useState(0)
  const p = useQuery({
    queryKey: ['campaign-health', c.campaign_id, 'provenance', gen, offset],
    queryFn: () => provenance(c.campaign_id, { config_generation: gen, limit: LIMIT, offset }),
    placeholderData: (x) => x,
  })
  const d = p.data
  return (
    <Section title="출처 · 설정 세대" right={d && (
      <FormField label="세대" className="w-44">
        <Select value={gen} onChange={(e) => { setGen(e.target.value); setOffset(0) }}>
          <option value="">모두</option>
          {d.generations.filter((g) => g.config_generation).map((g) => <option key={g.config_generation!} value={g.config_generation!}>{g.config_generation} ({g.runs})</option>)}
        </Select>
      </FormField>
    )}>
      {p.isLoading ? <Spinner /> : p.isError ? <QueryError error={p.error} onRetry={() => p.refetch()} what="출처를 불러오지 못했습니다" /> : d && (
        <>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs" role="status">
            <span>목록 {d.counts.listed}</span><span>출처 있음 {d.counts.with_provenance}</span>
            <span className={d.counts.provenance_missing ? 'text-warning' : ''}>출처 없음 {d.counts.provenance_missing}</span>
            <span>대체됨 {d.counts.superseded}</span>
            <span>세대 {d.generations.map((g) => `${g.config_generation ?? '(이름표 없음)'} ${g.runs}`).join(' · ') || '—'}</span>
            {d.mixed_config && <Badge tone="canceled" title="mixed_config">세대가 섞였습니다</Badge>}
          </div>
          {!d.runs.length ? <EmptyState title="런이 없습니다" /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs" aria-label="출처 표">
                <thead className="text-muted"><tr className="text-left border-b border-border">
                  <th className="py-1.5 pr-2">run_key</th><th className="px-2">세대</th><th className="px-2">대체한 런</th><th className="px-2">출처</th>
                </tr></thead>
                <tbody>
                  {d.runs.map((r) => (
                    <tr key={r.run_key} className="border-t border-border/60 align-top">
                      <td className="py-1.5 pr-2 mono break-all">{r.run_key}</td>
                      <td className="px-2">{r.config_generation ?? '—'}</td>
                      <td className="px-2 mono">{r.superseded_by ?? '—'}</td>
                      <td className="px-2 mono text-[11px] text-muted break-all">
                        {r.provenance ? Object.entries(r.provenance).map(([k, v]) => `${k}=${typeof v === 'object' ? JSON.stringify(v) : String(v)}`).join(' · ') : <span className="text-warning">없음</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination className="flex items-center gap-2" offset={offset} limit={LIMIT} count={d.runs.length} total={d.matched} onChange={setOffset} />
        </>
      )}
    </Section>
  )
}

function Clearance({ campaign: c }: { campaign: Campaign }) {
  const [status, setStatus] = useState('')
  const [offset, setOffset] = useState(0)
  const q = useQuery({
    queryKey: ['campaign-clearance', c.campaign_id, status, offset],
    queryFn: () => deletionClearance(c.campaign_id, { status, limit: LIMIT, offset }),
    placeholderData: (x) => x,
  })
  const d = q.data
  return (
    <Section title="d3plot 삭제 허가(조회만)" right={
      <FormField label="허가 상태" className="w-40">
        <Select value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0) }}>
          <option value="">모두</option>
          {['allow', 'hold', 'deleted'].map((s) => <option key={s} value={s}>{CLEARANCE_LABEL[s]}</option>)}
        </Select>
      </FormField>
    }>
      <p className="text-xs text-muted">지우기는 KooChainRun 이 합니다 — 여기서는 런마다 지워도 되는지와 빠진 추출만 봅니다.</p>
      {q.isLoading ? <Spinner /> : q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="삭제 허가를 불러오지 못했습니다" /> : d && (
        <>
          <div className="text-xs" role="status">
            <b>삭제 허가 {d.header.allow} / 전체 {d.header.total}</b><span className="text-muted"> · 보류 {d.header.hold} · 이미 지움 {d.header.deleted}</span>
            {Object.entries(d.header.reasons).map(([k, n]) => <span key={k} className="text-muted"> · <span title={k}>{label(CLEARANCE_REASON_LABEL, k)}</span> {n}</span>)}
          </div>
          {!d.runs.length ? <EmptyState title="런이 없습니다" /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs" aria-label="삭제 허가 표">
                <thead className="text-muted"><tr className="text-left border-b border-border">
                  <th className="py-1.5 pr-2">run_key</th><th className="px-2">허가</th><th className="px-2">까닭</th><th className="px-2">빠진 추출</th><th className="px-2">피크 출처</th>
                </tr></thead>
                <tbody>
                  {d.runs.map((r) => (
                    <tr key={r.run_key} className="border-t border-border/60 align-top">
                      <td className="py-1.5 pr-2 mono break-all">{r.run_key}</td>
                      <td className="px-2"><Badge tone={CLEARANCE_TONE[r.clearance.status]} title={r.clearance.status}>{CLEARANCE_LABEL[r.clearance.status]}</Badge></td>
                      <td className="px-2"><Reasons items={r.clearance.reasons} map={CLEARANCE_REASON_LABEL} /></td>
                      <td className="px-2">{r.clearance.missing.length
                        ? r.clearance.missing.map((m, i) => <div key={i}>{String(m.field ?? '')} — {label(CLEARANCE_REASON_LABEL, String(m.reason ?? ''))}{Array.isArray(m.parts_missing) ? ` (${(m.parts_missing as number[]).join(',')})` : ''}</div>)
                        : '—'}</td>
                      <td className="px-2">{r.peak_provenance.known
                        ? <>{r.peak_provenance.peak_source ?? '?'}{r.peak_provenance.states_total != null ? ` · ${r.peak_provenance.states_read ?? '?'}/${r.peak_provenance.states_total}` : ''}{r.peak_provenance.peak_may_be_missed ? <span className="text-warning"> · 피크를 놓쳤을 수 있음</span> : ''}</>
                        : <span className="text-muted">모름</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination className="flex items-center gap-2" offset={offset} limit={LIMIT} count={d.runs.length} total={d.matched} onChange={setOffset} />
        </>
      )}
    </Section>
  )
}

// 캠페인 묶음 탭 — 보고서용 묶음 짓기(표 · 그림 · 기준 시각 · 다른 캠페인 함께 · 같은 주소의 다음 판) · 판 보기(머리 · 판 목록 · 숫자 쪽) · 두 판 차이. 연 묶음 · 판은 주소에 남는다
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { FileStack, GitCompare, Hammer } from 'lucide-react'
import { Badge, Button, EmptyState, FormField, Input, Select, Spinner } from '@/shared/ui/ui'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { fmtDate } from '@/shared/lib/cn'
import {
  BUNDLE_METRICS, buildBundle, bundleDiff, getBundle, latestBundle, listCampaigns,
  type BundleKind, type BundleSpec, type BundleView, type Campaign,
} from './api'
import { num } from './labels'
import { Section } from './parts'

const KINDS = Object.keys(BUNDLE_METRICS) as BundleKind[]
const EXTS = ['png', 'svg', 'jpg', 'jpeg', 'webp', 'gif']
const ITEMS = 200

export function BundlesTab({ campaign: c }: { campaign: Campaign }) {
  const [sp, setSp] = useSearchParams()
  const opened = sp.get('bundle') ?? ''
  const version = Number(sp.get('v')) || undefined
  const open = (id: string | null, v?: number) => {
    const n = new URLSearchParams(sp)
    if (id) n.set('bundle', id); else n.delete('bundle')
    if (v) n.set('v', String(v)); else n.delete('v')
    setSp(n, { replace: true })
  }
  const latest = useQuery({ queryKey: ['campaign-bundle', c.campaign_id, 'latest'], queryFn: () => latestBundle(c.campaign_id) })
  const bid = opened || latest.data?.bundle_id || ''
  return (
    <div className="space-y-4">
      <PanelBoundary name="묶음 짓기"><Build campaign={c} current={latest.data ?? null} onBuilt={(id, v) => { open(id, v); void latest.refetch() }} /></PanelBoundary>
      {latest.isLoading ? <Spinner /> : latest.isError ? <QueryError error={latest.error} onRetry={() => latest.refetch()} what="묶음을 불러오지 못했습니다" />
        : !bid ? <EmptyState title="이 캠페인을 담은 묶음이 없습니다" hint="위에서 표를 고르고 「묶음 짓기」 를 누릅니다." />
        : <PanelBoundary name="묶음 보기" resetKey={`${bid}:${version}`}><View bundleId={bid} version={version} onVersion={(v) => open(bid, v)} /></PanelBoundary>}
    </div>
  )
}

function Build({ campaign: c, current, onBuilt }: { campaign: Campaign; current: BundleView | null; onBuilt: (id: string, v: number) => void }) {
  const [kinds, setKinds] = useState<Record<BundleKind, boolean>>({ runs: true, case_metrics: true, part_peaks: false })
  const [metrics, setMetrics] = useState<Record<BundleKind, string[]>>({ runs: BUNDLE_METRICS.runs.defaults, case_metrics: BUNDLE_METRICS.case_metrics.defaults, part_peaks: BUNDLE_METRICS.part_peaks.defaults })
  const [parts, setParts] = useState('')
  const [figs, setFigs] = useState(false)
  const [exts, setExts] = useState<string[]>(['png', 'svg'])
  const [roles, setRoles] = useState('')
  const [inv, setInv] = useState(false)
  const [asOf, setAsOf] = useState('')
  const [label, setLabel] = useState('')
  const [others, setOthers] = useState<string[]>([])
  const [nextOf, setNextOf] = useState(false)
  const [errs, setErrs] = useState<string[]>([])
  const camps = useQuery({ queryKey: ['campaigns', 'pick'], queryFn: () => listCampaigns({ limit: 200, offset: 0 }), staleTime: 30_000 })
  const build = useMutation({ mutationFn: buildBundle, onSuccess: (b) => onBuilt(b.bundle_id, b.version) })
  const toggle = <T,>(xs: T[], x: T) => (xs.includes(x) ? xs.filter((y) => y !== x) : [...xs, x])
  const submit = () => {
    const e: string[] = []
    const tables: BundleSpec['tables'] = []
    for (const k of KINDS) {
      if (!kinds[k]) continue
      if (!metrics[k].length) e.push(`${BUNDLE_METRICS[k].label}: 지표를 하나 이상 고릅니다`)
      const t: BundleSpec['tables'][number] = { kind: k, metrics: metrics[k] }
      if (k === 'part_peaks' && parts.trim()) {
        const ps = parts.split(/[,\s;]+/).filter(Boolean).map(Number)
        if (ps.some((n) => !Number.isInteger(n) || n <= 0)) e.push('파트 피크: 파트는 양의 정수를 쉼표로')
        else t.parts = ps
      }
      tables.push(t)
    }
    if (!tables.length) e.push('표를 하나 이상 고릅니다')
    if (figs && !exts.length) e.push('그림 확장자를 하나 이상 고릅니다')
    let as_of: string | undefined
    if (asOf) {
      const d = new Date(asOf)
      if (Number.isNaN(d.getTime())) e.push('기준 시각을 읽지 못했습니다'); else as_of = d.toISOString()
    }
    setErrs(e)
    if (e.length) return
    const spec: BundleSpec = { tables, include_invalid: inv }
    if (figs) spec.figures = { exts, roles: roles.split(/[,\s]+/).filter(Boolean).length ? roles.split(/[,\s]+/).filter(Boolean) : undefined }
    build.mutate({ campaign_ids: [c.campaign_id, ...others], spec, as_of, label: label.trim() || undefined, bundle_id: nextOf && current ? current.bundle_id : undefined })
  }
  return (
    <Section title="보고서용 묶음 짓기">
      <p className="text-xs text-muted">캠페인 숫자 · 그림 재료를 판으로 굳힙니다(숫자 하나가 한 줄 — 항목 열쇠 · 값 · 단위 · 출처 경로). 넣는 런은 건강 표와 같습니다. 같은 주소로 다시 지으면 숫자가 같을 때 판을 올리지 않습니다.</p>
      <div className="grid gap-3 md:grid-cols-3">
        {KINDS.map((k) => (
          <fieldset key={k} className="rounded border border-border p-2 text-xs space-y-1">
            <legend className="px-1"><label className="inline-flex items-center gap-1.5 font-medium text-sm"><input type="checkbox" checked={kinds[k]} onChange={(e) => setKinds((o) => ({ ...o, [k]: e.target.checked }))} /> {BUNDLE_METRICS[k].label}</label></legend>
            <div className="flex flex-wrap gap-x-3 gap-y-1">
              {BUNDLE_METRICS[k].all.map((m) => (
                <label key={m} className="inline-flex items-center gap-1 mono"><input type="checkbox" disabled={!kinds[k]} checked={metrics[k].includes(m)} onChange={() => setMetrics((o) => ({ ...o, [k]: toggle(o[k], m) }))} /> {m}</label>
              ))}
            </div>
            {k === 'part_peaks' && kinds[k] && <FormField label="파트(비우면 모두)"><Input value={parts} onChange={(e) => setParts(e.target.value)} placeholder="12, 15" /></FormField>}
          </fieldset>
        ))}
      </div>
      <div className="flex flex-wrap items-end gap-4 text-xs">
        <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={figs} onChange={(e) => setFigs(e.target.checked)} /> 그림 인용(리포트 매체)</label>
        {figs && (
          <>
            <span className="inline-flex flex-wrap gap-2">{EXTS.map((x) => <label key={x} className="inline-flex items-center gap-1"><input type="checkbox" checked={exts.includes(x)} onChange={() => setExts((o) => toggle(o, x))} /> {x}</label>)}</span>
            <FormField label="역할(비우면 모두)" className="w-48"><Input value={roles} onChange={(e) => setRoles(e.target.value)} placeholder="sphere_map, hotspot" /></FormField>
          </>
        )}
        <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={inv} onChange={(e) => setInv(e.target.checked)} /> 제외 까닭이 있는 런도</label>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <FormField label="기준 시각(그때까지 받은 리포트만 · 비우면 지금)" className="w-72"><Input type="datetime-local" value={asOf} onChange={(e) => setAsOf(e.target.value)} /></FormField>
        <FormField label="이름표" className="w-56"><Input value={label} onChange={(e) => setLabel(e.target.value)} maxLength={255} /></FormField>
        <FormField label="함께 담을 다른 캠페인" className="w-72">
          <Select multiple value={others} onChange={(e) => setOthers(Array.from(e.target.selectedOptions, (o) => o.value))} className="h-20">
            {(camps.data?.campaigns ?? []).filter((x) => x.campaign_id !== c.campaign_id).map((x) => <option key={x.campaign_id} value={x.campaign_id}>{x.name}</option>)}
          </Select>
        </FormField>
      </div>
      {current && (
        <label className="text-xs flex items-center gap-1.5">
          <input type="checkbox" checked={nextOf} onChange={(e) => setNextOf(e.target.checked)} />
          지금 묶음 <span className="mono">{current.bundle_id}</span> 의 다음 판으로(캠페인 · 명세가 같아야 합니다 — 다르면 새 주소로 짓습니다)
        </label>
      )}
      {errs.length > 0 && <ul role="alert" className="list-disc pl-5 text-xs text-danger">{errs.map((e) => <li key={e}>{e}</li>)}</ul>}
      <Button variant="primary" disabled={build.isPending} onClick={submit}>{build.isPending ? <Spinner /> : <Hammer size={15} aria-hidden />} 묶음 짓기</Button>
      {build.isSuccess && (
        <div role="status" className="text-xs rounded border border-success/40 bg-success/10 px-3 py-2">
          {build.data.unchanged ? <>숫자가 같아 판을 올리지 않았습니다 — {build.data.bundle_id} 판 {build.data.version}</>
            : <>묶음 {build.data.bundle_id} 판 {build.data.version} — 숫자 {build.data.counts.items} · 표 {build.data.counts.tables} · 그림 {build.data.counts.figures}
              {build.data.changes_counts ? ` · 앞 판 대비 더해짐 ${build.data.changes_counts.added} · 빠짐 ${build.data.changes_counts.removed} · 바뀜 ${build.data.changes_counts.changed}` : ' · 첫 판'}</>}
        </div>
      )}
      {build.isError && <QueryError error={build.error} what="묶음을 짓지 못했습니다" />}
    </Section>
  )
}

function View({ bundleId, version, onVersion }: { bundleId: string; version?: number; onVersion: (v?: number) => void }) {
  const [items, setItems] = useState(false)
  const [offset, setOffset] = useState(0)
  const q = useQuery({
    queryKey: ['campaign-bundle', bundleId, version, items, offset],
    queryFn: () => getBundle(bundleId, { version, items, limit: ITEMS, offset }),
    placeholderData: (p) => p,
  })
  const b = q.data
  return (
    <div className="space-y-4">
      <Section title={<span className="inline-flex items-center gap-2"><FileStack size={14} aria-hidden /> 묶음 <span className="mono">{bundleId}</span></span>} right={b && (
        <FormField label="판" className="w-36">
          <Select value={String(version ?? b.latest_version)} onChange={(e) => onVersion(Number(e.target.value) === b.latest_version ? undefined : Number(e.target.value))}>
            {b.versions.map((v) => <option key={v.version} value={v.version}>판 {v.version}{v.version === b.latest_version ? '(마지막)' : ''}</option>)}
          </Select>
        </FormField>
      )}>
        {q.isLoading ? <Spinner /> : q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="묶음을 불러오지 못했습니다" /> : b && (
          <>
            <div className="grid gap-x-6 gap-y-1 text-xs sm:grid-cols-2" role="status">
              <div><span className="text-muted">판 </span>{b.version}{b.label ? ` · ${b.label}` : ''}</div>
              <div><span className="text-muted">기준 시각 </span>{fmtDate(b.as_of)}</div>
              <div><span className="text-muted">지은 때 </span>{fmtDate(b.created_at)}</div>
              <div><span className="text-muted">캠페인 </span><span className="mono">{b.campaign_ids.join(', ')}</span></div>
              <div className="sm:col-span-2"><span className="text-muted">수치 기준 </span>{String(b.basis.line ?? '—')}</div>
              <div><span className="text-muted">앞 판 대비 </span>{b.changes_counts ? `더해짐 ${b.changes_counts.added} · 빠짐 ${b.changes_counts.removed} · 바뀜 ${b.changes_counts.changed}` : '첫 판'}</div>
              <div><span className="text-muted">표 · 그림 </span>{b.tables.length} · {b.figures.length}</div>
            </div>
            <div className="text-xs flex flex-wrap gap-2">
              {b.spec.tables.map((t, i) => <Badge key={i} title={(t.metrics ?? []).join(', ')}>{BUNDLE_METRICS[t.kind]?.label ?? t.kind} · {(t.metrics ?? []).length}지표</Badge>)}
              {b.spec.include_invalid && <Badge tone="canceled">제외 런 포함</Badge>}
            </div>
            <details className="text-xs"><summary className="cursor-pointer text-muted">인용 꼴(ReportArchive)</summary><pre className="mono bg-bg rounded p-2 mt-1 whitespace-pre-wrap break-all">{JSON.stringify(b.citation, null, 1)}</pre></details>
            {b.figures.length > 0 && (
              <details className="text-xs"><summary className="cursor-pointer text-muted">그림 {b.figures.length}</summary>
                <ul className="mt-1 space-y-0.5">{b.figures.map((f, i) => <li key={i} className="mono break-all">{String(f.role ?? '')} · {String(f.name ?? f.file_id ?? '')} · {String(f.sha256 ?? '').slice(0, 12)}</li>)}</ul>
              </details>
            )}
            <label className="text-xs inline-flex items-center gap-1.5"><input type="checkbox" checked={items} onChange={(e) => { setItems(e.target.checked); setOffset(0) }} /> 숫자 항목 보기</label>
            {items && b.items && (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs" aria-label="묶음 숫자">
                    <thead className="text-muted"><tr className="text-left border-b border-border"><th className="py-1 pr-2">항목 열쇠</th><th className="px-2 text-right">값</th><th className="px-2">단위</th><th className="px-2">출처</th></tr></thead>
                    <tbody>{b.items.rows.map((r) => (
                      <tr key={r.item_key} className="border-t border-border/60"><td className="py-1 pr-2 mono break-all">{r.item_key}</td><td className="px-2 text-right tabular-nums">{num(r.value)}</td><td className="px-2">{r.unit}</td><td className="px-2 mono text-muted break-all">{r.source_path}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
                <Pagination className="flex items-center gap-2" offset={offset} limit={ITEMS} count={b.items.rows.length} total={b.items.total} onChange={setOffset} />
              </>
            )}
          </>
        )}
      </Section>
      {b && b.versions.length > 1 && <PanelBoundary name="판 차이"><Diff bundleId={bundleId} versions={b.versions.map((v) => v.version)} /></PanelBoundary>}
    </div>
  )
}

function Diff({ bundleId, versions }: { bundleId: string; versions: number[] }) {
  const last = versions[versions.length - 1]
  const [from, setFrom] = useState(versions[versions.length - 2])
  const [to, setTo] = useState(last)
  const [asked, setAsked] = useState(false)
  const q = useQuery({ queryKey: ['campaign-bundle', bundleId, 'diff', from, to], queryFn: () => bundleDiff(bundleId, { from, to }), enabled: asked, retry: false })
  const d = q.data
  return (
    <Section title="두 판 차이">
      <div className="flex flex-wrap items-end gap-3">
        <FormField label="앞 판" className="w-28"><Select value={from} onChange={(e) => { setFrom(Number(e.target.value)); setAsked(false) }}>{versions.map((v) => <option key={v} value={v}>판 {v}</option>)}</Select></FormField>
        <FormField label="뒤 판" className="w-28"><Select value={to} onChange={(e) => { setTo(Number(e.target.value)); setAsked(false) }}>{versions.map((v) => <option key={v} value={v}>판 {v}</option>)}</Select></FormField>
        <Button variant="outline" disabled={from === to} onClick={() => { setAsked(true); if (asked) void q.refetch() }}><GitCompare size={14} aria-hidden /> 차이 보기</Button>
      </div>
      {asked && (q.isFetching ? <Spinner /> : q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="판 차이를 불러오지 못했습니다" /> : d && (
        <div className="space-y-2 text-xs">
          <div role="status">판 {d.from_version} → {d.to_version} — 더해짐 {d.counts.added} · 빠짐 {d.counts.removed} · 바뀜 {d.counts.changed}</div>
          {d.changed.length > 0 && (
            <table className="w-full"><thead className="text-muted"><tr className="text-left"><th>항목 열쇠</th><th className="text-right">앞</th><th className="text-right">뒤</th><th>단위</th></tr></thead>
              <tbody>{d.changed.slice(0, 500).map((x, i) => <tr key={i} className="border-t border-border/60"><td className="mono break-all">{String(x.item_key)}</td><td className="text-right">{num(x.old as number)}</td><td className="text-right">{num(x.new as number)}</td><td>{String(x.unit ?? '')}</td></tr>)}</tbody>
            </table>
          )}
          {(['added', 'removed'] as const).map((k) => d[k].length > 0 && (
            <details key={k}><summary className="cursor-pointer text-muted">{k === 'added' ? '더해진' : '빠진'} 항목 {d[k].length}</summary>
              <ul className="mono mt-1 space-y-0.5">{d[k].slice(0, 500).map((x, i) => <li key={i} className="break-all">{String(x.item_key)} = {num(x.value as number)} {String(x.unit ?? '')}</li>)}</ul>
            </details>
          ))}
        </div>
      ))}
    </Section>
  )
}

// 해석 온톨로지 찾기 /reports/cae — 리포트를 건너 파트 판정(위험한 것부터) · 하중 경로(고른 칸이 큰 것부터)를 찾는다. 탭 · 거르기 · 쪽은 주소에(find_cae_parts · find_cae_load_paths)
import { Link, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { Badge, Button, Card, CardBody, CardHeader, EmptyState, FormField, Input, Select, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { REPORT_KIND_LABEL, label } from '@/shared/lib/labels'
import {
  CAE_LIMIT, CAE_PATH_SORTS, CAE_PATH_SORT_LABEL, CAE_SEVERITIES, CAE_SEVERITY_LABEL, findCaeLoadPaths, findCaeParts,
  type CaeFoundPart, type CaeFoundPath,
} from './api'

const TONE: Record<string, string> = { CRITICAL: 'failed', WARNING: 'canceled', UNKNOWN: 'default', OK: 'succeeded' }
const num = (v: number | undefined | null, d = 3) => (v == null ? '—' : Number(v.toPrecision(d)).toLocaleString('ko-KR'))
// 런 칸은 「리포트 id 없는 케이스 열쇠」 — 길면 앞뒤만
const run = (c?: string) => (c ? <span className="block text-[10px] text-muted mono truncate max-w-[12rem]" title={c}>{c}</span> : null)

function ReportCell({ r }: { r: { report_id: string; report_label: string | null; kind: string; project: string | null } }) {
  return (
    <td className="py-1.5 pr-2 align-top">
      <Link to={`/reports/${r.report_id}`} className="text-primary hover:underline">{r.report_label || r.project || r.report_id}</Link>
      <span className="block text-[10px] text-muted">{label(REPORT_KIND_LABEL, r.kind)}{r.project ? ` · ${r.project}` : ''}</span>
    </td>
  )
}

export function CaeFindPage() {
  const [sp, setSp] = useSearchParams()
  const tab = sp.get('tab') === 'paths' ? 'paths' : 'parts'
  const get = (k: string) => sp.get(k) ?? ''
  const offset = Math.max(0, Number(sp.get('offset')) || 0)
  const set = (patch: Record<string, string | number | null>) => {
    const next = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === '' || (k === 'offset' && v === 0)) next.delete(k)
      else next.set(k, String(v))
    }
    if (!('offset' in patch)) next.delete('offset')
    setSp(next, { replace: true })
  }
  // 탭을 바꾸면 그 탭의 칸만 남긴다(과제 · 종류는 함께 쓴다)
  const toTab = (t: 'parts' | 'paths') => {
    const next = new URLSearchParams()
    for (const k of ['project', 'kind']) if (sp.get(k)) next.set(k, sp.get(k)!)
    if (t === 'paths') next.set('tab', 'paths')
    setSp(next, { replace: true })
  }
  const parts = useQuery({
    queryKey: ['cae-find', 'parts', get('sev'), get('sf'), get('project'), get('kind'), offset],
    queryFn: () => findCaeParts({ min_severity: get('sev'), max_safety_factor: get('sf'), project: get('project'), kind: get('kind'), offset }),
    enabled: tab === 'parts', placeholderData: (prev) => prev,
  })
  const paths = useQuery({
    queryKey: ['cae-find', 'paths', get('sort'), get('engage'), get('project'), get('kind'), offset],
    queryFn: () => findCaeLoadPaths({ sort: get('sort') || 'impulse_max', min_engage_ratio: get('engage'), project: get('project'), kind: get('kind'), offset }),
    enabled: tab === 'paths', placeholderData: (prev) => prev,
  })
  const q = tab === 'parts' ? parts : paths
  const filtered = ['sev', 'sf', 'project', 'kind', 'sort', 'engage'].some((k) => !!sp.get(k))
  const sfBad = !!get('sf') && !(Number(get('sf')) >= 0)
  const engageBad = !!get('engage') && !(Number(get('engage')) >= 0 && Number(get('engage')) <= 1)

  return (
    <div>
      <PageHeader title="해석 온톨로지 찾기"
                  desc="해석 온톨로지 꾸러미를 실은 리포트를 건너 파트 판정과 하중 경로를 찾습니다 — 「어느 리포트의 어느 파트가 항복에 가깝나」 · 「충격이 어디로 흘렀나」 를 캠페인끼리 견줄 때 씁니다. 읽을 수 있는 리포트(내 것 · 같은 그룹 · 낸 자동 실행)의 것만 나옵니다." />
      <div role="tablist" aria-label="찾을 것" className="flex gap-1 mb-3">
        {([['parts', '파트 판정'], ['paths', '하중 경로']] as const).map(([t, l]) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => toTab(t)}
                  className={`px-3 py-1.5 rounded-md text-sm ${tab === t ? 'bg-primary/15 text-primary font-medium' : 'text-muted hover:text-fg hover:bg-surface'}`}>{l}</button>
        ))}
      </div>
      <Card className="mb-4">
        <CardBody className="flex flex-wrap items-end gap-3">
          {tab === 'parts' ? (
            <>
              <FormField label="판정(이 판정 이상)" className="w-44">
                <Select value={get('sev')} onChange={(e) => set({ sev: e.target.value })}>
                  <option value="">거르지 않음</option>
                  {CAE_SEVERITIES.map((s) => <option key={s} value={s}>{CAE_SEVERITY_LABEL[s]} 이상</option>)}
                </Select>
              </FormField>
              <FormField label="최소 안전율 상한" className="w-40" hint={sfBad ? '0 이상의 수입니다' : '1 미만이면 항복입니다'}>
                <Input type="number" min={0} step="0.1" value={get('sf')} onChange={(e) => set({ sf: e.target.value })} placeholder="예 1.2" />
              </FormField>
            </>
          ) : (
            <>
              <FormField label="차례(큰 것부터)" className="w-40">
                <Select value={get('sort') || 'impulse_max'} onChange={(e) => set({ sort: e.target.value === 'impulse_max' ? null : e.target.value })}>
                  {CAE_PATH_SORTS.map((s) => <option key={s} value={s}>{CAE_PATH_SORT_LABEL[s]}</option>)}
                </Select>
              </FormField>
              <FormField label="맞닿은 비율 하한(0~1)" className="w-44" hint={engageBad ? '0 ~ 1 의 수입니다' : undefined}>
                <Input type="number" min={0} max={1} step="0.05" value={get('engage')} onChange={(e) => set({ engage: e.target.value })} placeholder="예 0.5" />
              </FormField>
            </>
          )}
          <FormField label="과제" className="w-44">
            <Input value={get('project')} onChange={(e) => set({ project: e.target.value.trim() })} placeholder="수동 메타 또는 박힌 이름" />
          </FormField>
          <FormField label="리포트 종류" className="w-40">
            <Select value={get('kind')} onChange={(e) => set({ kind: e.target.value })}>
              <option value="">모두</option>
              {['sphere', 'impact', 'deep'].map((k) => <option key={k} value={k}>{label(REPORT_KIND_LABEL, k)}</option>)}
            </Select>
          </FormField>
          {filtered && <Button variant="ghost" onClick={() => toTab(tab)}><X size={14} aria-hidden /> 거르기 지우기</Button>}
        </CardBody>
      </Card>

      <Card>
        <CardHeader className="flex items-center justify-between gap-2 flex-wrap">
          <span className="text-sm font-medium">{tab === 'parts' ? '파트 판정' : '하중 경로'} {q.data ? `${q.data.total}건` : ''}</span>
          {q.data && <Pagination offset={offset} limit={CAE_LIMIT} count={q.data.items.length} total={q.data.total} onChange={(o) => set({ offset: o })} />}
        </CardHeader>
        <CardBody className="p-0 overflow-x-auto">
          {sfBad || engageBad ? <div className="p-4 text-sm text-warning">거르기 값을 고치십시오.</div>
            : q.isLoading ? <div className="p-6 text-center"><Spinner /></div>
            : q.isError || !q.data ? <QueryError className="m-3" error={q.error} onRetry={() => q.refetch()} what="해석 온톨로지를 찾지 못했습니다" />
            : !q.data.items.length ? <EmptyState title={filtered ? '걸리는 것이 없습니다' : '해석 온톨로지를 실은 리포트가 없습니다'}
                                                 hint="리포트 화면 「자료 · 설정」 의 「해석 온톨로지」 에서 꾸러미(<리포트 이름>.ontology.json)를 붙이면 여기에 나옵니다." />
            : tab === 'parts' ? <PartsTable rows={parts.data?.items ?? []} /> : <PathsTable rows={paths.data?.items ?? []} />}
        </CardBody>
      </Card>
    </div>
  )
}

function PartsTable({ rows }: { rows: CaeFoundPart[] }) {
  return (
    <table className="w-full text-xs">
      <thead className="text-muted"><tr className="border-b border-border text-left">
        <th className="py-1.5 px-2">리포트</th><th className="pr-2">파트</th><th className="pr-2">재료</th><th className="pr-2">판정</th>
        <th className="pr-2 text-right">최소 안전율</th><th className="pr-2 text-right">최악 응력(MPa)</th><th className="pr-2 text-right">최악 G</th>
      </tr></thead>
      <tbody>{rows.map((p) => (
        <tr key={`${p.report_id}:${p.key}`} className="border-b border-border/50">
          <ReportCell r={p} />
          <td className="pr-2 align-top">{p.name || p.label}{p.part_id != null && <span className="text-muted"> (PID {p.part_id})</span>}</td>
          <td className="pr-2 align-top">{p.material_name ?? '—'}{p.yield_limit != null && <span className="block text-[10px] text-muted">항복 {num(p.yield_limit)}</span>}</td>
          <td className="pr-2 align-top">{p.severity ? <Badge tone={TONE[p.severity] ?? 'default'} title={p.severity}>{CAE_SEVERITY_LABEL[p.severity] ?? p.severity}</Badge> : '—'}</td>
          <td className={`pr-2 align-top text-right tabular-nums ${p.min_safety_factor != null && p.min_safety_factor < 1 ? 'text-danger' : ''}`}>{num(p.min_safety_factor)}</td>
          <td className="pr-2 align-top text-right tabular-nums">{num(p.worst_von_mises, 4)}{run(p.worst_von_mises_run_case)}</td>
          <td className="pr-2 align-top text-right tabular-nums">{num(p.worst_g, 4)}{run(p.worst_g_run_case)}</td>
        </tr>
      ))}</tbody>
    </table>
  )
}

function PathsTable({ rows }: { rows: CaeFoundPath[] }) {
  return (
    <table className="w-full text-xs">
      <thead className="text-muted"><tr className="border-b border-border text-left">
        <th className="py-1.5 px-2">리포트</th><th className="pr-2">경로(파트 쌍)</th><th className="pr-2 text-right">맞닿은 런</th>
        <th className="pr-2 text-right">충격량 최대(N·s)</th><th className="pr-2 text-right">가운데 · p90</th><th className="pr-2 text-right">최대 힘(N)</th><th className="pr-2 text-right">일(mJ)</th>
      </tr></thead>
      <tbody>{rows.map((p) => (
        <tr key={`${p.report_id}:${p.key}`} className="border-b border-border/50">
          <ReportCell r={p} />
          <td className="pr-2 align-top">{p.label}</td>
          <td className="pr-2 align-top text-right tabular-nums">{p.n_runs_engaged ?? '—'}{p.engage_ratio != null && <span className="text-muted"> ({Math.round(p.engage_ratio * 100)}%)</span>}</td>
          <td className="pr-2 align-top text-right tabular-nums">{num(p.impulse_max)}{run(p.impulse_max_run_case)}</td>
          <td className="pr-2 align-top text-right tabular-nums">{num(p.impulse_median)} · {num(p.impulse_p90)}</td>
          <td className="pr-2 align-top text-right tabular-nums">{num(p.peak_force_max)}</td>
          <td className="pr-2 align-top text-right tabular-nums">{num(p.work_max)}</td>
        </tr>
      ))}</tbody>
    </table>
  )
}

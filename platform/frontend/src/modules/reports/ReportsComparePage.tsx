// 리포트 나란히 비교 /reports/compare?ids= — 나아졌는지 · 어느 파트가 달라졌는지 · 견주어도 되는지를 먼저 말하고, 파트별 값과 조건을 아래에 둔다. 셈은 서버가 한다(GET /reports/compare)
import { useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useQueries, useQuery } from '@tanstack/react-query'
import { ArrowLeft, CircleHelp, Compass, Equal, Layers, Sigma, Target, X } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { compareReports, getReport } from '@/shared/api/endpoints'
import type { Report, ReportComparison } from '@/shared/api/types'
import { Badge, Card, CardBody, CardHeader, EmptyState, Input, Select, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { SeverityBadge } from '@/shared/components/Labels'
import { REPORT_KIND_LABEL, label } from '@/shared/lib/labels'
import { cn, fmtDate } from '@/shared/lib/cn'
import { fmtVal } from '@/modules/sessions/ReportVisuals'
import { COMPARE_MAX, imagesUsedText, reportTitle } from './ReportsSearchPage'
import { doeName, fmtDrop, reportUnits } from './units'
import type { ImagesUsed } from './api'

type Verdict = ReportComparison['others'][number]
type PartRow = ReportComparison['parts'][number]
const POINT: Record<Verdict['points'][number]['key'], LucideIcon> = { same: Equal, middle: Sigma, parts: Layers, worst: Target, where: Compass }
const SORTS = { peak: '값이 큰 것부터', up: '많이 높아진 것부터', down: '많이 낮아진 것부터' } as const

/** 기준의 r 배 — 두 배까지는 백분율로, 넘으면 배로 적는다 */
export function changeText(r: number): string {
  if (Math.abs(r - 1) < 0.005) return '같음'
  return r >= 2 ? `▲ ${r >= 9.95 ? Math.round(r) : r.toFixed(1)}배` : r > 1 ? `▲ ${Math.round((r - 1) * 100)}%` : `▼ ${Math.round((1 - r) * 100)}%`
}
const tone = (r: number) => (r > 1.1 ? 'text-danger' : r < 0.9 ? 'text-success' : 'text-muted')

/** 가운데가 기준인 막대 — 오른쪽이 높아진 것, 왼쪽이 낮아진 것. 두 배와 절반이 같은 길이이고 네 배에서 끝난다 */
function ChangeBar({ r }: { r: number }) {
  const w = Math.min(1, Math.abs(Math.log2(Math.max(r, 1e-9))) / 2) * 50
  return (
    <span className="relative block h-2.5 w-full min-w-[5rem]" aria-hidden>
      <span className={cn('absolute inset-y-0', r > 1 ? 'left-1/2 rounded-r' : 'right-1/2 rounded-l', r > 1.1 ? 'bg-danger/60' : r < 0.9 ? 'bg-success/60' : 'bg-muted/40')} style={{ width: `${w}%` }} />
      <span className="absolute inset-y-[-3px] left-1/2 w-px bg-border" />
    </span>
  )
}

export function ReportsComparePage() {
  const [sp, setSp] = useSearchParams()
  const ids = useMemo(() => [...new Set((sp.get('ids') ?? '').split(',').map((x) => x.trim()).filter(Boolean))].slice(0, COMPARE_MAX), [sp])
  const reports = useQueries({ queries: ids.map((id) => ({ queryKey: ['report', id], queryFn: () => getReport(id), retry: false })) })
  const cmp = useQuery({ queryKey: ['reports-compare', ids], queryFn: () => compareReports(ids), enabled: ids.length > 1, retry: false, staleTime: 60_000 })
  const drop = (id: string) => {
    const left = ids.filter((x) => x !== id)
    const n = new URLSearchParams(sp)
    if (left.length) n.set('ids', left.join(',')); else n.delete('ids')
    setSp(n, { replace: true })
  }
  const loaded = reports.map((q) => q.data as Report | undefined)
  const nameOf = (id: string) => { const r = loaded[ids.indexOf(id)]; return r ? reportTitle(r) : id }

  return (
    <div className="space-y-4">
      <Link to="/reports" className="text-xs text-muted flex items-center gap-1"><ArrowLeft size={12} aria-hidden /> 리포트 찾기</Link>
      <PageHeader title="리포트 비교" desc={ids.length > 1 ? <>기준은 「{nameOf(ids[0])}」입니다. 파트는 번호로 맞춥니다.</> : '리포트를 나란히 놓고 무엇이 달라졌는지 봅니다.'} />
      {ids.length < 2 && (
        <EmptyState title="비교할 리포트가 둘 이상이어야 합니다" hint="리포트 찾기에서 둘 이상 고른 뒤 「나란히 비교」 를 누르십시오." />
      )}
      {ids.length > 1 && (cmp.isLoading ? <Card><CardBody><Spinner /></CardBody></Card>
        : cmp.isError || !cmp.data ? <Card><CardBody><QueryError error={cmp.error} onRetry={() => cmp.refetch()} what="견준 결론을 불러오지 못했습니다" /></CardBody></Card>
        : !cmp.data.measured ? <Card><CardBody className="text-sm text-muted">모두에 있는 파트별 최댓값이 없어 값을 견주지 못했습니다. 아래의 조건만 보십시오.</CardBody></Card>
        : <>
            <div className={cn('grid gap-4', cmp.data.others.length > 1 && 'lg:grid-cols-2')}>
              {cmp.data.others.map((o) => <VerdictCard key={o.id} o={o} name={cmp.data.others.length > 1 ? nameOf(o.id) : null} />)}
            </div>
            <PartTable data={cmp.data} ids={ids} nameOf={nameOf} />
          </>)}
      {ids.length > 0 && <Conditions ids={ids} reports={reports} loaded={loaded} onDrop={drop} />}
    </div>
  )
}

function VerdictCard({ o, name }: { o: Verdict; name: string | null }) {
  return (
    <Card>
      <section aria-label={name ? `${name} — 견준 결론` : '견준 결론'} className={cn('space-y-4 p-4 sm:p-5', !name && 'lg:grid lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)] lg:gap-6 lg:space-y-0')}>
        <div className="space-y-4">
          <div>
            {name && <p className="mb-1 text-[13px] text-muted">{name}</p>}
            <p className={cn('font-semibold leading-snug [text-wrap:pretty]', name ? 'text-base' : 'text-[19px]')}>{o.headline}</p>
          </div>
          <ul className="space-y-2.5 text-sm leading-relaxed">
            {o.points.map((p) => {
              const Icon = POINT[p.key]
              return <li key={p.key} className="flex gap-2.5"><Icon size={16} className="mt-1 shrink-0 text-primary" aria-hidden /><span>{p.text}</span></li>
            })}
          </ul>
        </div>
        {o.caveats.length > 0 && (
          <div className={cn(!name && 'lg:border-l lg:border-border lg:pl-6')}>
            <h2 className="mb-2 text-sm font-semibold">견줄 때 조심할 것</h2>
            <ul className="space-y-2 text-[13px] leading-relaxed">
              {o.caveats.map((c) => <li key={c} className="flex gap-2"><CircleHelp size={15} className="mt-0.5 shrink-0 text-muted" aria-hidden /><span>{c}</span></li>)}
            </ul>
          </div>
        )}
      </section>
    </Card>
  )
}

function PartTable({ data, ids, nameOf }: { data: ReportComparison; ids: string[]; nameOf: (id: string) => string }) {
  const [text, setText] = useState('')
  const [middle, setMiddle] = useState(false)
  const [sort, setSort] = useState<keyof typeof SORTS>('peak')
  const base = data.base
  const what = data.metric === 'peak_g' ? '가속도' : '응력'
  const val = (r: PartRow, id: string) => (middle ? r.by[id]?.mid : r.by[id]?.value) ?? null
  const ratio = (r: PartRow, id: string) => { const a = val(r, base), b = val(r, id); return a && b != null && id !== base ? b / a : null }
  const hasMiddle = data.parts.some((r) => Object.values(r.by).some((x) => x.mid != null))
  const hasFactor = data.parts.some((r) => Object.values(r.by).some((x) => x.safety_factor != null))
  const peak = (r: PartRow) => Math.max(...ids.map((id) => val(r, id) ?? -Infinity))
  // 많이 달라진 순 — 리포트가 여럿이면 가장 많이 달라진 쪽으로 센다. 견줄 값이 없는 파트는 뒤로
  const far = (r: PartRow, up: boolean) => { const v = ids.flatMap((id) => ratio(r, id) ?? []); return v.length ? (up ? Math.max(...v) : -Math.min(...v)) : -Infinity }
  const needle = text.trim().toLowerCase()
  const shown = data.parts.filter((r) => !needle || String(r.part_id).includes(needle) || (r.name ?? '').toLowerCase().includes(needle))
    .sort((a, b) => (sort === 'peak' ? peak(b) - peak(a) : far(b, sort === 'up') - far(a, sort === 'up')) || a.part_id - b.part_id)
  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h2 className="text-base font-semibold">파트마다 {middle ? `${what}의 가운뎃값` : `가장 큰 ${what}`}</h2>
        <span className="text-[13px] text-muted">{data.parts.length}개 · {data.unit}</span>
        <span className="flex-1" />
        {hasMiddle && (
          <div role="group" aria-label="견줄 값" className="inline-flex rounded-md border border-border p-0.5 text-[13px]">
            {([[false, '최댓값'], [true, '가운뎃값']] as const).map(([k, n]) => (
              <button key={n} type="button" aria-pressed={middle === k} onClick={() => setMiddle(k)} className={cn('rounded px-2.5 py-1', middle === k ? 'bg-primary/15 font-medium text-primary' : 'text-muted hover:text-fg')}>{n}</button>
            ))}
          </div>
        )}
        <div className="w-44"><Select aria-label="파트 차례" className="h-8 text-[13px]" value={sort} onChange={(e) => setSort(e.target.value as keyof typeof SORTS)}>
          {Object.entries(SORTS).map(([k, n]) => <option key={k} value={k}>{n}</option>)}
        </Select></div>
        <div className="w-44"><Input type="search" className="h-8 text-[13px]" placeholder="파트 이름 · 번호" value={text} onChange={(e) => setText(e.target.value)} aria-label="파트 거르기" /></div>
      </CardHeader>
      {shown.length ? (
        <div className="overflow-x-auto">
          <table className="w-full text-[13px]">
            <thead>
              <tr className="border-b border-border text-left text-muted">
                <th className="px-4 py-2 font-medium">파트</th>
                {ids.map((id) => <th key={id} colSpan={id === base ? 1 : 3} className="px-3 py-2 text-right font-medium">{nameOf(id)}{id === base && ' (기준)'}</th>)}
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.part_id} className="border-t border-border/60 hover:bg-soft">
                  <td className="px-4 py-1.5"><span className="break-words">{r.name ?? `파트 ${r.part_id}`}</span> <span className="whitespace-nowrap text-xs text-muted">{r.part_id}번</span></td>
                  {ids.map((id) => {
                    const x = r.by[id], v = val(r, id), q = ratio(r, id)
                    const cell = (
                      <td key={id} className="whitespace-nowrap px-3 py-1.5 text-right tabular-nums" title={x?.where && !middle ? `가장 나쁜 곳 ${x.where}` : undefined}>
                        {v == null ? <span className="text-muted" title={x ? undefined : '이 리포트에 없는 파트'}>—</span> : fmtVal(v)}
                        {hasFactor && x?.safety_factor != null && <span className={cn('ml-2 text-xs', x.safety_factor < 1 ? 'text-danger' : 'text-muted')}>안전율 {x.safety_factor.toFixed(2)}</span>}
                      </td>
                    )
                    return id === base ? cell : [cell,
                      <td key={`${id}b`} className="w-32 px-1 py-1.5">{q != null && <ChangeBar r={q} />}</td>,
                      <td key={`${id}c`} className={cn('w-20 whitespace-nowrap py-1.5 pl-1 pr-4 text-right tabular-nums', q != null && tone(q))}>{q != null && changeText(q)}</td>]
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <EmptyState title={needle ? '걸리는 파트가 없습니다' : '파트 정보가 없습니다'} hint={needle ? undefined : '리포트에 파트별 지표가 없습니다.'} />}
      {shown.length > 0 && <p className="border-t border-border px-4 py-2 text-xs text-muted">막대는 기준에서 벗어난 만큼입니다. 오른쪽이 높아진 것이고, 두 배와 절반이 같은 길이이며 네 배에서 끝납니다.{middle && ' 가운뎃값은 방향이 다섯 이상인 리포트에서만 셉니다.'}</p>}
    </Card>
  )
}

type Q = { data?: unknown; error: unknown; isLoading: boolean; isError: boolean; refetch: () => unknown }
function Conditions({ ids, reports, loaded, onDrop }: { ids: string[]; reports: Q[]; loaded: (Report | undefined)[]; onDrop: (id: string) => void }) {
  const base = loaded[0]
  const images = (r: Report) => imagesUsedText((r as Report & { images_used?: ImagesUsed | null }).images_used)
  const measured = (r: Report, v: number | null | undefined, b: number | null | undefined, unit: string, same = true) => (v == null ? '—' : (
    <span className="tabular-nums">{fmtVal(v)} <span className="text-xs text-muted">{unit}</span>{r !== base && b && same ? <span className={cn('ml-2 text-xs', tone(v / b))}>{changeText(v / b)}</span> : null}</span>
  ))
  const rows: [string, (r: Report) => ReactNode][] = [
    ['종류', (r) => <Badge tone="running" title={r.kind}>{label(REPORT_KIND_LABEL, r.kind)}</Badge>],
    ['과제 · 단계', (r) => {
      const em = (r.eng_meta ?? {}) as { project?: string; dev_revision?: { code?: string } }
      return <>{em.project ?? r.project_name ?? '—'}{em.dev_revision?.code ? <span className="text-muted"> · {em.dev_revision.code}</span> : null}</>
    }],
    ['케이스', (r) => <>{r.n_cases.toLocaleString('en-US')}개{r.doe_strategy && <span className="text-muted" title={r.doe_strategy}> · {doeName(r.doe_strategy)}</span>}</>],
    ['낙하 높이', (r) => (r.drop_height ? fmtDrop(r.drop_height) : '—')],
    ['최악 응력', (r) => measured(r, r.worst_stress, base?.worst_stress, reportUnits(r).stress, !!base && reportUnits(base).stress === reportUnits(r).stress)],
    ['최악 가속도', (r) => measured(r, r.worst_g, base?.worst_g, 'G')],
    ['소견', (r) => {
      const f = r.findings ?? [], crit = f.filter((x) => x.severity === 'CRITICAL').length
      return <span className="flex flex-wrap items-center gap-2">{r.max_severity && <SeverityBadge severity={r.max_severity} />}{f.length}건{crit > 0 && <span className="text-muted">그 가운데 위험 {crit}건</span>}</span>
    }],
    ...(loaded.some((r) => r && images(r)) ? [['쓴 이미지', (r) => <span className="text-xs text-muted">{images(r) ?? '—'}</span>] as [string, (r: Report) => ReactNode]] : []),
    ['반입', (r) => <span className="text-muted">{fmtDate(r.created_at)}</span>],
  ]
  return (
    <Card>
      <CardHeader><h2 className="text-base font-semibold">조건과 요약</h2></CardHeader>
      <div className="overflow-x-auto">
        <table className="w-full text-[13px]">
          <thead>
            <tr className="border-b border-border text-left">
              <th className="w-28 whitespace-nowrap px-4 py-2 font-medium text-muted">항목</th>
              {ids.map((id, i) => (
                <th key={id} className="min-w-[12rem] px-3 py-2 align-top">
                  <div className="flex items-start gap-1.5">
                    <div className="min-w-0 flex-1">
                      {loaded[i]
                        ? <Link to={`/reports/${id}`} className="break-words font-medium text-fg hover:text-primary hover:underline">{reportTitle(loaded[i]!)}</Link>
                        : <span className="mono break-all">{id}</span>}
                      {i === 0 && <Badge className="ml-2">기준</Badge>}
                    </div>
                    <button type="button" onClick={() => onDrop(id)} className="rounded p-0.5 text-muted hover:text-danger" aria-label={`${loaded[i] ? reportTitle(loaded[i]!) : id} 비교에서 빼기`}><X size={14} aria-hidden /></button>
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {reports.some((q) => q.isError) && (
              <tr><td className="whitespace-nowrap px-4 py-2 text-muted">불러오기</td>{reports.map((q, i) => (
                <td key={ids[i]} className="px-3 py-2 align-top">{q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="리포트를 불러오지 못했습니다" /> : null}</td>
              ))}</tr>
            )}
            {rows.map(([name, cell]) => (
              <tr key={name} className="border-t border-border/60">
                <td className="whitespace-nowrap px-4 py-1.5 align-top text-muted">{name}</td>
                {reports.map((q, i) => <td key={ids[i]} className="px-3 py-1.5 align-top">{q.isLoading ? <Spinner /> : loaded[i] ? cell(loaded[i]!) : <span className="text-muted">—</span>}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

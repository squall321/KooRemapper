// 리포트 나란히 비교 /reports/compare?ids= — MCP compare_reports 와 같은 부름(리포트마다 GET /reports/{id} · /parts)으로 요약 · 최악 값과 파트별 최악 응력 · 최소 안전율을 맞춘다
import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useQueries } from '@tanstack/react-query'
import { ArrowLeft, X } from 'lucide-react'
import { getReport, reportPartRisk } from '@/shared/api/endpoints'
import type { Report, ReportPartRisk } from '@/shared/api/types'
import { Badge, Card, CardBody, CardHeader, EmptyState, Input, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { SeverityBadge } from '@/shared/components/Labels'
import { REPORT_KIND_LABEL, label } from '@/shared/lib/labels'
import { fmtDate } from '@/shared/lib/cn'
import { COMPARE_MAX, imagesUsedText, reportTitle } from './ReportsSearchPage'
import type { ImagesUsed } from './api'

const num = (v: number | null | undefined, d = 1) => (v == null ? '—' : Number(v).toFixed(d))

/** 첫 리포트(기준) 대비 — +12.3% · 기준이 0 이거나 없으면 비운다 */
function delta(v: number | null | undefined, base: number | null | undefined): string | null {
  if (v == null || base == null || base === 0) return null
  const p = ((v - base) / Math.abs(base)) * 100
  return `${p >= 0 ? '+' : ''}${p.toFixed(1)}%`
}

export function ReportsComparePage() {
  const [sp, setSp] = useSearchParams()
  const ids = useMemo(() => [...new Set((sp.get('ids') ?? '').split(',').map((x) => x.trim()).filter(Boolean))].slice(0, COMPARE_MAX), [sp])
  const [partText, setPartText] = useState('')
  const reports = useQueries({ queries: ids.map((id) => ({ queryKey: ['report', id], queryFn: () => getReport(id), retry: false })) })
  const parts = useQueries({ queries: ids.map((id) => ({ queryKey: ['report-parts', id], queryFn: () => reportPartRisk(id), retry: false })) })
  const drop = (id: string) => {
    const left = ids.filter((x) => x !== id)
    const n = new URLSearchParams(sp)
    if (left.length) n.set('ids', left.join(',')); else n.delete('ids')
    setSp(n, { replace: true })
  }

  const loaded = reports.map((q) => q.data as Report | undefined)
  const kinds = new Set(loaded.filter(Boolean).map((r) => r!.kind))
  // 파트 번호로 맞춘다(compare_reports 와 같다) — 어느 리포트에 없는 파트는 그 칸이 빈다
  const rows = useMemo(() => {
    const m = new Map<number, { part_id: number; part_name: string | null; by: Record<string, ReportPartRisk['parts'][number]> }>()
    parts.forEach((q, i) => {
      for (const p of (q.data as ReportPartRisk | undefined)?.parts ?? []) {
        const slot = m.get(p.part_id) ?? { part_id: p.part_id, part_name: p.part_name, by: {} }
        if (!slot.part_name && p.part_name) slot.part_name = p.part_name
        slot.by[ids[i]] = p
        m.set(p.part_id, slot)
      }
    })
    // 리포트들 가운데 가장 센 최악 응력이 큰 파트부터
    const peak = (r: { by: Record<string, ReportPartRisk['parts'][number]> }) => Math.max(...Object.values(r.by).map((p) => p.worst_stress.value ?? -Infinity))
    return [...m.values()].sort((a, b) => peak(b) - peak(a))
  }, [parts, ids])
  const needle = partText.trim().toLowerCase()
  const shown = needle ? rows.filter((r) => String(r.part_id).includes(needle) || (r.part_name ?? '').toLowerCase().includes(needle)) : rows
  const base = ids[0]

  return (
    <div className="space-y-4">
      <Link to="/reports" className="text-xs text-muted flex items-center gap-1"><ArrowLeft size={12} aria-hidden /> 리포트 찾기</Link>
      <PageHeader title="리포트 비교"
                  desc="리포트마다 요약과 파트별 최악 응력 · 최소 안전율을 파트 번호로 맞춰 나란히 놓습니다. 증감은 첫 리포트(기준) 대비입니다." />
      {ids.length < 2 && (
        <EmptyState title="비교할 리포트가 둘 이상이어야 합니다" hint="리포트 찾기에서 둘 이상 고른 뒤 「나란히 비교」 를 누르십시오." />
      )}
      {kinds.size > 1 && (
        <div role="alert" className="rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-sm text-warning">
          종류가 다른 리포트를 견줍니다({[...kinds].map((k) => label(REPORT_KIND_LABEL, k)).join(' · ')}) — 물리적으로 다른 시험일 수 있습니다.
        </div>
      )}

      {ids.length > 0 && (
        <Card className="overflow-x-auto">
          <CardHeader className="font-medium text-sm">요약</CardHeader>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-muted border-b border-border">
                <th className="px-3 py-2 w-32">항목</th>
                {ids.map((id, i) => (
                  <th key={id} className="px-3 py-2 min-w-[12rem] align-top">
                    <div className="flex items-start gap-1">
                      <div className="min-w-0 flex-1">
                        {i === 0 && <Badge className="mb-1">기준</Badge>}
                        {loaded[i]
                          ? <Link to={`/reports/${id}`} className="block font-medium text-fg hover:text-primary hover:underline break-words">{reportTitle(loaded[i]!)}</Link>
                          : <span className="mono break-all">{id}</span>}
                      </div>
                      <button onClick={() => drop(id)} className="text-muted hover:text-danger" aria-label={`${loaded[i] ? reportTitle(loaded[i]!) : id} 비교에서 빼기`}>
                        <X size={13} aria-hidden />
                      </button>
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {reports.some((q) => q.isError) && (
                <tr><td className="px-3 py-2 text-xs text-muted">불러오기</td>{reports.map((q, i) => (
                  <td key={ids[i]} className="px-3 py-2 align-top">
                    {q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="리포트를 불러오지 못했습니다" /> : null}
                  </td>
                ))}</tr>
              )}
              <SummaryRow name="종류" ids={ids} reports={reports} cell={(r) => <Badge tone="running" title={r.kind}>{label(REPORT_KIND_LABEL, r.kind)}</Badge>} />
              <SummaryRow name="과제 · 단계" ids={ids} reports={reports} cell={(r) => {
                const em = (r.eng_meta ?? {}) as { project?: string; dev_revision?: { code?: string } }
                return <>{em.project ?? r.project_name ?? '—'}{em.dev_revision?.code ? <span className="text-muted"> · {em.dev_revision.code}</span> : null}</>
              }} />
              <SummaryRow name="방향 컨셉" ids={ids} reports={reports} cell={(r) => <span className="mono text-xs">{r.doe_strategy ?? '—'}</span>} />
              <SummaryRow name="낙하 높이(mm)" ids={ids} reports={reports} cell={(r) => num(r.drop_height, 0)} />
              <SummaryRow name="케이스" ids={ids} reports={reports} cell={(r) => r.n_cases} />
              <SummaryRow name="최악 응력(MPa)" ids={ids} reports={reports} cell={(r, b) => <ValueDelta v={r.worst_stress} base={b?.worst_stress} />} />
              <SummaryRow name="최악 G" ids={ids} reports={reports} cell={(r, b) => <ValueDelta v={r.worst_g} base={b?.worst_g} d={0} />} />
              <SummaryRow name="최고 심각도" ids={ids} reports={reports} cell={(r) => (r.max_severity ? <SeverityBadge severity={r.max_severity} /> : '—')} />
              <SummaryRow name="소견" ids={ids} reports={reports} cell={(r) => {
                const f = r.findings ?? []
                const crit = f.filter((x) => x.severity === 'CRITICAL').length
                return <>{f.length}건{crit ? <span className="text-danger"> · 위험 {crit}</span> : null}</>
              }} />
              <SummaryRow name="쓴 이미지" ids={ids} reports={reports} cell={(r) => <span className="text-xs text-muted">{imagesUsedText((r as Report & { images_used?: ImagesUsed | null }).images_used) ?? '—'}</span>} />
              <SummaryRow name="반입" ids={ids} reports={reports} cell={(r) => <span className="text-xs text-muted">{fmtDate(r.created_at)}</span>} />
            </tbody>
          </table>
        </Card>
      )}

      {ids.length > 1 && (
        <Card className="overflow-x-auto">
          <CardHeader className="flex flex-wrap items-center gap-2">
            <span className="font-medium text-sm">파트별 최악 응력 · 최소 안전율</span>
            <span className="text-xs text-muted">파트 {rows.length}개 · 가장 센 것부터</span>
            <span className="flex-1" />
            <div className="w-56"><Input type="search" className="h-8 text-xs" placeholder="파트 이름 · 번호" value={partText}
                                         onChange={(e) => setPartText(e.target.value)} aria-label="파트 거르기" /></div>
          </CardHeader>
          {parts.some((q) => q.isLoading) && <CardBody><Spinner /></CardBody>}
          {parts.map((q, i) => q.isError && (
            <CardBody key={ids[i]} className="py-2">
              <QueryError error={q.error} onRetry={() => q.refetch()} what={`${loaded[i] ? reportTitle(loaded[i]!) : ids[i]} — 파트 위험도를 불러오지 못했습니다`} />
            </CardBody>
          ))}
          {!parts.some((q) => q.isLoading) && (shown.length ? (
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-muted border-b border-border">
                  <th className="px-3 py-2">파트</th>
                  {ids.map((id, i) => (
                    <th key={id} className="px-3 py-2 text-right min-w-[10rem]">
                      {loaded[i] ? reportTitle(loaded[i]!) : id}{i === 0 ? ' (기준)' : ''}
                      <div className="font-normal">최악 응력 · 최소 안전율</div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {shown.map((r) => {
                  const b = r.by[base]
                  return (
                    <tr key={r.part_id} className="border-t border-border/60">
                      <td className="px-3 py-1.5"><span className="mono text-muted">{r.part_id}</span> {r.part_name ?? ''}</td>
                      {ids.map((id) => {
                        const p = r.by[id]
                        if (!p) return <td key={id} className="px-3 py-1.5 text-right text-muted" title="이 리포트에 없는 파트">—</td>
                        const d = id === base ? null : delta(p.worst_stress.value, b?.worst_stress.value)
                        return (
                          <td key={id} className="px-3 py-1.5 text-right tabular-nums" title={p.worst_stress.case_key ? `최악 케이스 ${p.worst_stress.case_key}` : undefined}>
                            {num(p.worst_stress.value)}
                            {d && <span className={d.startsWith('+') ? 'text-danger ml-1' : 'text-success ml-1'}>{d}</span>}
                            <span className={p.min_safety_factor != null && p.min_safety_factor < 1 ? 'text-danger ml-2' : 'text-muted ml-2'}>
                              {p.min_safety_factor == null ? '—' : num(p.min_safety_factor, 2)}
                            </span>
                          </td>
                        )
                      })}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          ) : <EmptyState title={needle ? '걸리는 파트가 없습니다' : '파트 정보가 없습니다'} hint={needle ? undefined : '리포트에 파트별 지표가 없습니다.'} />)}
        </Card>
      )}
    </div>
  )
}

type Q = { data?: unknown; isLoading: boolean; isError: boolean }
function SummaryRow({ name, ids, reports, cell }: {
  name: string; ids: string[]; reports: Q[]; cell: (r: Report, base: Report | undefined) => React.ReactNode
}) {
  const base = reports[0]?.data as Report | undefined
  return (
    <tr className="border-t border-border/60">
      <td className="px-3 py-1.5 text-xs text-muted">{name}</td>
      {reports.map((q, i) => (
        <td key={ids[i]} className="px-3 py-1.5 align-top">
          {q.isLoading ? <Spinner /> : q.data ? cell(q.data as Report, base) : <span className="text-muted">—</span>}
        </td>
      ))}
    </tr>
  )
}

function ValueDelta({ v, base, d = 1 }: { v: number | null | undefined; base: number | null | undefined; d?: number }) {
  const dl = v === base ? null : delta(v, base)
  return (
    <span className="tabular-nums">
      {num(v, d)}
      {dl && <span className={dl.startsWith('+') ? 'text-danger ml-1 text-xs' : 'text-success ml-1 text-xs'}>{dl}</span>}
    </span>
  )
}

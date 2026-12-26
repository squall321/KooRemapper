// 리포트의 「개요」 — 무엇이 · 어느 쪽에서 · 얼마나 나쁜지를 한 문장으로, 아래에 파트 · 방향 · 소견 · 믿을 수 있는 범위. 셈은 서버가 한다(GET /reports/{id}/headline)
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ChevronRight, CircleHelp, Compass, History, Layers, Target } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { reportHeadline } from '@/shared/api/endpoints'
import type { Report, ReportHeadline } from '@/shared/api/types'
import { Card, CardBody, CardHeader, Spinner } from '@/shared/ui/ui'
import { BarList } from '@/shared/components/BarList'
import { QueryError } from '@/shared/components/QueryError'
import { SeverityBadge } from '@/shared/components/Labels'
import { cn } from '@/shared/lib/cn'
import { WorstMap, fmtVal } from '@/modules/sessions/ReportVisuals'

const POINT: Record<ReportHeadline['points'][number]['key'], LucideIcon> = { top: Target, where: Compass, crowd: Layers, previous: History }
const WHAT: Record<string, string> = { peak_stress: '응력', peak_g: '가속도' }

export function ReportOverview({ report, onMap }: { report: Report; onMap: (part: number) => void }) {
  const q = useQuery({ queryKey: ['report', report.id, 'headline'], queryFn: () => reportHeadline(report.id), staleTime: 60_000 })
  if (q.isLoading) return <Card><CardBody><Spinner /></CardBody></Card>
  if (q.isError || !q.data) return <Card><CardBody><QueryError error={q.error} onRetry={() => q.refetch()} what="리포트의 결론을 불러오지 못했습니다" /></CardBody></Card>
  const h = q.data
  const hasMap = report.kind !== 'deep'
  const showMap = h.measured && report.kind === 'sphere' && h.parts.length > 0 && report.n_cases >= 3      // 한두 방향은 지도로 볼 것이 없다
  const what = WHAT[h.metric ?? ''] ?? '값'
  const val = (v: number) => `${fmtVal(v)} ${h.unit ?? ''}`.trim()
  return (
    <div className="space-y-4">
      <Card>
        <section aria-label="리포트 결론" className={cn('grid gap-6 p-4 sm:p-5', showMap && 'lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]')}>
          <div className="min-w-0 space-y-4">
            <p className="text-[19px] font-semibold leading-snug [text-wrap:pretty]">{h.headline}</p>
            {h.points.length > 0 && (
              <ul className="space-y-2.5 text-sm leading-relaxed">
                {h.points.map((p) => {
                  const Icon = POINT[p.key]
                  return (
                    <li key={p.key} className="flex gap-2.5">
                      <Icon size={16} className="mt-1 shrink-0 text-primary" aria-hidden />
                      <span>{p.text}{p.key === 'previous' && h.previous && <> <Link to={`/reports/compare?ids=${h.previous.id},${report.id}`} className="whitespace-nowrap text-primary hover:underline">나란히 견주기</Link></>}</span>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
          {showMap && <WorstMap report={report} partId={h.parts[0].part_id} metric={h.metric!} onOpen={() => onMap(h.parts[0].part_id)} />}
        </section>
      </Card>

      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-4">
          {h.parts.length > 0 && (
            <Card>
              <CardHeader className="flex flex-wrap items-baseline gap-x-2"><h2 className="text-base font-semibold">파트마다 가장 큰 {what}</h2><span className="text-[13px] text-muted">{hasMap ? '누르면 그 파트의 지도를 엽니다' : `${h.parts.length}개`}</span></CardHeader>
              <CardBody>
                <BarList label={`파트마다 가장 큰 ${what}`} onPick={hasMap ? (k) => onMap(Number(k)) : undefined}
                         rows={h.parts.map((p, i) => ({ key: p.part_id, name: p.name, value: p.value, text: val(p.value), strong: i === 0, note: report.n_cases > 1 ? p.where ?? undefined : undefined,
                                                       title: [p.where && `가장 나쁜 곳 ${p.where}`, p.g != null && `가속도 ${fmtVal(p.g)} G`, p.safety_factor != null && `안전율 ${p.safety_factor.toFixed(2)}`].filter(Boolean).join(' · ') || undefined }))} />
              </CardBody>
            </Card>
          )}
          {h.findings.length > 0 && <Findings rows={h.findings} />}
        </div>
        <div className="min-w-0 space-y-4">
          {h.sides.length > 1 && (
            <Card>
              <CardHeader><h2 className="text-base font-semibold">어느 쪽으로 떨어질 때 나쁜가</h2></CardHeader>
              <CardBody className="space-y-2">
                <BarList label={`떨어진 쪽마다 가장 큰 ${what}`} rows={h.sides.map((s, i) => ({ key: s.side, name: s.side, hint: `${s.deck ? `덱 ${s.deck} · ` : ''}${s.n}개`, value: s.value, text: val(s.value), strong: i === 0, title: `가장 나쁜 방향 ${s.where}` }))} />
                <p className="text-xs text-muted">{h.parts[0]?.name} 파트의 값입니다. 모서리와 꼭짓점은 닿는 면마다 셉니다.</p>
              </CardBody>
            </Card>
          )}
          {h.caveats.length > 0 && (
            <Card>
              <CardHeader><h2 className="text-base font-semibold">어디까지 믿을 수 있나</h2></CardHeader>
              <CardBody>
                <ul className="space-y-2 text-[13px] leading-relaxed">
                  {h.caveats.map((c) => <li key={c} className="flex gap-2"><CircleHelp size={15} className="mt-0.5 shrink-0 text-muted" aria-hidden /><span>{c}</span></li>)}
                </ul>
              </CardBody>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}

/** 생성기의 소견 — 파트만 다른 같은 말은 서버가 한 줄로 묶었다. 펼치면 파트마다의 값과 할 일이 나온다. */
function Findings({ rows }: { rows: ReportHeadline['findings'] }) {
  const [open, setOpen] = useState<number | null>(null)
  return (
    <Card>
      <CardHeader className="flex items-baseline gap-2"><h2 className="text-base font-semibold">소견</h2><span className="text-[13px] text-muted">리포트 생성기가 적은 {rows.reduce((n, r) => n + r.count, 0)}건을 묶었습니다</span></CardHeader>
      <ul className="divide-y divide-border">
        {rows.map((g, i) => {
          const more = g.parts.length > 0 || !!g.detail || !!g.recommendation
          return (
            <li key={i}>
              <button type="button" disabled={!more} aria-expanded={more ? open === i : undefined} onClick={() => setOpen(open === i ? null : i)} className="flex w-full items-start gap-2.5 px-4 py-2.5 text-left text-sm enabled:hover:bg-soft">
                <SeverityBadge severity={g.severity} />
                <span className="min-w-0 flex-1 break-words">{g.title}{g.count > 1 && <span className="text-muted"> {g.count}개</span>}{g.critical > 0 && g.critical < g.count && <span className="text-muted"> · 그 가운데 위험 {g.critical}개</span>}</span>
                {more && <ChevronRight size={16} className={cn('mt-0.5 shrink-0 text-muted transition', open === i && 'rotate-90')} aria-hidden />}
              </button>
              {open === i && (
                <div className="space-y-2 px-4 pb-3 text-[13px]">
                  {g.recommendation && <p><span className="text-muted">할 일 </span>{g.recommendation}</p>}
                  {g.detail && <p className="whitespace-pre-wrap text-muted">{g.detail}</p>}
                  {g.parts.length > 0 && (
                    <table className="w-full">
                      <tbody className="divide-y divide-border">
                        {g.parts.map((p, k) => (
                          <tr key={k}>
                            <td className="py-1 pr-3">{p.name}</td>
                            <td className="py-1 pr-3 text-right tabular-nums">{p.text}</td>
                            <td className="hidden py-1 text-muted sm:table-cell">{p.detail}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </Card>
  )
}

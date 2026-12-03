// 최악 케이스 표 — 지표 · 차례를 골라 케이스 전부를 쪽으로 넘긴다(GET /reports/{id}/cases · 전체 수는 리포트의 n_cases). 세션 화면 펼침과 리포트 화면이 함께 쓴다
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowDownWideNarrow, ArrowUpNarrowWide } from 'lucide-react'
import type { ReportCase } from '@/shared/api/types'
import { Badge, Button, Select, Spinner } from '@/shared/ui/ui'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { cn } from '@/shared/lib/cn'
import { identityLabel } from '@/modules/sessions/caseIdentity'
import { listReportCasesPage } from './api'

type Metric = 'max_stress' | 'max_g' | 'max_disp' | 'min_safety_factor'
const METRICS: [Metric, string][] = [
  ['max_stress', '최대 응력'], ['max_g', '최대 G'], ['max_disp', '최대 변위'], ['min_safety_factor', '최소 안전율'],
]
const SIZES = [10, 20, 50, 100]
const fmt = (n: number | null | undefined, d = 1) => (n == null ? '—' : Number(n).toFixed(d))

export function WorstCases({ reportId, nCases }: { reportId: string; nCases: number }) {
  const [metric, setMetric] = useState<Metric>('max_stress')
  const [flip, setFlip] = useState(false)
  const [size, setSize] = useState(10)
  const [offset, setOffset] = useState(0)
  // 위험한 것부터 — 응력 · G · 변위는 큰 것부터, 안전율은 작은 것부터. 값이 없는 케이스는 늘 맨 뒤(서버).
  const worstFirst: 'asc' | 'desc' = metric === 'min_safety_factor' ? 'asc' : 'desc'
  const order: 'asc' | 'desc' = flip ? (worstFirst === 'asc' ? 'desc' : 'asc') : worstFirst
  const q = useQuery<ReportCase[]>({
    queryKey: ['report-cases-page', reportId, metric, order, size, offset],
    queryFn: () => listReportCasesPage(reportId, { sort: metric, order, limit: size, offset }),
    placeholderData: (prev) => prev,
  })
  const cols: [Metric, string, number][] = [['max_stress', '최대 응력(MPa)', 1], ['max_g', '최대 G', 0], ['max_disp', '최대 변위(mm)', 2], ['min_safety_factor', '최소 안전율', 2]]

  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-muted">최악 케이스</span>
        <div className="w-36">
          <Select className="h-7 text-xs" aria-label="최악 케이스 지표" value={metric}
                  onChange={(e) => { setMetric(e.target.value as Metric); setFlip(false); setOffset(0) }}>
            {METRICS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </Select>
        </div>
        <Button size="sm" variant="ghost" onClick={() => { setFlip((v) => !v); setOffset(0) }}
                aria-label={flip ? '덜 위험한 것부터 — 바꾸기' : '위험한 것부터 — 바꾸기'}>
          {order === 'desc' ? <ArrowDownWideNarrow size={13} aria-hidden /> : <ArrowUpNarrowWide size={13} aria-hidden />}
          {flip ? '덜 위험한 것부터' : '위험한 것부터'}
        </Button>
        <div className="w-24">
          <Select className="h-7 text-xs" aria-label="한 쪽에 보일 케이스 수" value={size} onChange={(e) => { setSize(Number(e.target.value)); setOffset(0) }}>
            {SIZES.map((n) => <option key={n} value={n}>{n}개씩</option>)}
          </Select>
        </div>
        {q.isFetching && !q.isLoading && <Spinner className="text-muted" />}
      </div>
      {q.isLoading ? <Spinner /> : q.isError ? (
        <QueryError error={q.error} onRetry={() => q.refetch()} what="최악 케이스를 불러오지 못했습니다" />
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-[11px]">
              <thead className="text-muted">
                <tr className="text-left">
                  <th className="py-1 pr-2 w-10 text-right">순위</th>
                  <th className="py-1 pr-2">케이스 (각도/위치)</th>
                  {cols.map(([k, l]) => (
                    <th key={k} className={cn('py-1 px-2 text-right', k === metric && 'text-primary')} aria-sort={k === metric ? (order === 'desc' ? 'descending' : 'ascending') : undefined}>{l}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(q.data ?? []).map((c, i) => (
                  <tr key={c.id} className="border-t border-border">
                    <td className="py-1 pr-2 text-right text-muted tabular-nums">{offset + i + 1}</td>
                    <td className="py-1 pr-2 max-w-[220px]">
                      <span className="truncate inline-block max-w-full align-bottom" title={c.case_key}>{identityLabel(c.identity, c.case_key)}</span>
                      {c.success === false && <Badge tone="failed" className="ml-1">해석 실패</Badge>}
                    </td>
                    {cols.map(([k, , d]) => (
                      <td key={k} className={cn('py-1 px-2 text-right tabular-nums', k === metric && 'font-medium text-fg',
                        k === 'min_safety_factor' && c.min_safety_factor != null && c.min_safety_factor < 1 && 'text-danger')}>
                        {fmt(c[k], d)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination className="flex items-center gap-2" offset={offset} limit={size} count={q.data?.length ?? 0} total={nCases}
                      onChange={setOffset} />
        </>
      )}
    </div>
  )
}

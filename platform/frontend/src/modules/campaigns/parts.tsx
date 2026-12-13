// 캠페인 작업대 공용 조각 — 칸 머리(Section) · 판정 · 상태 배지 · 까닭 목록 · 그림(Blob — BlobImg 가 그리고 거둔다 · SVG 내려받기) · 거르기 칸(유효 런만 · KE 튐 · 설정 세대)
import { useEffect, useState, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { Badge, Card, CardBody, CardHeader, Spinner } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'
import { BlobImg } from '@/shared/components/BlobImg'
import { label } from '@/shared/lib/labels'
import type { AnalysisFilters, AnalysisHeader } from './api'
import { REASON_LABEL, RUN_STATE_LABEL, RUN_STATE_TONE, VALIDITY_LABEL, VALIDITY_TONE } from './labels'

/** 캠페인 하나의 조회를 모두 새로(목록 · 하나 · 적재 · 건강 · 분석 · 설정 · 묶음) — 쓰기 뒤에 부른다. 열쇠 꼴은 ['campaign…', id, …] */
export function useCampaignRefresh(id: string): () => void {
  const qc = useQueryClient()
  return () => {
    qc.invalidateQueries({ predicate: (q) => String(q.queryKey[0]).startsWith('campaign') && (q.queryKey[1] === id || q.queryKey[0] === 'campaigns') })
  }
}

/** 칸 하나 — 머리(제목 · 오른쪽 조각) · 몸. 제목은 h2 라 화면 읽기에서 건너뛸 수 있다 */
export function Section({ title, right, children, className }: { title: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <Card className={className}>
      <CardHeader className="flex flex-wrap items-center gap-2">
        <h2 className="font-medium text-sm">{title}</h2>
        <span className="flex-1" />
        {right}
      </CardHeader>
      <CardBody className="space-y-3 text-sm">{children}</CardBody>
    </Card>
  )
}

export function StateBadge({ state }: { state: string }) {
  return <Badge tone={RUN_STATE_TONE[state] ?? 'default'} title={state}>{label(RUN_STATE_LABEL, state)}</Badge>
}
export function ValidityBadge({ status }: { status: string }) {
  return <Badge tone={VALIDITY_TONE[status] ?? 'default'} title={status}>{label(VALIDITY_LABEL, status)}</Badge>
}
/** 까닭 코드 목록 → 한글(원래 코드는 툴팁) */
export function Reasons({ items, map = REASON_LABEL }: { items: string[]; map?: Record<string, string> }) {
  if (!items.length) return <span className="text-muted">—</span>
  return (
    <span className="inline-flex flex-wrap gap-1">
      {items.map((r) => <span key={r} title={r} className="rounded bg-bg px-1.5 py-0.5 text-[11px]">{label(map, r)}</span>)}
    </span>
  )
}
/** 분석 머리 줄 — 유효 n / 전체 N · 제외 까닭(한글) */
export function HeaderLine({ h }: { h: AnalysisHeader }) {
  const ex = Object.entries(h.excluded_by ?? {})
  return (
    <div className="text-xs text-muted" role="status">
      <span className="text-fg font-medium">유효 {h.included} / 전체 {h.total}</span>
      {ex.map(([k, n]) => <span key={k}> · <span title={k}>{label(REASON_LABEL, k)}</span> {n}</span>)}
      {h.excluded_ke_jump > 0 && <span> · KE 튐으로 뺌 {h.excluded_ke_jump}</span>}
      {h.config_generation && <span> · 설정 세대 {h.config_generation}</span>}
    </div>
  )
}

/** 그림(svg) — 토큰을 실어 받은 Blob 을 BlobImg 로(주소는 붙을 때 짓고 그려지면 바로 거둔다 — 사용자 결정 12-13 Q-a).
 *  download(파일 이름)를 주면 그림 아래에 「SVG 내려받기」 — 같은 Blob 을 octet-stream 주소로 따로 건다(단면 비교와 같은 꼴 · 사용자 결정 12-13 Q2
 *  「단면 비교와 같은 octet-stream 「SVG 내려받기」 단추를 캠페인 지도 둘(구면 위험도 · 부분충격 자리)에 단다.」). octet-stream 이라 링크를 새 탭에서
 *  열어도 SVG 가 콘솔 원천의 문서로 그려지지 않고 내려받아진다(보안 검토 R8). 그 주소는 그림이 바뀌거나 떨어질 때 거둔다 */
export function BlobImage({ queryKey, load, alt, className, download }: {
  queryKey: unknown[]; load: () => Promise<Blob>; alt: string; className?: string; download?: string
}) {
  const q = useQuery({ queryKey, queryFn: load, retry: false, staleTime: 30_000, gcTime: 0 })
  const [dl, setDl] = useState<string | null>(null)
  useEffect(() => {
    if (!download || !q.data) return
    const u = URL.createObjectURL(new Blob([q.data], { type: 'application/octet-stream' }))
    setDl(u)
    return () => { URL.revokeObjectURL(u); setDl(null) }     // 그림이 바뀌거나 떨어지면 거두고 비운다 — 거둔 주소로 링크를 다시 그리지 않는다
  }, [q.data, download])
  if (q.isLoading) return <Spinner />
  if (q.isError) return <QueryError error={q.error} onRetry={() => q.refetch()} what={`${alt}을(를) 그리지 못했습니다`} />
  if (!q.data) return null
  return (
    <div className="space-y-1">
      <BlobImg blob={q.data} alt={alt} className={className ?? 'max-w-full h-auto rounded border border-border bg-white'} />
      {download && dl && (
        <a href={dl} download={download} className="inline-flex items-center gap-1 underline text-xs">
          <Download size={12} /> SVG 내려받기
        </a>
      )}
    </div>
  )
}

/** 분석 거르기 — 제외 런도 넣기 · KE 튐 넣기 · 설정 세대(주소의 inv · kej · gen) */
export function FilterBar({ f, onChange, generations }: {
  f: AnalysisFilters; onChange: (patch: Partial<AnalysisFilters>) => void; generations: Array<string | null>
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs">
      <label className="inline-flex items-center gap-1.5">
        <input type="checkbox" checked={!!f.include_invalid} onChange={(e) => onChange({ include_invalid: e.target.checked })} />
        제외 까닭이 있는 런도 넣기(리포트가 있으면)
      </label>
      <label className="inline-flex items-center gap-1.5">
        <input type="checkbox" checked={!!f.include_ke_jump} onChange={(e) => onChange({ include_ke_jump: e.target.checked })} />
        KE 튐 런도 넣기
      </label>
      <label className="inline-flex items-center gap-1.5">
        설정 세대
        <select className="h-7 rounded border border-border bg-bg px-1" value={f.config_generation ?? ''}
                onChange={(e) => onChange({ config_generation: e.target.value || undefined })}>
          <option value="">모두</option>
          {generations.filter((g): g is string => !!g).map((g) => <option key={g} value={g}>{g}</option>)}
        </select>
      </label>
    </div>
  )
}

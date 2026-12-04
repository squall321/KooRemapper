// 리포트 화면의 「캠페인 런」 칸 — 그 리포트(런 하나)의 건강 판정 · 수치 · 제외 까닭과 추출 · 피크 출처 · d3plot 삭제 허가(GET /reports/{id}/health · /extraction). 캠페인 밖 리포트면 그리지 않는다
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Target } from 'lucide-react'
import { Badge, Spinner } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'
import { reportExtraction, reportHealth } from './api'
import { CLEARANCE_LABEL, CLEARANCE_REASON_LABEL, CLEARANCE_TONE, HEALTH_LABEL, num } from './labels'
import { Reasons, ValidityBadge } from './parts'

export function ReportRunPanel({ reportId }: { reportId: string }) {
  const h = useQuery({ queryKey: ['report-run-health', reportId], queryFn: () => reportHealth(reportId), retry: false })
  const x = useQuery({ queryKey: ['report-run-extraction', reportId], queryFn: () => reportExtraction(reportId), retry: false })
  if (h.isLoading) return <Spinner />
  if (h.isError) return <QueryError error={h.error} onRetry={() => h.refetch()} what="캠페인 런 건강을 불러오지 못했습니다" />
  const hd = h.data!
  // 캠페인 밖 리포트 — 문턱 묶음이 없다(캠페인 런이면 주인이 아니어도 판정 · 문턱은 온다)
  if (!hd.thresholds) return null
  const ex = x.data
  return (
    <section aria-label="캠페인 런" className="rounded border border-border p-2 space-y-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <Target size={13} className="text-primary" aria-hidden />
        <span className="font-medium text-fg">캠페인 런</span>
        {hd.campaign
          ? <Link to={`/campaigns/${hd.campaign.campaign_id}?tab=health`} className="text-primary hover:underline">{hd.campaign.name}</Link>
          : <span className="text-muted">(다른 사람의 캠페인 — 판정만 보입니다)</span>}
        {hd.run_key && <span className="mono">{hd.run_key}</span>}
        <ValidityBadge status={hd.validity.status} />
        <Reasons items={hd.validity.reasons} />
        {hd.excluded_by.length > 0 && <span className="text-muted">통계에서 뺌 — <Reasons items={hd.excluded_by} /></span>}
      </div>
      {hd.health && (
        <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-muted">
          {Object.entries(hd.health).filter(([k]) => k !== 'thresholds_ref').map(([k, v]) => (
            <span key={k} title={k}>{HEALTH_LABEL[k] ?? k} <b className="text-fg">{typeof v === 'number' ? num(v) : typeof v === 'boolean' ? (v ? '예' : '아니오') : String(v ?? '—')}</b></span>
          ))}
          <span className="mono" title="판정에 쓴 문턱 묶음">{hd.thresholds.ref}</span>
        </div>
      )}
      {x.isError ? <QueryError error={x.error} onRetry={() => x.refetch()} what="추출 · 삭제 허가를 불러오지 못했습니다" /> : ex && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
          <span className="text-muted">피크 출처 {ex.peak_provenance.known ? <b className="text-fg">{ex.peak_provenance.peak_source ?? '?'}</b> : '모름'}
            {ex.peak_provenance.states_total != null ? ` · 상태 ${ex.peak_provenance.states_read ?? '?'}/${ex.peak_provenance.states_total}` : ''}</span>
          {ex.peak_provenance.peak_may_be_missed && <Badge tone="canceled">피크를 놓쳤을 수 있음</Badge>}
          {ex.clearance && (
            <>
              <Badge tone={CLEARANCE_TONE[ex.clearance.status]} title={ex.clearance.status}>{CLEARANCE_LABEL[ex.clearance.status]}</Badge>
              <Reasons items={ex.clearance.reasons} map={CLEARANCE_REASON_LABEL} />
            </>
          )}
          {ex.extraction && Array.isArray(ex.extraction.fields_extracted) && (
            <span className="text-muted">뽑은 장 {(ex.extraction.fields_extracted as unknown[]).map((f) => (typeof f === 'string' ? f : String((f as { field?: string }).field))).join(', ')}</span>
          )}
        </div>
      )}
    </section>
  )
}

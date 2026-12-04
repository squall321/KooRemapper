// 캠페인 하나 /campaigns/:id — 탭 일곱(개요 · 반입 · 건강 · 분석 · 비교 · 설정 · 묶음)이 주소(?tab=)에 산다. 탭마다 칸 울타리
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { ArrowLeft, BarChart3, FileStack, GitCompare, HeartPulse, Inbox, Info, Settings2 } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Badge, EmptyState, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { cn } from '@/shared/lib/cn'
import { getCampaign } from './api'
import { OverviewTab } from './OverviewTab'
import { IntakeTab } from './IntakeTab'
import { HealthTab } from './HealthTab'
import { AnalysisTab } from './AnalysisTab'
import { CompareTab } from './CompareTab'
import { SettingsTab } from './SettingsTab'
import { BundlesTab } from './BundlesTab'

const TABS: Array<{ key: string; label: string; icon: LucideIcon }> = [
  { key: 'overview', label: '개요', icon: Info },
  { key: 'intake', label: '반입', icon: Inbox },
  { key: 'health', label: '건강', icon: HeartPulse },
  { key: 'analysis', label: '분석', icon: BarChart3 },
  { key: 'compare', label: '비교', icon: GitCompare },
  { key: 'settings', label: '설정', icon: Settings2 },
  { key: 'bundles', label: '묶음', icon: FileStack },
]

export function CampaignPage() {
  const { id = '' } = useParams()
  const [sp, setSp] = useSearchParams()
  const tab = TABS.some((t) => t.key === sp.get('tab')) ? sp.get('tab')! : 'overview'
  const camp = useQuery({ queryKey: ['campaign', id], queryFn: () => getCampaign(id) })
  /** 탭을 바꾸면 그 탭의 주소 칸만 남긴다(다른 탭의 거르기는 버린다) */
  const goTab = (k: string) => setSp(k === 'overview' ? new URLSearchParams() : new URLSearchParams({ tab: k }), { replace: true })

  if (camp.isLoading) return <div className="p-10 text-center"><Spinner /></div>
  if (camp.isError || !camp.data) {
    const notFound = axios.isAxiosError(camp.error) && camp.error.response?.status === 404
    return (
      <div className="space-y-3">
        <Link to="/campaigns" className="text-xs text-muted flex items-center gap-1"><ArrowLeft size={12} aria-hidden /> 캠페인 목록</Link>
        {notFound
          ? <EmptyState title="캠페인을 찾을 수 없습니다" hint="지워졌거나 다른 사람의 캠페인입니다(캠페인은 만든 사람만 봅니다)." />
          : <QueryError error={camp.error} onRetry={() => camp.refetch()} what="캠페인을 불러오지 못했습니다" />}
      </div>
    )
  }
  const c = camp.data
  const counts = c.counts
  return (
    <div className="space-y-3">
      <Link to="/campaigns" className="text-xs text-muted flex items-center gap-1"><ArrowLeft size={12} aria-hidden /> 캠페인 목록</Link>
      <PageHeader
        title={c.name}
        desc={<span className="inline-flex flex-wrap items-center gap-2">
          {c.project && <span>과제 {c.project}{c.dev_rev ? ` · ${c.dev_rev}` : ''}</span>}
          {counts && <span>런 {counts.listed} · 리포트 {counts.with_report}</span>}
          {counts && counts.rejected > 0 && <Badge tone="failed">거절 {counts.rejected}</Badge>}
          <span className="mono text-[11px] text-muted">{c.campaign_id}</span>
        </span>}
      />
      <div role="tablist" aria-label="캠페인 작업대" className="flex flex-wrap gap-1 border-b border-border">
        {TABS.map((t) => {
          const on = t.key === tab
          return (
            <button key={t.key} role="tab" aria-selected={on} aria-controls="campaign-tabpanel" onClick={() => goTab(t.key)}
                    className={cn('flex items-center gap-1.5 px-3 py-2 text-sm border-b-2 -mb-px', on ? 'border-primary text-primary font-medium' : 'border-transparent text-muted hover:text-fg')}>
              <t.icon size={14} aria-hidden /> {t.label}
            </button>
          )
        })}
      </div>
      <div role="tabpanel" id="campaign-tabpanel" aria-label={TABS.find((t) => t.key === tab)?.label}>
        <PanelBoundary name={TABS.find((t) => t.key === tab)?.label ?? tab} resetKey={`${id}:${tab}`}>
          {tab === 'overview' && <OverviewTab campaign={c} onTab={goTab} />}
          {tab === 'intake' && <IntakeTab campaign={c} />}
          {tab === 'health' && <HealthTab campaign={c} />}
          {tab === 'analysis' && <AnalysisTab campaign={c} />}
          {tab === 'compare' && <CompareTab campaign={c} />}
          {tab === 'settings' && <SettingsTab campaign={c} />}
          {tab === 'bundles' && <BundlesTab campaign={c} />}
        </PanelBoundary>
      </div>
    </div>
  )
}

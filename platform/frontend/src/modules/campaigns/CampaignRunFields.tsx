// 리포트 반입의 캠페인 런 칸 — 캠페인 고르기(내 캠페인) · 런 열쇠(run_key — 기다리는 런을 제안). 세션 리포트 칸의 「K 한 번에」 와 캠페인 반입 탭이 함께 쓴다
import { useId } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ingestStatus } from './api'
import { useCampaignOptions } from './CampaignChoices'

const PENDING_HINT = 500

export function CampaignRunFields({ campaignId, runKey, onCampaign, onRunKey, fixedCampaign = false, compact = false }: {
  campaignId: string
  runKey: string
  onCampaign?: (id: string) => void
  onRunKey: (k: string) => void
  /** 캠페인 화면 안 — 캠페인 칸 없이 런 열쇠만 */
  fixedCampaign?: boolean
  /** 세션 리포트 칸의 좁은 줄 꼴 */
  compact?: boolean
}) {
  const ids = { camp: useId(), run: useId(), list: useId() }
  const pick = useCampaignOptions({ selected: [campaignId], compact, enabled: !fixedCampaign })
  const pending = useQuery({
    queryKey: ['campaign-ingest', campaignId, 'pending-keys'],
    queryFn: () => ingestStatus(campaignId, { state: 'pending', limit: PENDING_HINT, offset: 0 }),
    enabled: !!campaignId, staleTime: 10_000,
  })
  const keys = pending.data?.runs.map((r) => r.run_key) ?? []
  const row = compact ? 'flex items-center gap-2' : 'space-y-1'
  const lab = compact ? 'w-12 shrink-0 text-muted' : 'block text-xs font-medium text-muted'
  const box = compact ? 'border border-border rounded px-1 py-0.5 bg-transparent text-xs flex-1 min-w-0' : 'h-9 w-full rounded-md border border-border bg-bg px-2 text-sm'
  return (
    <>
      {!fixedCampaign && (
        <>
          <div className={row}>
            <label htmlFor={ids.camp} className={lab}>캠페인</label>
            <select id={ids.camp} className={box} value={campaignId} onChange={(e) => { onCampaign?.(e.target.value); onRunKey('') }}>
              <option value="">캠페인 밖(보통 반입)</option>
              {pick.options.map((c) => <option key={c.campaign_id} value={c.campaign_id}>{c.name}{c.project ? ` · ${c.project}` : ''}</option>)}
            </select>
          </div>
          <div className={compact ? 'pl-14' : ''}>{pick.controls}</div>
        </>
      )}
      {(fixedCampaign || campaignId) && (
        <div className={row}>
          <label htmlFor={ids.run} className={lab}>런 열쇠</label>
          <input id={ids.run} list={ids.list} value={runKey} onChange={(e) => onRunKey(e.target.value.trim())} className={box}
                 placeholder={keys.length ? `기다리는 런 ${pending.data?.matched ?? keys.length}개 — 고르거나 치십시오` : 'run_key(런 목록에 있는 열쇠)'}
                 aria-describedby={compact ? undefined : `${ids.run}-hint`} />
          <datalist id={ids.list}>{keys.map((k) => <option key={k} value={k} />)}</datalist>
          {!compact && <div id={`${ids.run}-hint`} className="text-[11px] text-muted">런 목록에 없는 열쇠는 거절됩니다. 이미 리포트를 가진 런에 같은 내용이면 건너뛰고, 다른 내용이면 거절합니다(가진 리포트는 그대로).</div>}
        </div>
      )}
    </>
  )
}

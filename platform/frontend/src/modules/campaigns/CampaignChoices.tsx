// 캠페인 고르기의 찾기 · 쪽 — 고르기(<select>)가 쓸 옵션과 그 아래 찾는 칸 · 쪽 넘김(예전 고르기 넷은 첫 200 개만 읽어 그 뒤 캠페인을 고를 수 없었다 · 검토 12-04)
import { useEffect, useId, useState, type ReactNode } from 'react'
import { useQueries, useQuery } from '@tanstack/react-query'
import { Input } from '@/shared/ui/ui'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { getCampaign, listCampaigns, type Campaign } from './api'

export const PICK_LIMIT = 50

/** 고를 캠페인 — 이름 찾기(q) · 쪽(50개씩)으로 서버에 묻는다. 고른 값(selected)이 이 쪽에 없어도 따로 읽어 옵션에 남긴다(고른 것이 사라지지
 *  않게). exclude 는 옵션에서 뺄 캠페인(지금 캠페인). controls 는 고르기 옆에 두는 찾는 칸 · 쪽 줄 · 실패 상자 */
export function useCampaignOptions({ selected, exclude, compact = false, enabled = true }: {
  selected: string[]; exclude?: string; compact?: boolean; enabled?: boolean
}): { options: Campaign[]; controls: ReactNode; total: number | null } {
  const searchId = useId()
  const [text, setText] = useState('')
  const [q, setQ] = useState('')
  const [offset, setOffset] = useState(0)
  useEffect(() => {
    if (text.trim() === q) return
    const t = setTimeout(() => { setQ(text.trim()); setOffset(0) }, 300)
    return () => clearTimeout(t)
  }, [text]) // eslint-disable-line react-hooks/exhaustive-deps
  const page = useQuery({ queryKey: ['campaigns', 'pick', q, offset], queryFn: () => listCampaigns({ q, limit: PICK_LIMIT, offset }), staleTime: 30_000,
                          enabled })
  const items = (page.data?.campaigns ?? []).filter((x) => x.campaign_id !== exclude)
  const missing = enabled ? selected.filter((id) => id && id !== exclude && !items.some((x) => x.campaign_id === id)) : []
  const extra = useQueries({ queries: missing.map((id) => ({ queryKey: ['campaign', id], queryFn: () => getCampaign(id), staleTime: 60_000 })) })
  const kept = extra.map((e) => e.data).filter((x): x is Campaign => !!x)
  const total = page.data?.total ?? null
  const controls = (
    <div className={compact ? 'flex flex-wrap items-center gap-2' : 'space-y-1'}>
      <Input id={searchId} type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="캠페인 이름으로 찾기"
             aria-label="캠페인 이름으로 찾기" className={compact ? 'h-7 w-48 text-xs' : 'h-8 text-xs'} />
      {page.data && total != null && (total > PICK_LIMIT || offset > 0) && (
        <Pagination className="flex items-center gap-2" offset={offset} limit={PICK_LIMIT} count={page.data.campaigns.length} total={total} onChange={setOffset} />
      )}
      {page.data && q && !total && <span className="text-xs text-muted">「{q}」 이 든 캠페인이 없습니다</span>}
      {page.isError && <QueryError error={page.error} onRetry={() => page.refetch()} what="캠페인 목록을 불러오지 못했습니다" />}
    </div>
  )
  return { options: [...kept, ...items], controls, total }
}

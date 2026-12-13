// 캠페인 고르기의 찾기 · 쪽 시험 — 첫 200 개에 갇히지 않는다: 이름 찾기 · 다음 쪽 · 고른 값은 이 쪽에 없어도 옵션에 남는다(검토 12-04)
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { Campaign } from './api'

const ALL = Array.from({ length: 260 }, (_, i) => ({ campaign_id: `ID${i}`, name: `캠페인 ${String(i).padStart(3, '0')}` }) as Campaign)
const calls: Array<{ q?: string; offset: number; limit: number }> = []
vi.mock('./api', async (orig) => ({
  ...(await orig<typeof import('./api')>()),
  listCampaigns: async (p: { q?: string; limit: number; offset: number }) => {
    calls.push({ q: p.q, offset: p.offset, limit: p.limit })
    const hit = ALL.filter((c) => !p.q || c.name.includes(p.q))
    return { total: hit.length, campaigns: hit.slice(p.offset, p.offset + p.limit) }
  },
  getCampaign: async (id: string) => ALL.find((c) => c.campaign_id === id)!,
}))
const { useCampaignOptions } = await import('./CampaignChoices')

function Picker({ selected }: { selected: string }) {
  const pick = useCampaignOptions({ selected: [selected], exclude: 'ID0' })
  return (
    <div>
      <select aria-label="고르기" value={selected} onChange={() => {}}>
        {pick.options.map((c) => <option key={c.campaign_id} value={c.campaign_id}>{c.name}</option>)}
      </select>
      {pick.controls}
    </div>
  )
}
afterEach(() => { cleanup(); calls.length = 0 })
const names = () => [...(screen.getByLabelText('고르기') as HTMLSelectElement).options].map((o) => o.textContent)

describe('useCampaignOptions', () => {
  it('한 쪽 50 개 · 고른 값은 쪽 밖이어도 남는다 · 이름 찾기 · 다음 쪽', async () => {
    render(<QueryClientProvider client={new QueryClient()}><Picker selected="ID250" /></QueryClientProvider>)
    await waitFor(() => expect(names()).toContain('캠페인 250'))         // 200 개 밖의 고른 캠페인도 옵션에 있다
    expect(names()).not.toContain('캠페인 000')                          // 지금 캠페인은 뺀다
    expect(names().length).toBe(1 + 49)
    fireEvent.click(within(screen.getByRole('navigation', { name: '쪽 넘김' })).getByRole('button', { name: /다음/ }))
    await waitFor(() => expect(names()).toContain('캠페인 050'))
    expect(calls.at(-1)).toMatchObject({ offset: 50, limit: 50 })
    fireEvent.change(screen.getByLabelText('캠페인 이름으로 찾기'), { target: { value: '캠페인 23' } })
    await waitFor(() => expect(calls.at(-1)).toMatchObject({ q: '캠페인 23', offset: 0 }))
    await waitFor(() => expect(names()).toEqual(['캠페인 250', ...Array.from({ length: 10 }, (_, i) => `캠페인 23${i}`)]))
  })
})

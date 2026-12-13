// 캠페인 분석 · 설정 쌍 비교가 설정(부품 무리 · 쌍 규칙)을 못 받았을 때 「무리 없음」 · 빈 화면이 아니라 실패를 말하는지(검토 12-04)
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { Campaign } from './api'

const never = () => new Promise<never>(() => {})
vi.mock('./api', async (orig) => ({
  ...(await orig<typeof import('./api')>()),
  getSettings: async () => { throw new Error('설정 받기 실패(시험)') },
  provenance: async () => ({ generations: [], total: 0 }),
  angleTable: never, angleStats: never, peakTable: never, partMargin: never, siteTable: never, hotspotSites: never,
  listCampaigns: async () => ({ total: 0, campaigns: [] }),
}))
const { AnalysisTab } = await import('./AnalysisTab')
const { CompareTab } = await import('./CompareTab')

afterEach(cleanup)
const C = { campaign_id: 'C1', thickness_axis: null } as unknown as Campaign
const wrap = (ui: React.ReactNode) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>)

describe('설정을 못 받으면', () => {
  it('분석 탭 — 부품 무리를 「정하지 않아 모든 파트(all) 하나」 로 말하지 않고 실패를 말한다', async () => {
    wrap(<AnalysisTab campaign={C} />)
    expect(await screen.findByText(/부품 무리\(설정\)를 불러오지 못했습니다/)).toBeTruthy()
    expect(screen.queryByText(/정하지 않아 모든 파트\(all\) 하나/)).toBeNull()
    expect(screen.queryByText(/설정 탭에서 무리 정하기/)).toBeNull()
  })
  it('설정 쌍 비교 — 쌍 규칙을 못 받았다고 말한다', async () => {
    wrap(<CompareTab campaign={C} />)
    expect(await screen.findByText(/쌍 규칙\(설정\)을 불러오지 못했습니다/)).toBeTruthy()
  })
})

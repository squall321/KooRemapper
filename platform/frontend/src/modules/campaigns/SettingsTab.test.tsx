// 캠페인 설정 폼 시험 — 다시 받기(다시 연결 · 다른 탭의 새로 고침)가 고치던 값을 버리지 않고, 새 값이 오면 묻고, 고친 구역만 보내며, 저장이 성공하면 새 값에서 다시 시작한다(검토 12-04)
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { Campaign, CampaignSettings } from './api'

const server: { settings: CampaignSettings | null; gets: number; patches: unknown[]; failNext: boolean } = { settings: null, gets: 0, patches: [], failNext: false }
vi.mock('./api', async (orig) => ({
  ...(await orig<typeof import('./api')>()),
  getSettings: async () => {
    server.gets++
    if (server.failNext) { server.failNext = false; throw new Error('끊겼다') }
    return structuredClone(server.settings!)
  },
  patchSettings: async (_id: string, body: Record<string, unknown>) => {
    server.patches.push(body)
    const st = server.settings!
    const thr = (body.health_thresholds ?? {}) as Record<string, number>
    server.settings = { ...st, health_thresholds: { ...st.health_thresholds, values: { ...st.health_thresholds.values, ...thr },
                                                     changed: [...new Set([...st.health_thresholds.changed, ...Object.keys(thr)])] as never } }
    return { changed: Object.keys(body) }
  },
}))
const { SettingsTab } = await import('./SettingsTab')

const BASE: CampaignSettings = {
  campaign_id: 'C1',
  sections: ['health_thresholds', 'required_extractions', 'part_groups', 'criteria', 'sites', 'pair_rule', 'frame_offset'],
  health_thresholds: {
    values: { energy_ratio_max: 1.05, hg_over_ie_max: 0.1, added_mass_pct_max: 0.5, ke0_rel_tol: 0.1, contact_energy_min_mJ: -100 },
    ref: 'r', changed: [],
    defaults: { energy_ratio_max: 1.05, hg_over_ie_max: 0.1, added_mass_pct_max: 0.5, ke0_rel_tol: 0.1, contact_energy_min_mJ: -100 },
  },
  required_extractions: null, part_groups: [], criteria: [], sites: [], pair_rule: null, frame_offset: { dx: 1, dy: 2, dz: 3, source: null },
}

afterEach(cleanup)

async function mount() {
  server.settings = structuredClone(BASE)
  server.gets = 0
  server.patches = []
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={qc}><SettingsTab campaign={{ campaign_id: 'C1' } as Campaign} /></QueryClientProvider>)
  const box = await screen.findByLabelText('에너지비 상한') as HTMLInputElement
  return { qc, box }
}
const refetch = async (qc: QueryClient, n: number) => {
  await qc.invalidateQueries({ queryKey: ['campaign-settings', 'C1'] })
  await waitFor(() => expect(server.gets).toBe(n))
}

describe('설정 폼 — 고치던 값', () => {
  it('같은 값을 다시 받아도(다시 연결) 고치던 값이 남는다', async () => {
    const { qc, box } = await mount()
    fireEvent.change(box, { target: { value: '1.2' } })
    await refetch(qc, 2)
    expect((screen.getByLabelText('에너지비 상한') as HTMLInputElement).value).toBe('1.2')
    expect(screen.queryByText(/고치는 동안 서버의 설정이 바뀌었습니다/)).toBeNull()
  })

  it('다시 받기가 실패해도 폼은 그대로 — 실패 상자만 위에', async () => {
    const { qc, box } = await mount()
    fireEvent.change(box, { target: { value: '1.3' } })
    server.failNext = true
    await refetch(qc, 2)
    expect(await screen.findByText(/설정을 다시 받지 못했습니다/)).toBeTruthy()
    expect((screen.getByLabelText('에너지비 상한') as HTMLInputElement).value).toBe('1.3')
  })

  it('고치는 동안 다른 구역이 바뀌면 묻고, 저장은 고친 구역만 · 성공하면 새 값에서 다시 시작한다', async () => {
    const { qc, box } = await mount()
    fireEvent.change(box, { target: { value: '1.2' } })
    server.settings = { ...server.settings!, frame_offset: { dx: 9, dy: 9, dz: 9, source: '다른 탭' } }
    await refetch(qc, 2)
    expect(await screen.findByText(/고치는 동안 서버의 설정이 바뀌었습니다/)).toBeTruthy()
    expect((screen.getByLabelText('에너지비 상한') as HTMLInputElement).value).toBe('1.2')
    fireEvent.click(screen.getByRole('button', { name: /설정 저장/ }))
    await waitFor(() => expect(server.patches).toHaveLength(1))
    expect(server.patches[0]).toEqual({ health_thresholds: { energy_ratio_max: 1.2 } })     // 남이 바꾼 이동값을 옛 값으로 덮지 않는다
    await waitFor(() => expect(screen.queryByText(/고치는 동안 서버의 설정이 바뀌었습니다/)).toBeNull())
    expect((screen.getByLabelText('에너지비 상한') as HTMLInputElement).value).toBe('1.2')
    expect(screen.getByText(/설정 1개 구역을 한 번에 바꿨습니다/)).toBeTruthy()
  })

  it('고친 것이 없으면 새 값으로 다시 시작한다', async () => {
    const { qc } = await mount()
    server.settings = { ...server.settings!, health_thresholds: { ...server.settings!.health_thresholds,
      values: { ...server.settings!.health_thresholds.values, energy_ratio_max: 1.5 }, changed: ['energy_ratio_max'] } }
    await refetch(qc, 2)
    await waitFor(() => expect((screen.getByLabelText('에너지비 상한') as HTMLInputElement).value).toBe('1.5'))
  })
})

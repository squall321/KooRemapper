// 캠페인 개요 탭 시험 — 넘은 기준은 글로도 말하고, 못 잰 기준은 까닭을 적고, 할 일 단추가 그 탭의 그 보기로 보내며, 런 셋의 합이 목록이다
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { Campaign, CampaignOverview } from './api'

const server: { overview: CampaignOverview; asked: number } = { overview: null as never, asked: 0 }
vi.mock('./api', async (orig) => ({ ...(await orig<typeof import('./api')>()), campaignOverview: async () => { server.asked++; return structuredClone(server.overview) },
  updateCampaign: async () => ({ ...CAMPAIGN, changed: ['thickness_axis'] }) }))
const { OverviewTab } = await import('./OverviewTab')

const CAMPAIGN = { campaign_id: 'C1', name: '전각도 낙하', health_thresholds: { values: { energy_ratio_max: 1.05, hg_over_ie_max: 0.1, added_mass_pct_max: 0.5, ke0_rel_tol: 0.1, contact_energy_min_mJ: -100 }, changed: ['energy_ratio_max'], defaults: {} } } as unknown as Campaign
const spot = { where: 'P0041(아래쪽 근처, 덱 +Y)', label: '+Y', run_key: 'stcx:1:p0', case_key: 'c41', report_id: 'R1' }
const check = { ...spot, target: 'Front · Metal', scope: null, axis: 'von_mises', axis_label: 'von Mises 응력', unit: 'MPa', criterion: 3000, value: 4901, ratio: 4901 / 3000, n: 126, over: 4, part_id: 1, part: 'Front · Metal', failure_mode: null, why: null }
const MEASURED: CampaignOverview = {
  measured: true, headline: '잰 기준 1개를 넘었습니다', caveats: ['아직 리포트가 오지 않은 런이 1개입니다'], metric: 'peak_stress', unit: 'MPa',
  points: [{ key: 'over', text: '케이스 126개 가운데 4개(3%)에서 이 기준을 넘습니다.' }],
  parts: [{ ...spot, part_id: 1, name: 'Front · Metal', value: 4901 }], subject: { part_id: 1, name: 'Front · Metal', what: 'von Mises 응력', metric: 'von_mises', unit: 'MPa', limit: 3000 }, sides: [], map: null,
  checks: [check, { ...check, target: '무리 ghost', value: null, ratio: null, n: 0, over: 0, report_id: undefined, why: '그 이름의 부품 무리가 이 캠페인에 없습니다' }],
  left_out: [{ reason: 'no_provenance', runs: 1, text: '출처가 적혀 있지 않은 런 1개', fix: '런 목록의 출처 칸을 채우십시오.', tab: 'intake' }],
  counted: { listed: 4, with_report: 3, included: 2 },
  next: [{ tab: 'analysis', view: 'margin', text: '여유 표에서 기준을 넘은 방향을 보십시오.' }],
}
const EMPTY: CampaignOverview = { ...MEASURED, measured: false, headline: '아직 런 목록이 없습니다.', points: [], parts: [], subject: null, checks: [], left_out: [], caveats: [], metric: null, unit: null,
  counted: { listed: 0, with_report: 0, included: 0 }, next: [{ tab: 'intake', view: null, text: '런 목록부터 올리십시오.' }] }

afterEach(cleanup)

async function mount(o: CampaignOverview) {
  server.overview = o
  const onTab = vi.fn()
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><OverviewTab campaign={CAMPAIGN} onTab={onTab} /></QueryClientProvider>
    </MemoryRouter>)
  await screen.findByRole('region', { name: '캠페인 결론' })
  return onTab
}

describe('캠페인 개요', () => {
  it('넘은 기준은 「넘음」 이라 적고, 못 잰 기준은 까닭을 적는다', async () => {
    await mount(MEASURED)
    const [over, unknown] = within(screen.getByRole('list', { name: '기준마다의 여유' })).getAllByRole('listitem')
    expect(over.textContent).toContain('163% 넘음')
    expect(over.textContent).toContain('4,901 / 3,000 MPa')
    expect(within(over).getByRole('link').getAttribute('href')).toBe('/reports/R1')
    expect(unknown.textContent).toContain('재지 못했습니다 — 그 이름의 부품 무리가 이 캠페인에 없습니다')
    expect(unknown.textContent).not.toContain('%')
  })

  it('쪽마다의 값에는 결론이 말하는 파트와 그 단위를 적는다 — 응력이 가장 큰 파트가 아니고 지도도 없을 때', async () => {
    const side = { deck: '-Z', n: 2, value: 4300, where: 'F1_Back(뒷면, 덱 -Z)', in_top: 1 }
    await mount({ ...MEASURED, subject: { part_id: 2, name: 'PCB', what: '보드 변형률', metric: 'board_strain_ue', unit: 'µε', limit: 3000 }, sides: [{ ...side, side: '뒷면' }, { ...side, side: '앞면', deck: '+Z', value: 4100 }] })
    const rows = screen.getByLabelText('떨어진 쪽마다 가장 큰 보드 변형률')
    expect(rows.textContent).toContain('4,300 µε')
    expect(rows.textContent).not.toContain('MPa')
    expect(screen.getByText(/PCB 파트의 보드 변형률 값입니다/)).toBeTruthy()
  })

  it('기준 바로 곁의 값은 100%로 뭉개지 않는다', async () => {
    await mount({ ...MEASURED, checks: [{ ...check, value: 3012, ratio: 1.004 }, { ...check, value: 2988, ratio: 0.996 }] })
    const rows = within(screen.getByRole('list', { name: '기준마다의 여유' })).getAllByRole('listitem').map((x) => x.textContent!)
    expect(rows[0]).toContain('100.4% 넘음')
    expect(rows[1]).toContain('99.6%')
  })

  it('캠페인을 고치면 결론도 다시 묻는다 — 두께 축이 결론의 덱 축을 정한다', async () => {
    await mount(MEASURED)
    const before = server.asked
    fireEvent.click(screen.getByRole('button', { name: /고치기/ }))
    fireEvent.change(within(screen.getByRole('dialog')).getByLabelText(/두께 축/), { target: { value: 'X' } })
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: /저장/ }))
    await expect.poll(() => server.asked).toBeGreaterThan(before)
  })

  it('할 일 단추는 그 탭의 그 보기로 보낸다', async () => {
    const onTab = await mount(MEASURED)
    fireEvent.click(within(screen.getByRole('list', { name: '다음에 할 일' })).getByRole('button'))
    expect(onTab).toHaveBeenCalledWith('analysis', 'margin')
  })

  it('런 셋(셈에 넣음 · 받았지만 뺌 · 리포트 없음)의 합이 목록이고, 뺀 까닭과 고치는 법을 적는다', async () => {
    await mount(MEASURED)
    const n = within(screen.getByRole('list', { name: '런 수' })).getAllByRole('listitem').map((li) => Number(li.textContent!.match(/\d+$/)![0]))
    expect(n).toEqual([2, 1, 1])
    expect(screen.getByText(/출처가 적혀 있지 않은 런 1개를 뺐습니다\. 런 목록의 출처 칸을 채우십시오\./)).toBeTruthy()
  })

  it('아직 잰 것이 없으면 빈 상자를 두지 않는다', async () => {
    await mount(EMPTY)
    expect(screen.queryByText('기준에 얼마나 찼나')).toBeNull()
    expect(screen.queryByText('어디까지 믿을 수 있나')).toBeNull()
    expect(screen.queryByRole('list', { name: '런 수' })).toBeNull()
    expect(screen.getByRole('button', { name: /반입/ })).toBeTruthy()
  })
})

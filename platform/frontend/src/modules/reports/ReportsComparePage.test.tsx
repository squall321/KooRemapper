// 리포트 비교 화면 — 결론과 조심할 것이 먼저 나오는지, 값 · 차례를 바꾸면 표가 따라오는지, 못 견준 까닭을 말하는지
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { Report, ReportComparison } from '@/shared/api/types'

const api = vi.hoisted(() => ({ compareReports: vi.fn(), getReport: vi.fn() }))
vi.mock('@/shared/api/endpoints', async (orig) => ({ ...(await orig<object>()), ...api }))
import { ReportsComparePage, changeText } from './ReportsComparePage'

const report = (id: string, label: string, more: Partial<Report> = {}) => ({
  id, label, kind: 'sphere', n_cases: 26, drop_height: 1500, worst_stress: 1000, worst_g: 10, findings: [], summary: null, sim_params: null, eng_meta: null, created_at: '2026-12-26T00:00:00Z', ...more,
}) as unknown as Report
const cell = (value: number, mid: number | null, safety_factor: number | null = null) => ({ value, mid, case_key: 'c', where: '위쪽', safety_factor })
const DATA: ReportComparison = {
  measured: true, metric: 'peak_stress', unit: 'MPa', base: 'a',
  others: [{ id: 'b', headline: '최악 응력은 4.7배지만(1,046 → 4,901 MPa), 방향의 가운뎃값은 29% 낮습니다(496 → 352 MPa).', points: [{ key: 'worst', text: '가장 나쁜 파트는 두 리포트 모두 Front입니다.' }],
    caveats: ['떨어뜨린 방향이 다릅니다(26개 · 100개, 같은 방향 4개) — 방향이 많을수록 최댓값은 커지기 쉽습니다.'], ratio: 4.68, same_places: 4, same_set: false }],
  parts: [
    { part_id: 1, name: 'Front', by: { a: cell(1000, 500), b: cell(4700, 350) } },
    { part_id: 2, name: 'Motor', by: { a: cell(300, 100), b: cell(150, 160) } },
    { part_id: 3, name: null, by: { a: cell(200, 90) } },
  ],
}

function show(ids = 'a,b') {
  render(<MemoryRouter initialEntries={[`/reports/compare?ids=${ids}`]}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><ReportsComparePage /></QueryClientProvider></MemoryRouter>)
}
const rowNames = () => screen.getAllByRole('row').map((r) => r.textContent ?? '').filter((t) => /번/.test(t)).map((t) => t.split(' ')[0])

beforeEach(() => { api.compareReports.mockResolvedValue(DATA); api.getReport.mockImplementation(async (id: string) => report(id, id === 'a' ? '1차' : '2차', id === 'a' ? {} : { worst_stress: 4700 })) })
afterEach(() => { cleanup(); vi.clearAllMocks() })

describe('리포트 비교', () => {
  it('결론과 조심할 것을 먼저 말하고 파트마다의 변화를 적는다', async () => {
    show()
    const said = await screen.findByRole('region', { name: '견준 결론' })
    expect(within(said).getByText(/최악 응력은 4\.7배지만/)).toBeTruthy()
    expect(within(said).getByText(/떨어뜨린 방향이 다릅니다/)).toBeTruthy()
    expect(api.compareReports).toHaveBeenCalledWith(['a', 'b'])
    const front = screen.getByRole('row', { name: /Front/ })
    expect(front.textContent).toContain('4,700') ; expect(front.textContent).toContain('▲ 4.7배')
    expect(screen.getByRole('row', { name: /Motor/ }).textContent).toContain('▼ 50%')
    expect(screen.getByRole('row', { name: /파트 3/ }).textContent).toMatch(/200.*—$/)      // 한쪽에만 있는 파트는 견주지 않는다
  })

  it('가운뎃값으로 바꾸거나 차례를 바꾸면 표가 따라온다', async () => {
    show()
    await screen.findByRole('region', { name: '견준 결론' })
    expect(rowNames()).toEqual(['Front', 'Motor', '파트'])
    fireEvent.click(screen.getByRole('button', { name: '가운뎃값' }))
    expect(screen.getByRole('row', { name: /Front/ }).textContent).toContain('▼ 30%')
    expect(screen.getByRole('row', { name: /Motor/ }).textContent).toContain('▲ 60%')
    fireEvent.change(screen.getByRole('combobox', { name: '파트 차례' }), { target: { value: 'up' } })
    expect(rowNames()).toEqual(['Motor', 'Front', '파트'])
    fireEvent.change(screen.getByRole('searchbox', { name: '파트 거르기' }), { target: { value: '없는 파트' } })
    expect(screen.getByText('걸리는 파트가 없습니다')).toBeTruthy()
  })

  it('셋을 견주면 결론이 리포트마다 하나씩이고, 견줄 값이 없으면 그렇다고 말한다', async () => {
    api.compareReports.mockResolvedValueOnce({ ...DATA, others: [DATA.others[0], { ...DATA.others[0], id: 'c' }] })
    show('a,b,c')
    expect(await screen.findAllByRole('region', { name: /견준 결론$/ })).toHaveLength(2)
    cleanup()
    api.compareReports.mockResolvedValueOnce({ measured: false, metric: null, unit: null, base: 'a', others: [], parts: [] })
    show()
    expect(await screen.findByText(/모두에 있는 파트별 최댓값이 없어/)).toBeTruthy()
    expect(screen.getByText('조건과 요약')).toBeTruthy()
  })

  it('하나뿐이면 고르라고 말하고 서버에 묻지 않는다', async () => {
    show('a')
    expect(await screen.findByText('비교할 리포트가 둘 이상이어야 합니다')).toBeTruthy()
    expect(api.compareReports).not.toHaveBeenCalled()
  })

  it('변화는 두 배까지 백분율, 넘으면 배로 적는다', () => {
    expect([1.001, 1.44, 2, 4.68, 12.2, 0.21].map(changeText)).toEqual(['같음', '▲ 44%', '▲ 2.0배', '▲ 4.7배', '▲ 12배', '▼ 79%'])
  })
})

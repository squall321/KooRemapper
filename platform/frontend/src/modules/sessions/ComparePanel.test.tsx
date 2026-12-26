// 「덱 비교」 와 부품 앱의 출처 칸 시험 — 계보가 있으면 원본을 서버가 찾게 비워 보내고, 다른 덱을 고르면 그 번호를 보내며, 점검 줄 · 파트 · 접촉을 보인다
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { AxiosError } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { DeckCompareResult, SessionDetail, SessionFile } from '@/shared/api/types'

const compare = vi.fn()
const get = vi.fn()
const list = vi.fn()
const lineage = vi.fn()
vi.mock('@/shared/api/endpoints', () => ({
  deckCompare: (...a: unknown[]) => compare(...a),
  getSession: (...a: unknown[]) => get(...a),
  listSessions: (...a: unknown[]) => list(...a),
  sessionLineage: (...a: unknown[]) => lineage(...a),
}))
const { ComparePanel } = await import('./ComparePanel')
vi.mock('@/shared/api/attachment', () => ({ attachmentReview: async () => ({ status: 'none', candidates: [] }) }))
const { RevisionFollowPanel } = await import('./RevisionFollowPanel')

afterEach(() => { cleanup(); [compare, get, list, lineage].forEach((f) => f.mockReset()) })

const file = (id: number, filename: string, meta: object = { elements: 10, nodes: 20 }) => ({ id, filename, kind: 'input', size_bytes: 1, meta }) as unknown as SessionFile
const sess = (over: object) => ({ id: 'NEW', name: '돌려받은 덱', updated_at: 't', files: [], ...over }) as unknown as SessionDetail
const part = (pid: number, title: string, mass: number | null) => ({ pid, title, type: 'solid', elements: 8, thickness: null, mass, material: 'MAT_ELASTIC' })
const RESULT: DeckCompareResult = {
  a: { session_id: 'SRC', session_name: '원본', file_id: 1, filename: 'phone.k' }, b: { session_id: 'NEW', session_name: '새', file_id: 5, filename: 'phone.k' },
  verdict: 'check', summary: '파트 2 → 3개.',
  totals: { nodes: [100, 120], elements: [50, 64], parts: [2, 3], contacts: [1, 1], mass: [2e-5, 2.4e-5], mass_unknown: [0, 1], size: [[70, 150, 8], [70, 150, 8]] },
  replaced: { mass: [1e-5, 1.4e-5], mass_unknown: [[], []], box: null, center_shift: 0 },
  parts: { same: 1, removed: { total: 1, items: [part(2, 'BATTERY', 1e-5)] }, added: { total: 40, items: [part(1001, 'CELL', null)] },
           changed: { total: 2, items: [{ pid: 7, title: 'LID', changes: { thickness: [0.1, 0.2], bbox: [[], []] } },
             { pid: 8, title: 'VC', changes: { 'layer.2.modulus': [23.86, 35.79], 'layer.3.card.1.4': [1, 2], 'material_card.2.1': [0.1, 0.25], more_cells: [null, 4], layer_order: ['1 · 2 · 3', '3 · 2 · 1'] } }] } },
  contacts: { same: 0, removed: { total: 0, items: [] }, added: { total: 0, items: [] },
              changed: { total: 2, items: [{ id: 3, type: 'TIED', title: 'TAPE', follows: true, slave: { removed: [2], removed_total: 1, added: [1001], added_total: 1 } },
                { id: 4, type: 'AUTOMATIC', title: 'all', follows: null, friction: [0.2, 0.9], area: [2400, 900], renamed: ['old', 'all'] }] } },
  checks: [{ level: 'warn', code: 'mass_shift', message: '질량이 1.4 배가 됐습니다.', pids: [1001] }, { level: 'info', code: 'part_alone', message: '접촉이 없습니다.' }],
}
const wrap = (el: React.ReactNode) => render(<MemoryRouter><QueryClientProvider client={new QueryClient()}>{el}</QueryClientProvider></MemoryRouter>)

describe('덱 비교', () => {
  it('계보가 있으면 원본을 비워 보내고, 결과의 점검 줄 · 파트 · 접촉을 보인다', async () => {
    compare.mockResolvedValue(RESULT)
    get.mockResolvedValue(sess({ id: 'SRC', name: '원본', files: [file(1, 'phone.k'), file(2, 'other.k')] }))
    const files = [file(5, 'phone.k')]
    wrap(<ComparePanel files={files} session={sess({ files, derived_from: { session_id: 'SRC', at: '', kind: 'app', app: 'BatteryForge' }, main_deck: { file_id: 5, filename: 'phone.k', parts: 3, elements: 64 } })} />)
    await screen.findByText('확인할 것 있음')
    expect(compare.mock.calls[0][0]).toEqual({ a: undefined, b: { session_id: 'NEW', file_id: 5 } })
    const text = document.body.textContent!
    for (const s of ['질량이 1.4 배가 됐습니다.', '없어진 파트 1개', '새로 생긴 파트 40개', '나머지 39개는 줄였습니다.', '두께 0.1 → 0.2 · 자리가 바뀜',
                     '층 2 탄성계수 23.86 → 35.79 · 층 3 재질 카드 1 의 4째 칸 1 → 2 · 재질 카드 2 의 1째 칸 0.1 → 0.25 · 다른 칸 4곳 더',
                     '바꾼 파트를 따라감', 'slave − 2 + 1001', '+14', '바꾼 자리의 질량', '2.000e-5', '질량(잰 파트만)', '마찰 0.2 → 0.9', '맞붙는 넓이(어림) 2,400 → 900', '층 차례 1 · 2 · 3 → 3 · 2 · 1', '이름 old → all', '(+20.0%)', '(+40.0%)']) expect(text).toContain(s)
    // 기준 덱을 사람이 고르면 그 세션 · 파일을 적어 보낸다
    fireEvent.change(await screen.findByLabelText('기준 덱'), { target: { value: '2' } })
    await waitFor(() => expect(compare).toHaveBeenLastCalledWith({ a: { session_id: 'SRC', file_id: 2 }, b: { session_id: 'NEW', file_id: 5 } }))
  })

  it('주 덱 후보가 여럿이면 대상 덱도 비워 보내 서버가 고르게 한다', async () => {
    compare.mockResolvedValue({ ...RESULT, b: { ...RESULT.b, file_id: 6 } })
    get.mockResolvedValue(sess({ id: 'SRC', name: '원본', files: [file(1, 'phone.k')] }))
    const files = [file(5, 'fpcb_flat.k'), file(6, 'phone.k')]
    wrap(<ComparePanel files={files} session={sess({ files, derived_from: { session_id: 'SRC', at: '', kind: 'app', app: 'InterconnectForge' }, main_deck: null })} />)
    await screen.findByText('확인할 것 있음')
    expect(compare.mock.calls[0][0]).toEqual({ a: undefined, b: { session_id: 'NEW' } })
    expect((screen.getByLabelText('대상(이 세션의 덱)') as HTMLSelectElement).value).toBe('6')
  })

  it('계보가 없고 덱이 둘이면 주 덱을 기준으로 나중 덱을 견준다. 인클루드는 처음에 고르지 않는다', async () => {
    compare.mockResolvedValue({ ...RESULT, totals: null, replaced: null, parts: null, contacts: null, verdict: 'broken', summary: '못 견줌' })
    const files = [file(1, 'main.k', { elements: 10, includes: ['mesh/body.k'] }), file(2, 'out.k'), file(3, 'mesh/body.k'), file(4, 'note.txt', {})]
    wrap(<ComparePanel files={files} session={sess({ files, main_deck: { file_id: 1, filename: 'main.k', parts: 1, elements: 10 } })} />)
    await screen.findByText('덱이 온전하지 않음')
    expect(compare.mock.calls[0][0]).toEqual({ a: { session_id: 'NEW', file_id: 1 }, b: { session_id: 'NEW', file_id: 2 } })
    expect((screen.getByLabelText('대상(이 세션의 덱)') as HTMLSelectElement).options.length).toBe(3)
  })

  it('덱이 하나뿐이면 다른 세션을 고르게 하고, 고르기 전에는 묻지 않는다', async () => {
    list.mockResolvedValue({ items: [sess({ id: 'X', name: '옆 세션' })], total: 1, truncated: false, limit: 50, offset: 0 })
    get.mockResolvedValue(sess({ id: 'X', name: '옆 세션', files: [file(9, 'x.k')] }))
    compare.mockResolvedValue(RESULT)
    const files = [file(5, 'phone.k')]
    wrap(<ComparePanel files={files} session={sess({ files })} />)
    fireEvent.change(await screen.findByLabelText('견줄 세션 고르기'), { target: { value: 'X' } })
    await waitFor(() => expect(compare).toHaveBeenCalledWith({ a: { session_id: 'X' }, b: { session_id: 'NEW', file_id: 5 } }))
    cleanup()
    wrap(<ComparePanel files={[file(8, 'note.txt', {})]} session={sess({})} />)
    expect(document.body.textContent).toContain('견줄 덱이 없습니다')
  })

  it('서버가 짝을 못 정하면(422) 개요가 먼저 보이는 덱으로 한 번 더 묻고, 무엇을 견주었는지 말한다', async () => {
    compare.mockRejectedValueOnce(Object.assign(new AxiosError('x'), { response: { status: 422, data: {} } }))
    compare.mockResolvedValue({ ...RESULT, b: { ...RESULT.b, file_id: 6 } })
    get.mockResolvedValue(sess({ id: 'SRC', name: '원본', files: [file(1, 'phone.k'), file(2, 'ref.k')] }))
    const files = [file(5, 'ref.k'), file(6, 'phone.k', { elements: 900 })]
    wrap(<ComparePanel files={files} session={sess({ files, derived_from: { session_id: 'SRC', at: '', kind: 'app', app: 'PackageForge' }, main_deck: null })} />)
    await screen.findByText('확인할 것 있음')
    expect(compare.mock.calls.map((c) => c[0].b)).toEqual([{ session_id: 'NEW' }, { session_id: 'NEW', file_id: 6 }])
    expect(document.body.textContent).toContain('덱이 여럿이라 「phone.k」 을 원본의 「phone.k」 과 견주었습니다')
    expect((screen.getByLabelText('대상(이 세션의 덱)') as HTMLSelectElement).value).toBe('6')
  })

  it('그래도 짝을 못 정하면 고장이 아니라 고를 것이 남았다고 말한다', async () => {
    compare.mockRejectedValue(Object.assign(new AxiosError('x'), { response: { status: 422, data: { message: 'b: file_id 를 적으십시오' } } }))
    get.mockResolvedValue(sess({ id: 'SRC', name: '원본', files: [file(1, 'phone.k'), file(2, 'ref.k')] }))
    const files = [file(5, 'phone.k'), file(6, 'ref.k')]
    wrap(<ComparePanel files={files} session={sess({ files, derived_from: { session_id: 'SRC', at: '', kind: 'app', app: 'InterconnectForge' }, main_deck: null })} />)
    expect((await screen.findByRole('status')).textContent).toContain('위에서 대상 덱을 고르십시오')
    expect(document.body.textContent).not.toContain('견주지 못했습니다')
  })

  it('인클루드가 아직 없어 요소가 0 인 주 덱도 견준다 — 빠진 파일은 서버가 말한다', async () => {
    compare.mockResolvedValue({ ...RESULT, totals: null, replaced: null, parts: null, contacts: null, verdict: 'broken', summary: '못 견줌' })
    get.mockResolvedValue(sess({ id: 'SRC', name: '원본', files: [file(1, 'phone.k')] }))
    const files = [file(5, 'phone.k', { elements: 0, includes: ['mesh.k'] })]
    wrap(<ComparePanel files={files} session={sess({ files, derived_from: { session_id: 'SRC', at: '', kind: 'app', app: 'A' }, main_deck: { file_id: 5, filename: 'phone.k', parts: 0, elements: 0 } })} />)
    await screen.findByText('덱이 온전하지 않음')
    expect(compare.mock.calls[0][0]).toEqual({ a: undefined, b: { session_id: 'NEW', file_id: 5 } })
  })

  it('고른 덱을 지우면 남은 덱으로 견주고, 하나만 남으면 「이 세션의 다른 파일」 을 거둔다', async () => {
    compare.mockResolvedValue(RESULT)
    list.mockResolvedValue({ items: [], total: 0, truncated: false, limit: 50, offset: 0 })
    const all = [file(1, 'main.k'), file(2, 'out.k'), file(3, 'out2.k')]
    const main_deck = { file_id: 1, filename: 'main.k', parts: 1, elements: 10 }
    const qc = new QueryClient()
    const ui = (files: SessionFile[]) => <MemoryRouter><QueryClientProvider client={qc}><ComparePanel files={files} session={sess({ files, main_deck })} /></QueryClientProvider></MemoryRouter>
    const { rerender } = render(ui(all))
    fireEvent.change(await screen.findByLabelText('대상(이 세션의 덱)'), { target: { value: '2' } })
    await waitFor(() => expect(compare).toHaveBeenLastCalledWith({ a: { session_id: 'NEW', file_id: 1 }, b: { session_id: 'NEW', file_id: 2 } }))
    rerender(ui([all[0], all[2]]))
    await waitFor(() => expect(compare).toHaveBeenLastCalledWith({ a: { session_id: 'NEW', file_id: 1 }, b: { session_id: 'NEW', file_id: 3 } }))
    rerender(ui([all[0]]))
    expect((screen.getByLabelText('기준') as HTMLSelectElement).value).toBe('other')
    expect(await screen.findByLabelText('견줄 세션 고르기')).toBeTruthy()
  })
})

describe('부품 앱의 출처', () => {
  it('앞 세션을 번호가 아니라 이름으로 잇고, 볼 수 없으면 번호로 남긴다', async () => {
    const d = { session_id: 'SRC', at: '2026-12-24T10:00:00Z', kind: 'app', app: 'BatteryForge' }
    lineage.mockResolvedValue({ derived_from: d, head_session_id: null, job: null, ancestors: [], children_total: 0, summary: null })
    get.mockResolvedValue(sess({ id: 'SRC', name: '낙하 모델 원본' }))
    wrap(<RevisionFollowPanel readOnly session={sess({ derived_from: d })} />)
    expect((await screen.findByRole('link', { name: '낙하 모델 원본' })).getAttribute('href')).toBe('/sessions/SRC')
    expect(screen.getByRole('link', { name: '원본과 무엇이 다른지 보기 →' }).getAttribute('href')).toBe('/sessions/NEW?tab=compare')
    expect(document.body.textContent).not.toContain('2026-12-24T10:00:00Z')
    cleanup()
    get.mockRejectedValue(new Error('404'))
    wrap(<RevisionFollowPanel readOnly session={sess({ derived_from: d })} />)
    expect(await screen.findByRole('link', { name: 'SRC' })).toBeTruthy()
  })

  it('앱 · 항목 · 판 · 주소 · 바뀐 점을 보이고 이월의 칸은 보이지 않는다', async () => {
    const d = { session_id: 'SRC', at: '2026-12-24T10:00:00Z', kind: 'app', app: 'BatteryForge', item: 'pouch-4000', revision: 'r3' }
    lineage.mockResolvedValue({ derived_from: d, head_session_id: null, job: null, ancestors: [], children_total: 1, summary: null,
      children: { items: [{ session_id: 'C', name: '자식', plan_key: null, state: null, kind: 'app', app: 'ThermalForge', item: 'vc', revision: 'r1' }], total: 1, next_cursor: null } })
    wrap(<RevisionFollowPanel readOnly session={sess({ derived_from: { ...d, actor: 'ai', url: '/apps/battery/i/3', notes: ['셀을 갈음'] } })} />)
    const a = await screen.findByRole('link', { name: '앱에서 보기' })
    expect(a.getAttribute('href')).toBe('/apps/battery/i/3')
    expect(document.body.textContent).not.toContain('localhost')
    wrap(<RevisionFollowPanel readOnly session={sess({ derived_from: { ...d, url: 'https://hwax@other.example/x' } })} />)
    expect(await screen.findByText(/\(other\.example\)/)).toBeTruthy()       // 다른 서버로 가면 그 이름을 보인다
    expect(await screen.findByText('자식')).toBeTruthy()
    const text = document.body.textContent!
    for (const s of ['BatteryForge', 'pouch-4000 · r3', 'AI가 보냄', '셀을 갈음', 'ThermalForge · vc · r1']) expect(text).toContain(s)
    expect(text).not.toContain('새 판 과제')
    expect(text).not.toContain('계획')
  })
})

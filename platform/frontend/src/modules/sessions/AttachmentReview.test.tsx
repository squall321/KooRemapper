// 부착 검토 화면 시험 — 정할 것이 없으면 비고, 덱과 까닭을 골라야 정하며, 옮긴 안을 이웃 · 거리로 짓고, 묶일 자리를 원본 · 안 · 미리 센 자리로 견준다
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { AttachmentCandidate, AttachmentReviewData, TiedCounts, TiedFaces } from '@/shared/api/attachment'

const api = vi.hoisted(() => ({ review: vi.fn(), choose: vi.fn(), build: vi.fn(), faces: vi.fn() }))
vi.mock('@/shared/api/attachment', () => ({
  attachmentReview: (...a: unknown[]) => api.review(...a), chooseAttachment: (...a: unknown[]) => api.choose(...a),
  buildMoved: (...a: unknown[]) => api.build(...a), attachmentFaces: (...a: unknown[]) => api.faces(...a),
}))
const { AttachmentReview } = await import('./AttachmentReview')

const cand = (over: Partial<AttachmentCandidate>): AttachmentCandidate => ({
  session_id: 'KEEP', name: '개정 B', label: '그대로 둔 안', moves: [], stay: [8], job: { id: 'J', state: 'done', detail: null },
  deck: { file_id: 1, filename: 'deck.k', sha256: 'a'.repeat(64) }, decks: 1, chosen: false, review: null, ...over,
})
const MOVED = cand({ session_id: 'MOVE', name: '개정 B · 옮김', label: 'PID 8 — PID 3 따라', moves: [{ pid: 8, leader: 3, offset_mm: [0, 0, 0], with: [3, 2] }], stay: [],
                     deck: { file_id: 2, filename: 'deck2.k', sha256: 'b'.repeat(64) } })
const data = (over: Partial<AttachmentReviewData> = {}): AttachmentReviewData => ({
  session_id: 'KEEP', status: 'pending', why: '부착 검토가 남았습니다', unread: false, inherited: [], can_choose: true, candidates: [cand({}), MOVED],
  rows: [{ pid: 8, name: 'MASS', why: null, with: [
    { pid: 3, name: 'BRACKET', action: 'transform', translation: [0.5, 0, -0.25], rotation_deg: 0 }, { pid: 2, name: 'RIB', action: 'morph', translation: null, rotation_deg: null }] }], ...over,
})
const counts = (tied: number, lost: number, gap: number): TiedCounts =>
  ({ nodes: 4, tied, outside: 4 - tied, lost, moved: 0, max_gap_mm: gap, overlap_mm2: tied * 1.5, footprint_mm2: 6, outside_nids: [], lost_nids: [] })
const drawing = (gaps: (number | null)[]) =>
  ({ faces: [[[0, 0], [4, 0], [4, 3], [0, 3]]], own: [[[1, 1], [3, 1], [3, 2], [1, 2]]], nodes: gaps.map((g, i) => [101 + i, 1 + (i % 2) * 2, 1 + (i > 1 ? 1 : 0), g] as [number, number, number, number | null]) })
const FACES: TiedFaces = {
  pid: 8, leader: 3, tie_ratio: 0.05, reason: null, notes: ['PID 8 에는 다른 연결도 있습니다(rbe2 1)'], tie: { contact: 801, type: 'TIED_SURFACE_TO_SURFACE', slave: 8, masters: [3] },
  source: { counts: counts(3, 0, 0.1), drawing: drawing([0, 0.1, 0, 0]) },
  decks: [{ session_id: 'KEEP', counts: counts(2, 2, 0.34721), drawing: drawing([0.34721, 0, null, 0]), reason: null },
          { session_id: 'MOVE', counts: counts(3, 0, 0.1), drawing: drawing([0, 0.1, 0, 0]), reason: null }],
  preview: { leader: 3, counts: counts(3, 0, 0.1), reason: null, suggestion: { offset_mm: [0.625, 0, 0], outside: 0, max_gap_mm: 0, max_shift_mm: 0.625, budget_reached: false } },
}

beforeEach(() => { api.choose.mockResolvedValue({}); api.build.mockResolvedValue({ session_id: 'NEW', created: true }); api.faces.mockResolvedValue(FACES) })
afterEach(() => { cleanup(); vi.clearAllMocks() })
const show = async (d: AttachmentReviewData, sessionId = d.session_id) => {
  api.review.mockResolvedValue(d)
  render(<MemoryRouter><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AttachmentReview sessionId={sessionId} /></QueryClientProvider></MemoryRouter>)
  return screen.findByLabelText('부착 검토')
}
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const link = (box: HTMLElement, name: string) => within(box).getByRole('link', { name }).getAttribute('href')

describe('부착 검토', () => {
  it('정할 것이 없는 세션에는 아무것도 없다', async () => {
    api.review.mockResolvedValue(data({ status: 'none', candidates: [], rows: [] }))
    const { container } = render(<MemoryRouter><QueryClientProvider client={new QueryClient()}><AttachmentReview sessionId="S" /></QueryClientProvider></MemoryRouter>)
    await waitFor(() => expect(api.review).toHaveBeenCalled())
    await new Promise((r) => setTimeout(r, 20))
    expect(container.textContent).toBe('')
  })

  it('이웃이 한 일을 보이고, 덱과 까닭이 있어야 그 안의 지문으로 정한다', async () => {
    const box = await show(data())
    expect(box.textContent).toContain('정할 것이 남음')
    expect(box.textContent).toContain('PID 8 MASS — 그대로 두었습니다. 닿은 이웃 PID 3 BRACKET(X +0.5 · Z −0.25 mm 옮겨 감) · PID 2 RIB(모양이 바뀜)')
    const go = screen.getByRole('button', { name: '이 덱으로 정하기' })
    fireEvent.click(screen.getByLabelText('PID 8 — PID 3 따라'))
    expect(go).toHaveProperty('disabled', true)
    fireEvent.change(screen.getByLabelText('이 덱을 쓰는 까닭'), { target: { value: '  묶인 절점이 원본과 같다  ' } })
    api.choose.mockRejectedValueOnce(new Error('화면을 연 뒤에 덱이 바뀌었습니다'))
    fireEvent.click(go)
    expect(await screen.findByRole('alert')).toHaveProperty('textContent', '화면을 연 뒤에 덱이 바뀌었습니다')
    expect(api.choose).toHaveBeenCalledWith('MOVE', 'b'.repeat(64), '묶인 절점이 원본과 같다')
    await waitFor(() => expect(api.review.mock.calls.length).toBeGreaterThan(1))          // 거절이면 지금 것을 다시 읽는다
  })

  it('입력 덱이 둘인 세션은 고를 수 없는 까닭을 말한다', async () => {
    const box = await show(data({ candidates: [cand({ deck: null, decks: 2 })], rows: [] }))
    expect(screen.getByLabelText('그대로 둔 안')).toHaveProperty('disabled', true)
    expect(box.textContent).toContain('입력 덱이 2개라 고를 수 없습니다')
  })

  it('덱이 서지 않은 안은 고를 수 없고, 짓지 못한 까닭과 바뀐 덱의 지난 결정을 보인다', async () => {
    const box = await show(data({ candidates: [cand({ review: { note: '확인함', at: '2026-12-26T00:00:00Z', stale: true } }), { ...MOVED, deck: null, job: { id: 'J', state: 'failed', detail: 'include_edit' } }] }))
    expect(screen.getByLabelText('PID 8 — PID 3 따라')).toHaveProperty('disabled', true)
    for (const t of ['덱을 짓지 못함', 'include_edit', '정한 뒤 덱이 바뀌어 다시 정해야 합니다 — 「확인함」']) expect(box.textContent).toContain(t)
  })

  it('다른 안으로 정했으면 이 덱은 나가지 않는다고 말하고, 남의 세션이면 고르는 칸이 없다', async () => {
    const box = await show(data({ can_choose: false, candidates: [cand({}), { ...MOVED, chosen: true, review: { note: '따라 옮김', at: 't', stale: false } }] }))
    expect(box.textContent).toContain('다른 안을 쓰기로 정했습니다. 이 세션의 덱은 자동 해석에 나가지 않습니다.')
    expect(link(box, '세션 열기')).toBe('/sessions/MOVE?tab=revision#attachment')
    expect(within(box).queryAllByRole('radio')).toHaveLength(0)
    expect(within(box).queryByRole('textbox')).toBeNull()
    expect(box.textContent).toContain('쓸 덱은 세션 주인이 정합니다.')
    expect(box.textContent).not.toContain('옮긴 안 짓기')
  })

  it('앞 덱에서 넘어온 것은 볼 수 있는 세션만 잇는다', async () => {
    const box = await show(data({ rows: [], candidates: [cand({ stay: [] })], inherited: [{ session_id: 'UP', pid: 8, with: [3] }, { session_id: null, pid: 9, with: [4] }] }))
    expect(link(box, '그 세션 보기')).toBe('/sessions/UP?tab=revision#attachment')
    expect(within(box).getAllByRole('listitem').map((e) => e.textContent)).toEqual(['PID 8 ↔ PID 3 — 앞 덱에서 정하지 않고 넘어왔습니다 · 그 세션 보기', 'PID 9 ↔ PID 4 — 앞 덱에서 정하지 않고 넘어왔습니다'])
    expect(within(box).queryByRole('button', { name: '묶일 자리 견주기' })).toBeNull()
  })
})

describe('옮긴 안 짓기', () => {
  it('통째로 옮긴 이웃만 따라가고, 제자리에서는 거리가 있어야 하며, 찾은 자리를 넣어 짓는다', async () => {
    await show(data({ candidates: [cand({})] }))
    const leader = screen.getByLabelText('따라갈 이웃') as HTMLSelectElement
    expect([...leader.options].map((o) => o.textContent)).toEqual(['PID 3 (X +0.5 · Z −0.25 mm 옮겨 감)', '제자리에서'])
    const go = screen.getByRole('button', { name: '옮긴 안 짓기' })
    fireEvent.change(leader, { target: { value: '' } })
    expect(go).toHaveProperty('disabled', true)
    fireEvent.change(screen.getByLabelText('Y 로 더 옮길 거리(mm)'), { target: { value: '-0.5' } })
    fireEvent.click(go)
    await waitFor(() => expect(api.build).toHaveBeenLastCalledWith('KEEP', { pid: 8, leader: null, offset_mm: [0, -0.5, 0] }))
    click('묶일 자리 견주기')
    fireEvent.click(await screen.findByRole('button', { name: '찾은 자리 넣기 — X +0.625' }))
    fireEvent.click(await screen.findByRole('button', { name: '옮긴 안 짓기' }))
    await waitFor(() => expect(api.build).toHaveBeenLastCalledWith('KEEP', { pid: 8, leader: 3, offset_mm: [0.625, 0, 0] }))
    expect((await screen.findByText(/옮긴 안을 짓고 있습니다/)).querySelector('a')?.getAttribute('href')).toBe('/sessions/NEW?tab=revision#attachment')
  })
})

describe('묶일 자리 견주기', () => {
  const lines = async () => within(await screen.findByRole('table', { name: '안마다 묶일 자리' })).getAllByRole('row').slice(1).map((r) => [...r.children].map((c) => c.textContent))

  it('누른 뒤에만 읽고, 원본 · 안 · 아직 짓지 않은 자리를 견준다 — 이미 지은 이동은 미리 센 줄에서 뺀다', async () => {
    await show(data())
    expect(api.faces).not.toHaveBeenCalled()
    click('묶일 자리 견주기')
    expect(await lines()).toEqual([
      ['원본(앞 덱)', '3 / 4', '—', '0.1 mm', '4.5 mm² (75%)'],
      ['그대로 둔 안', '2 / 4', '2개 잃음', '0.347 mm', '3 mm² (50%)'],
      ['PID 8 — PID 3 따라벗어난 절점이 가장 적음', '3 / 4', '같음', '0.1 mm', '4.5 mm² (75%)'],
      ['미리 셈 — PID 3 따라간 뒤 X +0.625 mm', '4 / 4', '1개 더 묶임', '0 mm', '—'],
    ])
    expect(api.faces).toHaveBeenCalledWith('KEEP', 8, 3)
    expect(document.body.textContent).toContain('실제로 묶였는지는 해석 로그에서 확인하십시오')
    expect(document.body.textContent).toContain('PID 8 에는 다른 연결도 있습니다')
    // 그림은 덱이 있는 셋뿐이고, 벗어난 절점을 고르면 안마다 어디에 놓이는지 말한다
    expect(screen.getAllByRole('img').map((e) => e.getAttribute('aria-label'))).toEqual([
      '원본(앞 덱) — 절점 4개 가운데 1개가 기준 면을 벗어남(잃음 0개)', '그대로 둔 안 — 절점 4개 가운데 2개가 기준 면을 벗어남(잃음 2개)', 'PID 8 — PID 3 따라 — 절점 4개 가운데 1개가 기준 면을 벗어남(잃음 0개)'])
    expect(within(screen.getByRole('table', { name: '벗어난 절점' })).getAllByRole('button').map((e) => e.textContent)).toEqual(['101', '103', '102'])     // 잃은 것부터
    click('103')
    expect(screen.getByRole('status').textContent).toBe('절점 103 — 원본(앞 덱) 면 위 / 그대로 둔 안 가까운 면 없음 / PID 8 — PID 3 따라 면 위')
    click('101')
    expect(screen.getByRole('status').textContent).toContain('그대로 둔 안 0.347 mm 벗어남')
  })

  it('재지 못하면 까닭을 말하고, 닿은 이웃이 여럿이면 고른 짝을 잰다', async () => {
    api.faces.mockImplementation(async (_: string, pid: number, leader: number) => (leader === 2 ? { ...FACES, pid, leader, reason: '두 부품을 묶는 TIED 접촉을 덱에서 찾지 못했습니다', tie: null, source: null, decks: [], preview: null } : FACES))
    await show(data())
    click('묶일 자리 견주기')
    await lines()
    fireEvent.change(screen.getByLabelText('견줄 두 부품'), { target: { value: '1' } })
    await screen.findByText('묶일 자리를 재지 못했습니다 — 두 부품을 묶는 TIED 접촉을 덱에서 찾지 못했습니다')
    expect(screen.queryByRole('table', { name: '안마다 묶일 자리' })).toBeNull()
  })

  it('옮긴 안의 화면에서도 옮긴 짝을 잰다', async () => {
    await show(data({ session_id: 'MOVE', rows: [] }))
    click('묶일 자리 견주기')
    await lines()
    expect(api.faces).toHaveBeenCalledWith('MOVE', 8, 3)
  })
})

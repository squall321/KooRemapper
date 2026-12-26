// 「개정 따라가기」 의 새 파트 접촉 시험 — 파생 폼은 기본값(알리기만)을 보내지 않고 물려받기만 보내며, 적용 보고의 새 파트 줄에 목록을 보인다(DF-RL3 (e))
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { SessionFile, SessionSummary } from '@/shared/api/types'

const derive = vi.fn()
const lineage = vi.fn()
const jsonFile = vi.fn()
vi.mock('@/shared/api/endpoints', () => ({
  deriveSession: (...a: unknown[]) => derive(...a),
  sessionLineage: (...a: unknown[]) => lineage(...a),
  sessionJsonFile: (...a: unknown[]) => jsonFile(...a),
}))
vi.mock('@/shared/api/attachment', () => ({ attachmentReview: async () => ({ status: 'none', candidates: [] }) }))
const { RevisionFollowPanel } = await import('./RevisionFollowPanel')

afterEach(() => { cleanup(); derive.mockReset(); lineage.mockReset(); jsonFile.mockReset() })

const SESSION = { id: 'S1', name: '앞 세션', dev_rev: null } as unknown as SessionSummary
const REPORT = { id: 9, filename: 'deck_carryover.json', kind: 'output', sha256: 'x' } as unknown as SessionFile

function show(files: SessionFile[] = []) {
  return render(<MemoryRouter><QueryClientProvider client={new QueryClient()}><RevisionFollowPanel session={SESSION} files={files} /></QueryClientProvider></MemoryRouter>)
}
const derived = (inherited: number) => ({
  derived_from: { session_id: 'S0', plan_key: 'k', step_forge_project: null, at: '', by: '', state: 'final' }, head_session_id: null, job: null, ancestors: [], children_total: 0,
  summary: { plan_key: 'k', ok: true, output_written: true, counts: { add: 1 }, contacts: { inherited, review: 1 }, truncated: false, next_cursor: null },
})
const row = (over: object) => ({ from: 3, to: null, type: 'AUTOMATIC_SURFACE_TO_SURFACE', other: 7, other_type: 'part', how: 'copy', set: null, new_set: null, line: 12, file: null, ...over })
const report = (mode: string, c: object) => ({
  policy: { rebind: 'refuse', shared_nodes: 'refuse', rebind_tol: null, new_part_contacts: mode }, rebind: [], shared: [],
  added: [{ name: 'BOSS', pid: 10, result: 'applied',
            contacts: { like_pid: 5, distance: 0.12, covered_by_all: false, inherited: [], inheritable: [], review: [{ what: 'cnrb', id: null, line: null, file: null, why: '짓지 않았다' }], ...c } }],
})

describe('새 파트의 접촉', () => {
  it('파생 폼 — 기본값은 보내지 않고 물려받기를 고르면 보낸다', async () => {
    lineage.mockResolvedValue({ derived_from: null, children_total: 0, ancestors: [], head_session_id: null, job: null, summary: null })
    derive.mockResolvedValue({ session_id: 'S2' })
    const { container } = show()
    const input = await waitFor(() => { const e = container.querySelector('input[type=file]'); expect(e).not.toBeNull(); return e as HTMLInputElement })
    fireEvent.change(input, { target: { files: [new File(['{}'], 'plan.json')] } })
    fireEvent.click(screen.getByRole('button', { name: /파생 짓기/ }))
    await waitFor(() => expect(derive).toHaveBeenCalledTimes(1))
    expect(derive.mock.calls[0][3].new_part_contacts).toBeUndefined()
    expect(derive.mock.calls[0][3].new_part_velocity).toBeUndefined()
    fireEvent.change(screen.getByLabelText('새 파트의 접촉 정책'), { target: { value: 'inherit' } })
    expect(document.body.textContent).toContain('닮은 옛 파트는 판정이 아니라 후보입니다')
    fireEvent.change(screen.getByLabelText('새 파트의 초기 속도 정책'), { target: { value: 'inherit' } })
    fireEvent.click(screen.getByRole('button', { name: /파생 짓기/ }))
    await waitFor(() => expect(derive).toHaveBeenCalledTimes(2))
    expect(derive.mock.calls[1][3].new_part_contacts).toBe('inherit')
    expect(derive.mock.calls[1][3].new_part_velocity).toBe('inherit')
  })

  it('알리기만이면 물려받을 수 있는 접촉과 사람이 볼 것을 보인다', async () => {
    lineage.mockResolvedValue(derived(0))
    jsonFile.mockResolvedValue(report('report', { inheritable: [row({}), row({ from: 8, type: 'TIED_SURFACE_TO_SURFACE', gap_mm: 0.4 })],
                                                       review: [{ what: 'missing_in_card', id: null, line: 77, file: null, other: null, keyword: '*INITIAL_VELOCITY', why: '새 파트는 없다' }] }))
    show([REPORT])
    const box = await screen.findByLabelText('새 파트의 접촉 목록')
    expect(box.textContent).toContain('닮은 옛 파트 PID 5')
    expect(box.textContent).toContain('물려받을 수 있는 접촉(덱에는 넣지 않았습니다) 2개')
    expect(box.textContent).toContain('CID 3 · 상대 PID 7 · 접촉을 베낌')
    expect(box.textContent).toContain('접촉을 베낌 · 상대에서 0.400 mm 떨어짐')
    expect(box.textContent).toContain('사람이 볼 것 1개')
    expect(box.textContent).toContain('missing_in_card *INITIAL_VELOCITY — 새 파트는 없다 (주 덱:77)')
    expect(document.body.textContent).toContain('물려받은 접촉 0 · 사람이 볼 것 1')
  })

  it('덱에 넣지 않은 새 파트가 있으면 그 수를 말하고, 없으면 말하지 않는다', async () => {
    const d = derived(0)
    lineage.mockResolvedValue({ ...d, summary: { ...d.summary, left_out: 2 } })
    show()
    await waitFor(() => expect(document.body.textContent).toContain('덱에 넣지 않은 새 파트 2개'))
    cleanup()
    lineage.mockResolvedValue({ ...d, summary: { ...d.summary, left_out: 0 } })
    show()
    await waitFor(() => expect(document.body.textContent).toContain('계획 줄 — add 1'))
    expect(document.body.textContent).not.toContain('덱에 넣지 않은 새 파트')
  })

  it('초기 속도 — 걸었으면 이웃과 세트를, 걸지 않았으면 까닭을 보인다', async () => {
    lineage.mockResolvedValue(derived(0))
    const r = report('report', {})
    const v = [{ inherited: true, from: [2, 5], keyword: '*INITIAL_VELOCITY', set: 52, why: null }, { inherited: false, from: [2, 5], keyword: null, set: null, why: '맞닿은 이웃들의 초기 속도가 다르다' }]
    jsonFile.mockResolvedValue({ ...r, policy: { ...r.policy, new_part_velocity: 'inherit' }, added: v.map((velocity) => ({ ...r.added[0], velocity })) })
    show([REPORT])
    const box = await screen.findByLabelText('새 파트의 접촉 목록')
    expect(box.textContent).toContain('맞닿은 이웃 PID 2 · 5 의 것을 *INITIAL_VELOCITY (절점 세트 52) 로 걸었습니다')
    expect(box.textContent).toContain('걸지 않았습니다. 맞닿은 이웃들의 초기 속도가 다르다')
    expect(document.body.textContent).toContain('새 파트의 초기 속도 inherit')
  })

  it('물려받았으면 새 번호를 보이고, 접촉 칸이 없는 옛 보고도 그린다', async () => {
    lineage.mockResolvedValue(derived(2))
    jsonFile.mockResolvedValue(report('inherit', { inherited: [row({ to: 41 }), row({ to: 3, how: 'set_copy', set: 5, new_set: 6 })] }))
    show([REPORT])
    const box = await screen.findByLabelText('새 파트의 접촉 목록')
    expect(box.textContent).toContain('CID 3 → 41')
    expect(box.textContent).toContain('파트 세트를 베낌 5 → 6')
    cleanup()
    jsonFile.mockResolvedValue({ policy: undefined, added: [{ name: 'OLD', result: 'skipped', why: '사람이 정한다' }] })
    show([{ ...REPORT, id: 10 } as SessionFile])
    expect((await screen.findByLabelText('새 파트의 접촉 목록')).textContent).toContain('사람이 정한다')
  })
})

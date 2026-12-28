// 세트 상세 패널 — 켠 자리의 표, 고를 것을 묻고 다시 보내기, 짓지 못한 까닭, 모두 끈 구성
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { SessionDetail } from '@/shared/api/types'

const { build, look } = vi.hoisted(() => ({ build: vi.fn(), look: vi.fn() }))
vi.mock('@/shared/api/endpoints', () => ({ buildSetDeck: (...a: unknown[]) => build(...a), getSetDeck: (...a: unknown[]) => look(...a) }))
import { SetDeckPanel } from './SetDeckPanel'

afterEach(() => { cleanup(); vi.clearAllMocks() })
const NONE = { session_id: 'S', base_session_id: null, job: null, deck: { file_id: 1, filename: 'phone.k' }, state: 'none', record: null, record_file_id: null }
const session = { id: 'S', name: '폰', files: [{ id: 1, filename: 'phone.k', kind: 'input' }] } as unknown as SessionDetail
const Where = () => { const l = useLocation(); return <div data-testid="where">{l.pathname + l.search}</div> }
const open = (s = session) => render(
  <MemoryRouter initialEntries={['/sessions/S']}><QueryClientProvider client={new QueryClient()}><Where /><Routes><Route path="/sessions/:id" element={<SetDeckPanel session={s} />} /></Routes></QueryClientProvider></MemoryRouter>)
const drop = (...names: string[]) => fireEvent.drop(screen.getByRole('button', { name: '구성과 묶음 고르기' }), { dataTransfer: { files: names.map((n) => new File(['{}'], n)) } })
const refuse = (status: number, message: string, data: object) => Object.assign(new Error(message), { isAxiosError: true, response: { status, data: { success: false, message, data } } })

describe('세트 상세', () => {
  it('켠 자리마다 항목 · 파트 번호 · 질량을 보이고, 덱에 들지 못한 자리를 까닭과 함께 말한다', async () => {
    look.mockResolvedValue({ ...NONE, state: 'on', base_session_id: 'B', record: {
      made_by: { app: 'dynaforge' }, config: { id: 'c', project: 'p', revision: 'r', name: '칩 넣음' },
      slots: [{ slot: '/p/set.step/left', rel: 'set.step/left', app: 'interconnect_forge', item: 'chip-7', version: 3, level: 'full', groups: ['body'], mass_delta_g: 0.0352,
                pids_out: [{ pid: 40, name: 'holder' }], pids_in: [{ pid: 42, name: 'chip 1', body: 'die' }, { pid: 43, name: 'chip 2', body: null }],
                contacts: [{ id: 11, title: 'glue', keyword: '*CONTACT_TIED' }], sets: [] },
              // 부품 앱이 파일로 받은 형상을 넣은 덱 — 자리를 모르면 빠진 부품의 이름을 보인다
              { slot: null, rel: null, app: 'interconnect_forge', item: 'flex-2', version: 1, level: 'lump', groups: [], mass_delta_g: null,
                pids_out: [{ pid: 50, name: 'rough flex' }], pids_in: [{ pid: 60, name: 'sheet', body: 'graphite_1' }, { pid: 60, name: 'sheet', body: 'adhesive_1' }, { pid: 61, name: 'flex', body: null }], contacts: [], sets: [] }],
      cad_only: [{ slot: '/p/set.step/right', groups: [], why: '부품 앱이 덱 조각을 내지 않았습니다' }], refit: ['/p/set.step/top'], later: [{ tool: 'strip' }] } })
    open()
    const table = await screen.findByRole('table', { name: '켠 상세' })
    for (const t of ['set.step/left', 'chip-7', '40(holder)', '42(die) · 43(chip 2)', '+0.0352 g', '접촉 1 · 세트 0']) expect(table.textContent).toContain(t)
    expect(table.querySelectorAll('tbody tr')[1].querySelector('td')?.textContent).toBe('rough flex')
    // 파트 하나가 몸체 여럿이면 번호는 한 번만 적는다
    expect(table.textContent).toContain('60(graphite_1, adhesive_1) · 61(flex)')
    expect(screen.getByText(/원래 부품으로 남은 자리 2곳/)).toBeTruthy()
    expect(screen.getByText(/부품 앱이 덱 조각을 내지 않았습니다/)).toBeTruthy()
    expect(screen.getByText(/켠 뒤에 거친 작업 — strip/)).toBeTruthy()
    // 켠 덱에서는 다시 지을 때만 올리는 칸을 연다
    expect(screen.queryByRole('button', { name: '구성과 묶음 고르기' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: '다르게 고른 구성으로 다시 짓기' }))
    expect(screen.getByRole('button', { name: '구성과 묶음 고르기' })).toBeTruthy()
  })

  it('구성이 말하지 않은 번호를 묻고, 고른 값을 실어 다시 보낸다 — 이어진 물음은 앞의 고름과 함께 간다', async () => {
    look.mockResolvedValue(NONE)
    build.mockRejectedValueOnce(refuse(422, '골라야 하는 것이 있습니다', { error: 'choice_needed', parts: [{ pid: 40, name: 'holder' }], needs: [
      { slot: '/p/a', what: 'pids', why: '구성에 없습니다', options: null }, { slot: '/p/a', what: 'level', why: '여럿입니다', options: ['full', 'shell'] }] }))
      .mockRejectedValueOnce(refuse(422, '골라야 하는 것이 있습니다', { error: 'choice_needed', needs: [{ slot: '/p/a', what: 'alone', why: '모릅니다', options: null, pids: [40] }] }))
      .mockResolvedValueOnce({ session_id: 'NEW', state: 'final', created: true, unused_bundles: [] })
    open()
    await screen.findByRole('button', { name: '구성과 묶음 고르기' })
    const go = screen.getByRole('button', { name: '덱 짓기' })
    expect(go).toHaveProperty('disabled', true)
    drop('setconfig.json', 'chip.zip')
    fireEvent.click(go)
    fireEvent.change(await screen.findByLabelText(/원본 덱의 파트 번호/), { target: { value: '40' } })
    expect(screen.getByText('40 holder')).toBeTruthy()
    expect(screen.getByRole('button', { name: '덱 짓기' })).toHaveProperty('disabled', true)
    fireEvent.change(screen.getByLabelText(/모델 수준/), { target: { value: 'full' } })
    fireEvent.click(screen.getByRole('button', { name: '덱 짓기' }))
    const box = () => screen.getByRole('checkbox') as HTMLInputElement
    fireEvent.click(await screen.findByRole('checkbox'))
    // 번호를 바꾸면 「이 자리만 쓴다」 는 확인은 옛 번호의 것이라 지운다
    fireEvent.change(screen.getByLabelText(/원본 덱의 파트 번호/), { target: { value: '41' } })
    expect(box().checked).toBe(false)
    expect(screen.getByText(/파트 41 번은/)).toBeTruthy()
    fireEvent.change(screen.getByLabelText(/원본 덱의 파트 번호/), { target: { value: '40' } })
    fireEvent.click(box())
    fireEvent.click(screen.getByRole('button', { name: '덱 짓기' }))
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/sessions/NEW?tab=revision'))
    expect(build.mock.calls.map((c) => c[3])).toEqual([{ slots: {} }, { slots: { '/p/a': { pids: [40], level: 'full' } } }, { slots: { '/p/a': { pids: [40], level: 'full', alone: true } } }])
    expect(build.mock.calls[0][1].name).toBe('setconfig.json')
    expect(build.mock.calls[0][2].map((f: File) => f.name)).toEqual(['chip.zip'])
  })

  it('거절은 서버의 까닭을, 모두 끈 구성은 원본 덱을, 짓지 못한 덱은 잡의 까닭을 보인다', async () => {
    look.mockResolvedValue({ ...NONE, state: 'failed', job: { id: 'J', state: 'failed', detail: '자리 /p/a — 이웃과 절점을 나눠 씁니다' } })
    build.mockRejectedValueOnce(refuse(409, '두 자리가 파트 하나를 나눠 씁니다', { error: 'pid_shared' })).mockResolvedValueOnce({ session_id: 'B', state: 'off', created: false, unused_bundles: [] })
    open()
    expect(await screen.findByText(/이웃과 절점을 나눠 씁니다/)).toBeTruthy()
    drop('c.json')
    fireEvent.click(screen.getByRole('button', { name: '덱 짓기' }))
    expect(await screen.findByText(/파트 하나를 나눠 씁니다/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '덱 짓기' }))
    expect((await screen.findByRole('link', { name: '원본 덱' })).getAttribute('href')).toBe('/sessions/B')
  })
})

// 「억지끼움」 시험 — 검사할 파일을 번호로 보내고, 자리에 나오는 부품만 물어 덱 파트 번호와 함께 설정을 청하며, 빠진 것과 가정을 보인다
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { PressfitCheckResult, PressmapConfigResult, SessionDetail, SessionFile } from '@/shared/api/types'

const check = vi.fn()
const make = vi.fn()
vi.mock('@/shared/api/endpoints', () => ({ pressfitCheck: (...a: unknown[]) => check(...a), pressmapConfig: (...a: unknown[]) => make(...a) }))
const { PressfitPanel } = await import('./PressfitPanel')

afterEach(() => { cleanup(); check.mockReset(); make.mockReset() })

const file = (id: number, filename: string, over: object = {}) => ({ id, filename, kind: 'input', size_bytes: 1, meta: {}, ...over }) as unknown as SessionFile
const FILES = [file(1, 'set.k', { meta: { elements: 10 } }), file(2, 'cad.zip'), file(3, 'foam.json'), file(4, 'pressed.json', { kind: 'output' })]
const session = { id: 'S', files: FILES, main_deck: { file_id: 1, filename: 'set.k' } } as unknown as SessionDetail
const INSTALL: PressfitCheckResult = {
  kind: 'setinstall', ok: true, problems: [], warnings: [], unresolved: [], uncovered: [],
  parts: [{ path: '/SET/FRAME', role: 'hard' }, { path: '/SET/FOAM', role: 'soft' }, { path: '/SET/PLATE', role: 'hard' }, { path: '/SET/SCREW', role: 'hard' }],
  seats: [{ region: 1, hard_below: '/SET/FRAME', hard_above: '/SET/PLATE', order: ['/SET/FOAM'], height_mm: { min: 0.3, p50: 0.3, max: 0.3 } }],
}
const PART: PressfitCheckResult = {
  kind: 'flatpart', ok: false, app: 'PCBForge', part_uid: 'P', press_ready: false, warnings: [], needs_for_press: [], assumptions: [],
  problems: [{ field: 'thickness_basis', text: '누르기 전인지 조립한 뒤인지 적으십시오.' }], view: { name: '시험판', layers: [{ index: 1, name: '아래층', thickness_mm: 0.05 }] }, laws: [{ layer: 1, kind: 'modulus', modulus_MPa: 0.8 }],
}
const show = (readOnly = false) => render(<QueryClientProvider client={new QueryClient()}><PressfitPanel session={session} files={FILES} readOnly={readOnly} /></QueryClientProvider>)
const pick = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })

describe('억지끼움', () => {
  it('올린 zip · JSON 만 고르게 하고, 두께 기준을 extra 로 보내며 고칠 것을 칸 이름으로 보인다', async () => {
    check.mockResolvedValue(PART)
    show(true)
    expect(within(screen.getByLabelText('검사할 파일')).queryByText('pressed.json')).toBeNull()
    expect(screen.queryByText('누르기 설정 만들기')).toBeNull()
    pick('검사할 파일', '3')
    fireEvent.click(screen.getByText('검사'))
    await screen.findByText('고칠 것 있음')
    expect(check).toHaveBeenLastCalledWith('S', { files: [3] })
    for (const s of ['thickness_basis', '누르기 전인지 조립한 뒤인지 적으십시오.', '1. 아래층 0.05 mm · 0.8 MPa']) expect(document.body.textContent).toContain(s)
    pick('두께 기준', 'free')
    fireEvent.click(screen.getByText('검사'))
    await waitFor(() => expect(check).toHaveBeenLastCalledWith('S', { files: [3], extra: { thickness_basis: 'free' } }))
  })

  it('자리에 나오는 부품만 묻고, 적은 번호와 파일로 설정을 청해 정할 것과 손계산을 보인다', async () => {
    check.mockResolvedValue(INSTALL)
    const none: PressmapConfigResult = { ready: false, needs: [{ field: 'drawn', text: '그려진 두께를 적으십시오.', who: '이 설정을 만드는 사람' }], warnings: [], assumptions: [], yaml: null, files: [], left_out: [], preview: [] }
    make.mockResolvedValueOnce(none)
    show()
    pick('설치 정보(StepForge)', '2')
    const foam = await screen.findByLabelText('/SET/FOAM 덱 파트 번호')
    expect(screen.queryByLabelText('/SET/SCREW 덱 파트 번호')).toBeNull()
    expect(screen.queryByLabelText('/SET/FRAME 부품 정보')).toBeNull()
    pick('/SET/FRAME 덱 파트 번호', '10')
    pick('/SET/PLATE 덱 파트 번호', '50, 0')
    expect((screen.getByText('설정 만들기') as HTMLButtonElement).disabled).toBe(true)
    pick('/SET/PLATE 덱 파트 번호', '50, 51')
    fireEvent.change(foam, { target: { value: '20 21' } })
    pick('/SET/FOAM 부품 정보', '3')
    pick('/SET/FOAM 두께 기준', 'free')
    pick('/SET/FOAM 방향', 'yes')
    fireEvent.click(screen.getByText('설정 만들기'))
    await screen.findByText('정할 것이 남아 만들지 않았습니다')
    expect(make.mock.calls[0]).toEqual(['S', { setinstall: 2, model: 1, parts: [
      { path: '/SET/FRAME', pids: [10], method: 'stress' }, { path: '/SET/FOAM', pids: [20, 21], method: 'stress', files: [3], extra: { thickness_basis: 'free' }, flipped: true },
      { path: '/SET/PLATE', pids: [50, 51], method: 'stress' }] }])
    expect(document.body.textContent).toContain('이 설정을 만드는 사람')

    make.mockResolvedValueOnce({ ...none, ready: true, needs: [], yaml: 'model: set.k\n', files: [{ id: 9, filename: 'pressmap.yaml', sha256: 'x' }], assumptions: [{ field: '/SET/FOAM: law', used: '직렬로 합친 곡선', why: '한 파트', effect: '층별 응력 없음' }],
      preview: [{ seat: 'seat1', height_mm: { min: 0.3, p50: 0.3, max: 0.3 }, free_mm: 0.4, pressure_MPa: { p50: 0.142857143, max: 0.142857143 }, compression: { '/SET/FOAM': [0.142857, 0.285714] } }] })
    pick('덱에 그려진 두께', 'free')
    fireEvent.click(screen.getByText('설정 만들기'))
    await screen.findByText('pressmap.yaml')
    expect(make.mock.calls[1][1].drawn).toBe('free')
    for (const s of ['압력 0.1429 MPa', '/SET/FOAM 14.3 % / 28.6 %', '직렬로 합친 곡선', 'model: set.k', '손계산입니다']) expect(document.body.textContent).toContain(s)
  })
})

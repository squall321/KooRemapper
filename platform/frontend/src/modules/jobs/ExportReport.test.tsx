// 내보내기 보고 표 시험 — export_solver 작업에만 단추 · 누를 때만 받음 · 못 옮김 · 근사가 앞 · 실패(strict)한 작업의 보고도 열림 · 덱을 읽다 거절한 보고는 까닭만 · 꼴이 아니면 말함
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { Job } from '@/shared/api/types'

const outputs = vi.fn()
const get = vi.fn()
vi.mock('@/shared/api/endpoints', () => ({ getJobOutputs: (...a: unknown[]) => outputs(...a) }))
vi.mock('@/shared/api/client', async (orig) => ({ ...(await orig<object>()), api: { get: (...a: unknown[]) => get(...a) } }))
const { ExportReportView } = await import('./ExportReport')

afterEach(() => { cleanup(); outputs.mockReset(); get.mockReset() })

const row = (keyword: string, n: Partial<Record<'exact' | 'approx' | 'dropped' | 'ignored', number>>, why: string[] = []) =>
  ({ keyword, exact: 0, approx: 0, dropped: 0, ignored: 0, ...n, why })
const REPORT = {
  format: 'kooremapper.export_solver', target: 'ansys', output_written: true, error: null,
  summary: { blocks: 5, exact: 1, approx: 1, dropped: 2, ignored: 1 },
  keywords: [row('*END', { ignored: 1 }), row('*NODE', { exact: 1 }), row('*PART', { approx: 1 }, ['제목만 옮긴다']), row('*MAT_ELASTIC', { dropped: 2 }, ['재질은 옮기지 않는다'])],
}
const JOB = { id: 'J1', session_id: 'S1', operation: 'export_solver', args: { model: 'a.k', target: 'ansys' }, status: 'succeeded', output_file_ids: [3, 4] } as unknown as Job
const show = (job: Job) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><ExportReportView job={job} /></QueryClientProvider>)
const files = (...names: string[]) => names.map((filename, i) => ({ id: 10 + i, filename }))

describe('내보내기 보고', () => {
  it('다른 오퍼레이션 · 산출 없는 작업에는 단추가 없다', () => {
    show({ ...JOB, operation: 'convert' } as Job)
    show({ ...JOB, output_file_ids: [] } as Job)
    expect(screen.queryByRole('button')).toBeNull()
  })

  it('누를 때만 받고, 못 옮김 · 근사가 앞에 온다', async () => {
    outputs.mockResolvedValue(files('a_ansys.cdb', 'a_ansys_export.json'))
    get.mockResolvedValue({ data: REPORT })
    show(JOB)
    expect(outputs).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: '내보내기 보고 보기' }))
    const rows = within(await screen.findByRole('table', { name: '내보내기 보고 표' })).getAllByRole('row').slice(1).map((r) => r.textContent)
    expect(rows.map((r) => r!.match(/\*[A-Z_]+/)![0])).toEqual(['*MAT_ELASTIC', '*PART', '*END', '*NODE'])
    expect(rows[0]).toBe('*MAT_ELASTIC재질은 옮기지 않는다2000')
    expect(get.mock.calls[0][0]).toBe('/sessions/S1/files/11/download')
    expect(screen.getByText(/못 옮김 2 · 근사 1 · 그대로 1 · 뜻 없음 1/)).toBeTruthy()
  })

  it('ANSYS 의 하중 파일과 Mechanical 로 오지 않는 것을 말한다 — 없으면 줄도 없다', async () => {
    outputs.mockResolvedValue(files('a_ansys.cdb', 'a_ansys_export.json', 'a_ansys_loads.inp'))
    get.mockResolvedValue({ data: { ...REPORT, loads_file: 'a_ansys_loads.inp', target_detail: { mechanical: { checked: false, not_imported: [{ what: 'cohesive_elements', count: 4, why: '받는 요소 목록에 없다' }] } } } })
    show(JOB)
    fireEvent.click(screen.getByRole('button', { name: '내보내기 보고 보기' }))
    expect((await screen.findByText('a_ansys_loads.inp')).parentElement!.textContent).toContain('명령(Commands) 개체')
    expect(screen.getByText('ANSYS Mechanical 로는 오지 않는 것 1가지')).toBeTruthy()
    expect(screen.getByText('cohesive_elements').parentElement!.textContent).toBe('cohesive_elements 4 — 받는 요소 목록에 없다')
    cleanup()
    get.mockResolvedValue({ data: { ...REPORT, loads_file: null, target_detail: { mechanical: { checked: false, not_imported: [] } } } })
    show(JOB)
    fireEvent.click(screen.getByRole('button', { name: '내보내기 보고 보기' }))
    await screen.findByRole('table', { name: '내보내기 보고 표' })
    expect(screen.queryByText(/명령\(Commands\)|오지 않는 것/)).toBeNull()
  })

  it('strict 로 실패한 작업 — 이름을 준 보고를 열고 까닭과 「쓰지 않았습니다」 를 보인다', async () => {
    outputs.mockResolvedValue(files('x_export.json', 'rep.json'))
    get.mockResolvedValue({ data: { ...REPORT, output_written: false, error: 'strict 라 쓰지 않았다' } })
    show({ ...JOB, status: 'failed', args: { ...JOB.args, report: 'rep.json' } } as Job)
    fireEvent.click(screen.getByRole('button', { name: '내보내기 보고 보기' }))
    expect(await screen.findByText('strict 라 쓰지 않았다')).toBeTruthy()
    expect(screen.getByText(/변환 파일은 쓰지 않았습니다/)).toBeTruthy()
    expect(get.mock.calls[0][0]).toBe('/sessions/S1/files/11/download')
  })

  it('덱을 읽다 거절한 작업 — 카드 수와 표가 없는 보고라 까닭만 보인다', async () => {
    const { summary: _summary, keywords: _keywords, ...refused } = REPORT                 // 바이너리는 덱을 읽기 전에 거절하면 두 칸을 적지 않는다
    outputs.mockResolvedValue(files('a_abaqus_export.json'))
    get.mockResolvedValue({ data: { ...refused, target: 'abaqus', output_written: false, error: '인클루드를 펼칠 수 없다 — *INCLUDE_TRANSFORM 는 따라가지 않는다(d.k:22)', target_detail: null } })
    render(<p>둘레 화면</p>)
    show({ ...JOB, status: 'failed' } as Job)
    fireEvent.click(screen.getByRole('button', { name: '내보내기 보고 보기' }))
    expect(await screen.findByText(/따라가지 않는다/)).toBeTruthy()
    expect(screen.getByText('둘레 화면')).toBeTruthy()
    expect(screen.getByText('abaqus · 변환 파일은 쓰지 않았습니다')).toBeTruthy()
    expect(screen.queryByRole('table')).toBeNull()
  })

  it('보고의 꼴이 아니면 빈 표 대신 말한다', async () => {
    outputs.mockResolvedValue(files('a_export.json'))
    get.mockResolvedValue({ data: { format: 'x' } })
    show(JOB)
    fireEvent.click(screen.getByRole('button', { name: '내보내기 보고 보기' }))
    expect((await screen.findByRole('alert')).textContent).toContain('내보내기 보고의 꼴이 아닙니다')
  })
})

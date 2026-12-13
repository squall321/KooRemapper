// CAD 묶음 갈아 끼우기 확인 창 시험 — 이미 붙은 묶음이 있으면 붙이기 전에 묻고(서버가 옛 묶음 파일을 지운다는 글), 없으면 바로 보낸다(사용자 결정 12-04)
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReportCad, SessionFile } from '@/shared/api/types'

const attach = vi.fn()
vi.mock('@/shared/api/endpoints', () => ({
  attachReportCad: (...a: unknown[]) => attach(...a),
  attachReportRender: vi.fn(),
}))
const { ReportAttach } = await import('./ReportAttach')

afterEach(() => { cleanup(); attach.mockReset() })

const ZIP: SessionFile = { id: 7, filename: 'fe_cad.zip', kind: 'input', size_bytes: 10, sha256: 'x', created_at: '2026-12-04T00:00:00Z' } as SessionFile
const CAD = { key: 'abcdef0123456789', attached_at: '2026-12-01T00:00:00Z', files: [{ file: 'manifest.json' }, { file: 'a.glb' }] } as unknown as ReportCad

function setup(cad: ReportCad | null) {
  attach.mockResolvedValue({ already: false, replaced: cad ? cad.key : null, n_parts: 3, stored: 5, warnings: [] })
  render(<QueryClientProvider client={new QueryClient()}><ReportAttach reportId="R1" files={[ZIP]} cad={cad} /></QueryClientProvider>)
  fireEvent.click(screen.getByRole('button', { name: 'CAD 묶음 붙이기' }))
  const form = screen.getByRole('group', { name: 'CAD 묶음 붙이기' })
  fireEvent.change(within(form).getByLabelText('세션의 zip 파일'), { target: { value: '7' } })
  fireEvent.click(within(form).getByRole('button', { name: '붙이기' }))
}

describe('CAD 묶음 붙이기', () => {
  it('이미 붙은 묶음이 있으면 묻는다 — 옛 묶음 파일을 서버가 지운다는 글 · 취소하면 보내지 않는다 · 확인하면 보낸다', async () => {
    setup(CAD)
    const dialog = await screen.findByRole('dialog')
    expect(dialog.textContent).toContain('서버가 옛 묶음 파일(세션의 cad/R1/ 아래)을 지웁니다')
    expect(dialog.textContent).toContain('abcdef012345')
    expect(attach).not.toHaveBeenCalled()
    fireEvent.click(within(dialog).getByRole('button', { name: '취소' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(attach).not.toHaveBeenCalled()
    fireEvent.click(within(screen.getByRole('group', { name: 'CAD 묶음 붙이기' })).getByRole('button', { name: '붙이기' }))
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: '갈아 끼우기' }))
    await waitFor(() => expect(attach).toHaveBeenCalledTimes(1))
    expect(attach.mock.calls[0][0]).toBe('R1')
    expect((await screen.findByRole('status')).textContent).toContain('CAD 묶음을 갈아 끼웠습니다')
  })

  it('붙은 묶음이 없으면 묻지 않고 보낸다', async () => {
    setup(null)
    await waitFor(() => expect(attach).toHaveBeenCalledTimes(1))
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})

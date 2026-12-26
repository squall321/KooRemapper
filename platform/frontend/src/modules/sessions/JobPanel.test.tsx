// 세션의 작업 이력 한 줄 — 상태 · 언제 · 걸린 시간을 한 줄에, 종료 코드는 0 이 아닐 때만, 도는 작업은 「째」 로 말하는지
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { Job } from '@/shared/api/types'

const listSessionJobs = vi.fn()
vi.mock('@/shared/api/endpoints', async (orig) => ({ ...(await orig<object>()), listSessionJobs: (...a: unknown[]) => listSessionJobs(...a) }))
const { JobPanel } = await import('./JobPanel')

const at = (sec: number) => new Date(Date.now() - sec * 1000).toISOString()
const job = (id: string, over: Partial<Job>) => ({ id, operation: 'info', status: 'succeeded', exit_code: 0, created_at: at(300), started_at: at(300), finished_at: at(175), warnings: [], outputs: [], progress: null, error_summary: null, ...over }) as unknown as Job

async function show(items: Job[], readOnly = false) {
  listSessionJobs.mockResolvedValue({ items, total: items.length })
  render(<MemoryRouter><QueryClientProvider client={new QueryClient()}><JobPanel sessionId="S" readOnly={readOnly} /></QueryClientProvider></MemoryRouter>)
  return screen.findAllByRole('listitem')
}
afterEach(() => { cleanup(); listSessionJobs.mockReset() })

describe('작업 이력', () => {
  it('끝난 작업은 걸린 시간을, 실패한 작업만 종료 코드를 적는다', async () => {
    const [ok, bad] = await show([job('A', {}), job('B', { status: 'failed', exit_code: 1, started_at: at(10), finished_at: at(9.8) })])
    expect(ok.textContent).toContain('5분 전 · 2분 5초')
    expect(ok.textContent).not.toContain('종료 코드')
    expect(bad.textContent).toContain('1초 미만 · 종료 코드 1')
  })

  it('도는 작업은 지금까지의 시간을 말하고 취소는 주인에게만 보인다', async () => {
    const running = job('C', { status: 'running', exit_code: null, started_at: at(61), finished_at: null })
    const [mine] = await show([running])
    expect(mine.textContent).toMatch(/1분 \d초째/)
    expect(screen.getByRole('button', { name: '작업 취소' })).toBeTruthy()
    cleanup()
    await show([running], true)
    expect(screen.queryByRole('button', { name: '작업 취소' })).toBeNull()
  })
})

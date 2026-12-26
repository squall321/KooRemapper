// 덱의 작은 그림 — 한꺼번에 둘까지만 받고, 기다리는 사이 떠난 화면의 그림은 받지 않으며, 더는 그릴 수 없으면 옛 그림을 남기지 않는다
import { afterEach, expect, test, vi } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

const server = { ok: true }
vi.mock('@/shared/api/endpoints', async (orig) => ({ ...(await orig<object>()), deckThumbnail: async () => { if (!server.ok) throw new Error('422'); return new Blob(['x'], { type: 'image/png' }) } }))
vi.mock('./BlobImg', () => ({ BlobImg: () => <img alt="덱 그림" /> }))
const { DeckThumb, inTurn } = await import('./DeckThumb')
afterEach(cleanup)

test('다시 물은 그림이 거절되면 옛 그림을 지운다', async () => {
  const qc = new QueryClient()
  render(<QueryClientProvider client={qc}><DeckThumb sessionId="S1" fileId={1} /></QueryClientProvider>)
  await screen.findByAltText('덱 그림')
  server.ok = false
  await qc.invalidateQueries({ queryKey: ['session', 'S1'] })
  await waitFor(() => expect(screen.queryByAltText('덱 그림')).toBeNull())
})

test('둘씩만 받고 떠난 화면의 차례는 건너뛴다', async () => {
  const gone = new AbortController(), here = new AbortController().signal
  const open: (() => void)[] = [], asked: number[] = []
  const ask = (n: number, signal = here) => inTurn(signal, () => { asked.push(n); return new Promise<number>((done) => open.push(() => done(n))) })
  const all = [ask(1), ask(2), ask(3), ask(4, gone.signal), ask(5)]
  const failed = all[3].catch(() => 'left')
  await Promise.resolve()
  expect(asked).toEqual([1, 2])
  gone.abort()
  open.shift()!()
  expect(await all[0]).toBe(1)
  open.shift()!()
  await all[1]
  await expect.poll(() => asked).toEqual([1, 2, 3, 5])
  expect(await failed).toBe('left')
  open.splice(0).forEach((f) => f())
  expect(await Promise.all([all[2], all[4]])).toEqual([3, 5])
})

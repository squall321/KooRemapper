// 덱의 작은 그림 — 한꺼번에 둘까지만 받고, 기다리는 사이 떠난 화면의 그림은 받지 않는다
import { expect, test } from 'vitest'
import { inTurn } from './DeckThumb'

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

// 바뀐 것 목록 커서 셈(cursor.ts) 시험 — 첫 「지금」 · 커서 잇기 · 겹침 거르기(event · id · at) · 미룬 사건 · 쪽 넘김 · 오류 뒤 간격
import { describe, expect, it } from 'vitest'
import { AxiosError, AxiosHeaders, type AxiosResponse } from 'axios'
import type { ChangeEvent, ChangesPage } from './api'
import {
  ERROR_MS, FAR_FUTURE, HELD_MS, HIDDEN_MS, MAX_PAGES, MORE_MS, VISIBLE_MS, changeKey, newCursorState, pollChanges, type FetchChanges,
} from './cursor'

const KINDS = ['dynaforge.job.finished']
const ev = (id: string, at: string, event = 'dynaforge.job.finished'): ChangeEvent => ({ event, id, at, session_id: 's1' })
const page = (p: Partial<ChangesPage>): ChangesPage => ({
  events: [], next_cursor: null, truncated: false, held_back_since: null, held_back: null, ...p,
})

/** 부른 인자를 적고, 준비한 답을 차례로 내는 가짜 fetch */
function fake(...answers: Array<ChangesPage | Error>) {
  const calls: Array<Parameters<FetchChanges>[0]> = []
  const fn: FetchChanges = async (p) => {
    calls.push(p)
    const a = answers.shift()
    if (a === undefined) throw new Error('답을 더 준비하지 않았다')
    if (a instanceof Error) throw a
    return { page: a, serverDate: null }
  }
  return { fn, calls }
}
function httpError(status: number): AxiosError {
  const res = { status, statusText: '', data: {}, headers: {}, config: { headers: new AxiosHeaders() } } as AxiosResponse
  return new AxiosError(`status ${status}`, 'ERR_BAD_REQUEST', undefined, undefined, res)
}
const visible = () => false
const hiddenTab = () => true

describe('첫 부르기 — 「지금」 을 서버 시계로 잡는다', () => {
  it('사건 없이 먼 미래부터 하나만 묻고, 받은 Date 머리를 since 로 둔다', async () => {
    const st = newCursorState()
    const calls: Array<Parameters<FetchChanges>[0]> = []
    const fn: FetchChanges = async (p) => { calls.push(p); return { page: page({}), serverDate: new Date('2026-12-03T01:02:03Z') } }
    const got = await pollChanges(st, fn, KINDS, visible)
    expect(calls).toEqual([{ since: FAR_FUTURE, kinds: KINDS, limit: 1 }])
    expect(st.since).toBe('2026-12-03T01:02:03.000Z')
    expect(got).toEqual({ events: [], delay: VISIBLE_MS })
  })
  it('Date 머리가 없으면 브라우저 시계 · 다른 탭이면 느리게', async () => {
    const st = newCursorState()
    const { fn } = fake(page({}))
    const got = await pollChanges(st, fn, KINDS, hiddenTab, () => new Date('2026-01-01T00:00:00Z'))
    expect(st.since).toBe('2026-01-01T00:00:00.000Z')
    expect(got.delay).toBe(HIDDEN_MS)
  })
})

describe('이어 받기', () => {
  it('since 로 묻고, 받은 커서로 다음을 잇는다 — 사건이 없어 커서가 비면 앞 커서를 그대로 둔다', async () => {
    const st = { ...newCursorState(), since: '2026-12-03T00:00:00Z' }
    const { fn, calls } = fake(page({ events: [ev('j1', 't1')], next_cursor: 'c1' }), page({ events: [], next_cursor: null }))
    expect((await pollChanges(st, fn, KINDS, visible)).events.map((e) => e.id)).toEqual(['j1'])
    expect(calls[0]).toEqual({ cursor: null, since: '2026-12-03T00:00:00Z', kinds: KINDS })
    expect(st.cursor).toBe('c1')
    await pollChanges(st, fn, KINDS, visible)
    expect(calls[1].cursor).toBe('c1')
    expect(st.cursor).toBe('c1')
  })

  it('같은 사건(event · id · at)은 한 번만 — at 이나 event 가 다르면 다른 사건이다', async () => {
    const st = { ...newCursorState(), since: 'x' }
    const { fn } = fake(
      page({ events: [ev('j1', 't1'), ev('j1', 't1')], next_cursor: 'c1' }),
      page({ events: [ev('j1', 't1'), ev('j1', 't2'), ev('j1', 't1', 'dynaforge.report.ingested')], next_cursor: 'c2' }),
    )
    const a = await pollChanges(st, fn, KINDS, visible)
    expect(a.events.map(changeKey)).toEqual(['dynaforge.job.finished|j1|t1'])
    const b = await pollChanges(st, fn, KINDS, visible)
    expect(b.events.map(changeKey)).toEqual(['dynaforge.job.finished|j1|t2', 'dynaforge.report.ingested|j1|t1'])
  })

  it('truncated 면 같은 부르기에서 다음 쪽을 잇고, MAX_PAGES 를 다 써도 남으면 곧 다시 부른다', async () => {
    const st = { ...newCursorState(), since: 'x' }
    const pages = Array.from({ length: MAX_PAGES }, (_, i) => page({ events: [ev(`j${i}`, 't')], next_cursor: `c${i}`, truncated: true }))
    const { fn, calls } = fake(...pages)
    const got = await pollChanges(st, fn, KINDS, visible)
    expect(calls.length).toBe(MAX_PAGES)
    expect(calls.slice(1).map((c) => c.cursor)).toEqual(pages.slice(0, -1).map((p) => p.next_cursor))
    expect(got.events.length).toBe(MAX_PAGES)
    expect(got.delay).toBe(MORE_MS)
  })

  it('truncated 가 끝나면 거기서 멈추고 보통 간격', async () => {
    const st = { ...newCursorState(), since: 'x' }
    const { fn, calls } = fake(page({ events: [ev('a', 't')], next_cursor: 'c1', truncated: true }), page({ events: [ev('b', 't')], next_cursor: 'c2' }))
    const got = await pollChanges(st, fn, KINDS, visible)
    expect(calls.length).toBe(2)
    expect(got).toMatchObject({ delay: VISIBLE_MS })
    expect(st.cursor).toBe('c2')
  })
})

describe('미룬 사건(held_back)', () => {
  it('보는 동안이면 곧 다시 부른다(울타리가 풀리면 다음 호출에 온다)', async () => {
    const st = { ...newCursorState(), since: 'x' }
    const { fn } = fake(page({ held_back_since: '2026-12-03T00:00:00Z', held_back: '열린 트랜잭션' }))
    expect((await pollChanges(st, fn, KINDS, visible)).delay).toBe(HELD_MS)
  })
  it('다른 탭이면 서두르지 않는다', async () => {
    const st = { ...newCursorState(), since: 'x' }
    const { fn } = fake(page({ held_back_since: '2026-12-03T00:00:00Z' }))
    expect((await pollChanges(st, fn, KINDS, hiddenTab)).delay).toBe(HIDDEN_MS)
  })
  it('미룬 사건이 뒤에 오면 그때 한 번 알린다', async () => {
    const st = { ...newCursorState(), since: 'x' }
    const { fn } = fake(page({ events: [ev('a', 't1')], next_cursor: 'c1', held_back_since: 't0' }),
                        page({ events: [ev('a', 't1'), ev('late', 't0')], next_cursor: 'c2' }))
    await pollChanges(st, fn, KINDS, visible)
    expect((await pollChanges(st, fn, KINDS, visible)).events.map((e) => e.id)).toEqual(['late'])
  })
})

describe('오류', () => {
  it('400(커서를 못 읽는다)이면 커서 · since 를 비워 다시 잡는다 — 마지막으로 받은 때부터(그사이 사건이 빠지지 않게)', async () => {
    let t = 5_000
    const mono = () => t
    const st = { ...newCursorState(), since: 'x', cursor: 'c1' }
    const ok = fake(page({ events: [], next_cursor: 'c1' }))
    await pollChanges(st, ok.fn, KINDS, visible, undefined, mono)               // 5초에 받았다
    t = 9_000
    const bad = fake(httpError(400))
    const got = await pollChanges(st, bad.fn, KINDS, visible, undefined, mono)
    expect(got).toMatchObject({ events: [], delay: ERROR_MS })
    expect(got.error).toContain('400')
    expect(st).toMatchObject({ cursor: null, since: null, gapFromMs: 5_000 })
    t = 40_000                                                                  // 다시 잡을 때 서버 시각에서 35초 앞으로
    const calls: Array<Parameters<FetchChanges>[0]> = []
    const fn: FetchChanges = async (p) => { calls.push(p); return { page: page({}), serverDate: new Date('2026-12-03T01:00:00Z') } }
    await pollChanges(st, fn, KINDS, visible, undefined, mono)
    expect(st.since).toBe('2026-12-03T00:59:25.000Z')
  })
  it('첫 부르기가 실패하면 실패를 말하고, 나중에 잡아도 처음 시도한 때부터 받는다(그사이 끝난 사건이 빠지지 않게 — 검토 12-04)', async () => {
    let t = 1_000
    const mono = () => t
    const st = newCursorState()
    const first = await pollChanges(st, fake(new Error('Network Error')).fn, KINDS, visible, undefined, mono)
    expect(first).toMatchObject({ events: [], delay: ERROR_MS })
    expect(first.error).toContain('Network Error')
    expect(st.since).toBeNull()
    t = 31_000                                                                  // 30초 뒤 서버가 살아났다
    const fn: FetchChanges = async () => ({ page: page({}), serverDate: new Date('2026-12-03T01:00:30Z') })
    const got = await pollChanges(st, fn, KINDS, visible, undefined, mono)
    expect(got.error).toBeUndefined()
    expect(st.since).toBe('2026-12-03T01:00:00.000Z')                           // 서버 시각 − 30초(처음 시도한 때)
    expect(st.gapFromMs).toBeNull()
  })
  it('401 이면 멈춘다(간격 null)', async () => {
    const st = { ...newCursorState(), since: 'x' }
    const { fn } = fake(httpError(401))
    expect((await pollChanges(st, fn, KINDS, visible)).delay).toBeNull()
  })
  it('그 밖의 실패(서버 꺼짐 · 500)는 커서를 지키고 늦게 다시 · 까닭을 낸다', async () => {
    const st = { ...newCursorState(), since: 'x', cursor: 'c9' }
    const { fn } = fake(httpError(500), new Error('Network Error'))
    const a = await pollChanges(st, fn, KINDS, visible)
    expect(a.delay).toBe(ERROR_MS)
    expect(a.error).toContain('500')
    expect((await pollChanges(st, fn, KINDS, visible)).delay).toBe(ERROR_MS)
    expect(st).toMatchObject({ cursor: 'c9', since: 'x' })
  })
})

it('본 열쇠가 2000 을 넘으면 뒤의 1000 개만 남긴다(가장 최근 것은 여전히 거른다)', async () => {
  const st = { ...newCursorState(), since: 'x' }
  const many = Array.from({ length: 2001 }, (_, i) => ev(`j${i}`, 't'))
  const { fn } = fake(page({ events: many, next_cursor: 'c1' }), page({ events: [ev('j2000', 't'), ev('j0', 't')], next_cursor: 'c2' }))
  await pollChanges(st, fn, KINDS, visible)
  expect(st.seen.size).toBe(1000)
  expect((await pollChanges(st, fn, KINDS, visible)).events.map((e) => e.id)).toEqual(['j0'])
})

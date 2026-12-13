// 알림의 「내 세션」 가리기 시험 — 내 세션 목록이 잘렸으면(1000 개 넘음) 목록 밖 세션을 하나씩 물어 내 것은 알리고, 못 물은 것은 버리지 않는다(검토 12-04)
import { describe, expect, it, vi } from 'vitest'
import { resolveMine, type MineCache } from './mine'

const list = (truncated: boolean) => ({ items: [{ id: 's1', name: '첫 세션' }], truncated })

describe('resolveMine', () => {
  it('목록이 다 왔으면 목록 밖은 남의 것 — 묻지 않는다', async () => {
    const lookup = vi.fn()
    const got = await resolveMine(['s1', 's2'], list(false), lookup, new Map())
    expect([...got.names]).toEqual([['s1', '첫 세션']])
    expect(got.unknown.size).toBe(0)
    expect(lookup).not.toHaveBeenCalled()
  })

  it('목록이 잘렸으면 목록 밖을 하나씩 묻는다 — 내 것은 이름표에, 남의 것은 빼고, 못 물은 것은 「모름」(버리지 않는다) · 물은 것은 기억한다', async () => {
    const lookup = vi.fn(async (id: string) => (id === 'old' ? { name: '오래된 내 세션', mine: true } : id === 'peer' ? { name: '동료', mine: false } : null))
    const cache: MineCache = new Map()
    const got = await resolveMine(['s1', 'old', 'peer', 'gone', 'old'], list(true), lookup, cache)
    expect(got.names.get('old')).toBe('오래된 내 세션')
    expect(got.names.has('peer')).toBe(false)
    expect([...got.unknown]).toEqual(['gone'])
    expect(lookup.mock.calls.map((c) => c[0]).sort()).toEqual(['gone', 'old', 'peer'])
    await resolveMine(['old', 'peer', 'gone'], list(true), lookup, cache)
    expect(lookup.mock.calls.map((c) => c[0]).filter((x) => x !== 'gone').length).toBe(2)     // 내 것 · 남의 것은 다시 묻지 않는다
  })
})

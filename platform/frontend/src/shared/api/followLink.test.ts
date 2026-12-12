// 받기 숨은 틀(followLink)은 sandbox="allow-same-origin allow-downloads" 로 연다 — 스크립트는 못 돌고 같은 원천 실패 글은 읽고 받기는 된다(보안 검토 R6 · 사용자 결정 12-12)
import { afterEach, describe, expect, it } from 'vitest'
import { followLink } from './endpoints'

afterEach(() => { document.querySelectorAll('iframe').forEach((f) => f.remove()) })

describe('followLink', () => {
  it('숨은 틀을 sandbox(같은 원천 · 내려받기만 — 스크립트 없음)로 연다', () => {
    followLink({ path: '/dl/e2e-token' })
    const frames = document.querySelectorAll('iframe')
    expect(frames).toHaveLength(1)
    const f = frames[0]
    expect(f.getAttribute('sandbox')).toBe('allow-same-origin allow-downloads')
    expect(f.hidden).toBe(true)
    expect(f.getAttribute('src')).toMatch(/\/api\/v1\/dl\/e2e-token$/)
  })
})

// 받기 숨은 틀(followLink)은 sandbox="allow-same-origin allow-downloads" 로 연다 — 스크립트는 못 돌고 같은 원천 실패 글은 읽고 받기는 된다(보안 검토 R6 · 사용자 결정 12-12)
import { afterEach, describe, expect, it, vi } from 'vitest'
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

  it('sandbox 는 문서에 붙기 전에 건다 — 붙인 뒤에 걸면 첫 이동(주소)에 sandbox 가 안 걸려 틀 안 스크립트가 돈다', () => {
    // 브라우저는 틀이 문서에 붙어 주소로 이동할 때의 sandbox 값을 쓴다 — 붙인 뒤 바꾼 값은 다음 이동부터다(크로미움 · 파이어폭스 잼 — 콘솔 검토
    // 10차 T1). 그래서 붙는 그 순간의 값을 엿본다
    const attach = document.body.appendChild.bind(document.body)
    const atAttach: (string | null)[] = []
    vi.spyOn(document.body, 'appendChild').mockImplementation(<T extends Node>(node: T): T => {
      if (node instanceof HTMLIFrameElement) atAttach.push(node.getAttribute('sandbox'))
      return attach(node)
    })
    followLink({ path: '/dl/e2e-token' })
    expect(atAttach).toEqual(['allow-same-origin allow-downloads'])
  })
})

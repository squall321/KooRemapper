// 자동 파이프라인 제출 열쇠 시험 — 같은 입력이면 같은 열쇠(두 번 눌러도 한 번), 세션 · 프로파일 · 캠페인을 바꾸면 새 열쇠(검토 12-04 — 세션을 바꿔도 열쇠가 그대로였다)
import { describe, expect, it } from 'vitest'
import { act, renderHook } from '@testing-library/react'
import { useIdemKey } from './idem'

describe('useIdemKey', () => {
  it('같은 입력이면 다시 그려도 같은 열쇠 · 입력을 바꾸면 새 열쇠 · 「새 열쇠」 도 새 열쇠', () => {
    const { result, rerender } = renderHook(({ k }) => useIdemKey(k), { initialProps: { k: '["s1","fullangle_26",""]' } })
    const a = result.current[0]
    expect(a).toMatch(/^[0-9a-f]{64}$/)
    rerender({ k: '["s1","fullangle_26",""]' })
    expect(result.current[0]).toBe(a)                         // 두 번 눌러도 한 번
    rerender({ k: '["s2","fullangle_26",""]' })               // 세션을 바꿨다
    const b = result.current[0]
    expect(b).not.toBe(a)
    rerender({ k: '["s2","fullangle_26",""]' })
    expect(result.current[0]).toBe(b)
    act(() => result.current[1]())
    expect(result.current[0]).not.toBe(b)
  })
})

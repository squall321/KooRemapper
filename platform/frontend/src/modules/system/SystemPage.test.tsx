// 시스템 상태의 워커 칸이 멈춤 · 늦은 박동 · 옛 서버(칸 없음)를 가려 말하는지 시험한다
import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { WorkerBadge } from './SystemPage'

const base = { concurrency: 4, queued: 2, running: 0 }

describe('워커 칸', () => {
  it('돌면 「도는 중」 만 보인다', () => {
    const { container } = render(<WorkerBadge w={{ ...base, alive: true, beat_age_s: 0.8, note: null }} />)
    expect(container.textContent).toBe('도는 중')
  })
  it('멈췄으면 서버가 말한 까닭을 그대로 보인다', () => {
    render(<WorkerBadge w={{ ...base, alive: false, beat_age_s: 300, note: '워커가 멈췄습니다(OSError) — 대기 중인 잡이 돌지 않습니다.' }} />)
    expect(screen.getByText('멈춤')).toBeTruthy()
    expect(screen.getByText(/워커가 멈췄습니다\(OSError\)/)).toBeTruthy()
  })
  it('돌지만 박동이 1분 넘게 늦으면 그렇게 말하고, 칸이 없는 옛 서버에서는 탓하지 않는다', () => {
    const { container, rerender } = render(<WorkerBadge w={{ ...base, alive: true, beat_age_s: 90, note: null }} />)
    expect(container.textContent).toContain('90초째 응답이 없습니다.')
    rerender(<WorkerBadge w={base} />)
    expect(container.textContent).toBe('도는 중')
  })
})

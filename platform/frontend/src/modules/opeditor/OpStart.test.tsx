// 오퍼레이션을 고르기 전의 자리 — 덱이 짚은 일을 고칠 것부터 권하는지, 찾기 · 분류로 목록이 바뀌는지, 고르면 그 이름을 넘기는지
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { OperationSummary } from '@/shared/api/types'

const deckOverview = vi.fn()
vi.mock('@/shared/api/endpoints', () => ({ deckOverview: (...a: unknown[]) => deckOverview(...a) }))
const { OpStart } = await import('./OpStart')

const op = (name: string, category: string, summary = name) => ({ name, category, summary }) as unknown as OperationSummary
const OPS = [op('explicit', 'solver'), op('load', 'solver'), op('matdb', 'material'), op('database', 'solver'), op('bend', 'deform', 'Bend a mesh')]
const finding = (level: string, title: string, name: string | null) => ({ level, title, op: name, code: title, detail: '', pids: [] })

function show(over: object | null, deckId?: number) {
  deckOverview.mockResolvedValue(over)
  const onPick = vi.fn()
  render(<QueryClientProvider client={new QueryClient()}><OpStart sessionId="S" deckId={deckId} ops={OPS} onPick={onPick} /></QueryClientProvider>)
  return onPick
}
const names = (el: HTMLElement) => within(el).getAllByRole('button').map((b) => b.querySelector('code')?.textContent)

afterEach(() => { cleanup(); deckOverview.mockReset() })

describe('오퍼레이션 고르기 전', () => {
  it('고칠 것 → 빠진 설정 → 참고 차례로 권하고, 같은 일은 한 번만 말한다', async () => {
    const onPick = show({
      findings: [finding('info', '모두 탄성 재질입니다', 'matdb'), finding('warn', '결과 그림이 2장뿐입니다', 'database'), finding('info', '결과 그림이 많습니다', 'database'), finding('warn', '모르는 일', 'no-such-op'), finding('warn', '일이 없는 소견', null)],
      ready: [{ key: 'motion', state: 'missing', text: '움직이게 하는 것이 없습니다', op: 'load' }, { key: 'end', state: 'ok', text: '종료 시간 1 ms', op: null }],
    }, 3)
    const box = await screen.findByRole('region', { name: '이 덱에 권하는 일' })
    expect(names(box)).toEqual(['database', 'load', 'matdb'])
    expect(within(box).getByText('결과 그림이 2장뿐입니다')).toBeTruthy()
    expect(deckOverview).toHaveBeenCalledWith('S', 3)
    fireEvent.click(within(box).getAllByRole('button')[1])
    expect(onPick).toHaveBeenCalledWith('load')
  })

  it('찾기는 이름과 하는 일을 함께 보고, 분류를 고르면 그 묶음만 보인다', () => {
    show(null)
    expect(deckOverview).not.toHaveBeenCalled()
    expect(screen.queryByRole('region', { name: '이 덱에 권하는 일' })).toBeNull()
    const list = () => names(screen.getByRole('region', { name: '오퍼레이션 찾기' }).querySelector('ul')!)
    fireEvent.click(within(screen.getByRole('group', { name: '분류' })).getByRole('button', { name: /재료|재질|material/ }))
    expect(list()).toEqual(['matdb'])
    fireEvent.change(screen.getByRole('searchbox', { name: '오퍼레이션 찾기' }), { target: { value: 'BEND' } })
    expect(list()).toEqual(['bend'])
    fireEvent.change(screen.getByRole('searchbox', { name: '오퍼레이션 찾기' }), { target: { value: '없는 일' } })
    expect(screen.getByText(/걸리는 오퍼레이션이 없습니다/)).toBeTruthy()
  })
})

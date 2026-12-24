// 새 세션 — 부품 앱에서 고쳐 온 덱이면 원본 세션과 앱을 적어 보낸다(원본 화면의 「돌려받은 덱 올리기」 로 들어오면 원본이 채워진다)
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

const { create, get, list } = vi.hoisted(() => ({ create: vi.fn(), get: vi.fn(), list: vi.fn() }))
vi.mock('@/shared/api/endpoints', () => ({
  createSession: (...a: unknown[]) => create(...a), getSession: (...a: unknown[]) => get(...a), listSessions: (...a: unknown[]) => list(...a),
}))
vi.mock('@/shared/auth/AuthContext', () => ({ useAuth: () => ({ user: { department: 'CAE' } }) }))
import { SessionsPage } from './SessionsPage'

afterEach(() => { cleanup(); vi.clearAllMocks() })
const open = (url: string) => {
  list.mockResolvedValue({ items: [], total: 0 })
  create.mockResolvedValue({ id: 'NEW' })
  render(<MemoryRouter initialEntries={[url]}><QueryClientProvider client={new QueryClient()}><SessionsPage /></QueryClientProvider></MemoryRouter>)
}

describe('새 세션', () => {
  it('원본에서 들어오면 원본이 채워지고, 앱을 적어야 만들 수 있다 — 공개 범위는 고르지 않으면 서버가 원본에 맞춘다', async () => {
    get.mockResolvedValue({ id: 'SRC', name: '폰 낙하', visibility: 'private', files: [] })
    open('/sessions?new=1&source=SRC')
    await screen.findByText('폰 낙하')
    const make = screen.getByRole('button', { name: '만들기' })
    expect(make).toHaveProperty('disabled', true)
    expect(screen.getByLabelText('공개 범위')).toHaveProperty('value', 'private')
    fireEvent.change(screen.getByLabelText('고친 앱'), { target: { value: 'BatteryForge' } })
    fireEvent.change(screen.getByLabelText('판(선택)'), { target: { value: 'v2' } })
    fireEvent.click(make)
    await waitFor(() => expect(create).toHaveBeenCalledWith('폰 낙하 — BatteryForge 결과', undefined, undefined,
      { session_id: 'SRC', app: 'BatteryForge', revision: 'v2', actor: 'person' }))
  })

  it('팀 공개 원본도 넓혀 보이지 않고, 사람이 고른 범위는 그대로 보낸다 — 원본을 읽기 전에는 만들 수 없다', async () => {
    let done: (v: unknown) => void = () => {}
    get.mockReturnValue(new Promise((ok) => { done = ok }))
    open('/sessions?new=1&source=SRC')
    fireEvent.change(await screen.findByLabelText('고친 앱'), { target: { value: 'A' } })
    const make = screen.getByRole('button', { name: '만들기' })
    expect(make).toHaveProperty('disabled', true)
    done({ id: 'SRC', name: '폰', visibility: 'team', files: [] })
    await screen.findByText('폰')
    const vis = screen.getByLabelText('공개 범위')
    expect(vis).toHaveProperty('value', 'team')
    fireEvent.change(vis, { target: { value: 'company' } })
    fireEvent.click(make)
    await waitFor(() => expect(create).toHaveBeenCalledWith('폰 — A 결과', undefined, 'company', { session_id: 'SRC', app: 'A', actor: 'person' }))
  })

  it('보통 세션은 출처를 적지 않는다', async () => {
    open('/sessions?new=1')
    fireEvent.change(screen.getByLabelText('세션 이름'), { target: { value: '새 폰' } })
    fireEvent.click(screen.getByRole('button', { name: '만들기' }))
    await waitFor(() => expect(create).toHaveBeenCalledWith('새 폰', undefined, 'department', undefined))
  })
})

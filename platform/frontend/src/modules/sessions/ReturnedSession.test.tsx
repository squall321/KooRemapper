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
  it('원본에서 들어오면 원본이 채워지고, 앱을 적어야 만들 수 있다 — 비공개 원본이면 비공개로 시작한다', async () => {
    get.mockResolvedValue({ id: 'SRC', name: '폰 낙하', visibility: 'private', files: [] })
    open('/sessions?new=1&source=SRC')
    await screen.findByText('폰 낙하')
    const make = screen.getByRole('button', { name: '만들기' })
    expect(make).toHaveProperty('disabled', true)
    fireEvent.change(screen.getByLabelText('고친 앱'), { target: { value: 'BatteryForge' } })
    fireEvent.change(screen.getByLabelText('판(선택)'), { target: { value: 'v2' } })
    fireEvent.click(make)
    await waitFor(() => expect(create).toHaveBeenCalledWith('폰 낙하 — BatteryForge 결과', undefined, 'private',
      { session_id: 'SRC', app: 'BatteryForge', revision: 'v2', actor: 'person' }))
  })

  it('보통 세션은 출처를 적지 않는다', async () => {
    open('/sessions?new=1')
    fireEvent.change(screen.getByLabelText('세션 이름'), { target: { value: '새 폰' } })
    fireEvent.click(screen.getByRole('button', { name: '만들기' }))
    await waitFor(() => expect(create).toHaveBeenCalledWith('새 폰', undefined, 'department', undefined))
  })
})

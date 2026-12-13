// 종 단추 시험 — 바뀐 것 목록을 받아 오지 못하면 「아직 없음」 이 아니라 실패를 말한다(검토 12-04)
import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { Bell } from './Bell'
import { NotifyContext } from './NotifyProvider'

afterEach(cleanup)

function show(failing: { since: string; message: string } | null) {
  const value = {
    notes: [], unread: 0, markAllRead: () => {}, markRead: () => {}, onlyMine: true, setOnlyMine: () => {}, browserOn: false,
    setBrowserOn: async () => {}, browserSupport: 'no' as const, failing,
  }
  render(<NotifyContext.Provider value={value}><Bell /></NotifyContext.Provider>)
  fireEvent.click(screen.getByRole('button', { name: /알림/ }))
}

describe('종 단추', () => {
  it('받아 오지 못하면 실패와 까닭을 말하고 단추 이름에도 싣는다', () => {
    show({ since: '2026-12-04T01:00:00Z', message: '서버에 닿지 못했습니다 — Network Error' })
    expect(screen.getByRole('alert').textContent).toContain('알림을 받아 오지 못하고 있습니다')
    expect(screen.getByRole('alert').textContent).toContain('Network Error')
    expect(screen.getByRole('button', { name: /받아 오지 못하고 있음/ })).toBeTruthy()
    expect(screen.queryByText(/여기에 쌓입니다/)).toBeNull()
  })
  it('받고 있으면 빈 목록 안내 그대로', () => {
    show(null)
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.getByText(/이 화면을 연 뒤 끝난 작업/)).toBeTruthy()
  })
})

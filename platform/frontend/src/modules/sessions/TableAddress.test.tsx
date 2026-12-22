// 표 주소 시험 — 표가 있는 파일 이름 · 절대 주소 · Excel 로그인을 받지 않는 주소(http · 허브)에서는 그렇다고 말함 · 쓰기까지 되는 토큰이라는 글
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { TableAddress, hasTables, loginBlock } from './TableAddress'

afterEach(cleanup)

describe('표 주소', () => {
  it('덱과 내보내기 보고에만 보인다', () => {
    expect(['a.k', 'sub/B.KEY', 'x.dyn', 'y.inc', 'z.dynain', 'a_ansys_export.json'].every(hasTables)).toBe(true)
    expect(['a.json', 'a.inp', 'a.cdb', 'a.kk', 'k', 'a.k.zip'].some(hasTables)).toBe(false)
  })

  it('로그인을 받는 주소는 허브를 거치지 않은 https 뿐이다', () => {
    expect(loginBlock('https://h:8443/api/v1/x/', '/')).toBeNull()
    expect(loginBlock('http://h/api/v1/x/', '/')).toContain('http 주소')
    expect(loginBlock('https://portal/apps/kooremapper/api/v1/x/', '/apps/kooremapper/')).toContain('허브')
  })

  it('절대 주소를 복사하고, 토큰이 쓰기까지 됨을 말한다', async () => {
    const write = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText: write } })
    render(<MemoryRouter><TableAddress sessionId="S1" fileId={9} /></MemoryRouter>)
    const address = `${window.location.origin}/api/v1/sessions/S1/files/9/odata/`
    expect((screen.getByLabelText('표 주소') as HTMLInputElement).value).toBe(address)
    fireEvent.click(screen.getByRole('button', { name: '복사' }))
    expect(write).toHaveBeenCalledWith(address)
    await waitFor(() => expect(screen.getByRole('button', { name: '복사됨' })).toBeTruthy())
    expect(document.body.textContent).toContain('쓰기까지 되는 토큰')
    vi.unstubAllGlobals()
  })
})

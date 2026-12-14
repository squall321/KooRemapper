// BlobImg 시험 — 그림이 그려지거나(onLoad) 그리지 못하면(onError) blob 주소를 바로 거두고, 다시 붙으면 같은 Blob 에서 주소를 새로 짓는다(거둔 주소를 다시 쓰지 않는다 · 사용자 결정 12-13 Q-a · 콘솔 검토 11차 D1)
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { BlobImg } from './BlobImg'

// jsdom 에는 blob 주소가 없다 — 지은 주소 · 거둔 주소를 적는 가짜(URL 의 정적 함수 둘만 바꿔 끼운다)
let made: string[] = []
let revoked: string[] = []
const real = { create: URL.createObjectURL, revoke: URL.revokeObjectURL }
beforeEach(() => {
  made = []
  revoked = []
  URL.createObjectURL = () => { const u = `blob:e2e/${made.length + 1}`; made.push(u); return u }
  URL.revokeObjectURL = (u: string) => { revoked.push(u) }
})
afterEach(() => { cleanup(); URL.createObjectURL = real.create; URL.revokeObjectURL = real.revoke })

const svg = () => new Blob(['<svg xmlns="http://www.w3.org/2000/svg"/>'], { type: 'image/svg+xml' })

describe('BlobImg', () => {
  it('그려지면(onLoad) 주소를 바로 거둔다 — 그 뒤 새 탭에 열면 없는 주소다', () => {
    render(<BlobImg blob={svg()} alt="그림" />)
    const img = screen.getByRole('img', { name: '그림' })
    expect(img.getAttribute('src')).toBe('blob:e2e/1')
    expect(revoked).toEqual([])
    fireEvent.load(img)
    expect(revoked).toEqual(['blob:e2e/1'])
  })

  it('그리지 못해도(onError) 주소를 바로 거둔다 — 살아 있으면 새 탭에서 콘솔 원천의 문서로 열린다(콘솔 검토 11차 D1)', () => {
    render(<BlobImg blob={new Blob(['<html xmlns="http://www.w3.org/1999/xhtml"/>'], { type: 'image/svg+xml' })} alt="그림" />)
    fireEvent.error(screen.getByRole('img', { name: '그림' }))
    expect(revoked).toEqual(['blob:e2e/1'])
  })

  it('다시 붙으면 같은 Blob 에서 주소를 새로 짓는다 — 거둔 주소를 다시 쓰지 않는다', () => {
    const blob = svg()
    const first = render(<BlobImg blob={blob} alt="그림" />)
    fireEvent.load(screen.getByRole('img', { name: '그림' }))
    first.unmount()
    render(<BlobImg blob={blob} alt="그림" />)
    const again = screen.getByRole('img', { name: '그림' }).getAttribute('src')
    expect(again).not.toBe('blob:e2e/1')
    expect(revoked).not.toContain(again)
  })

  it('Blob 이 바뀌면 새 주소로 다시 그리고 옛 주소는 거둔다', () => {
    const view = render(<BlobImg blob={svg()} alt="그림" />)
    view.rerender(<BlobImg blob={svg()} alt="그림" />)
    expect(screen.getByRole('img', { name: '그림' }).getAttribute('src')).toBe(made[made.length - 1])
    expect(revoked).toContain('blob:e2e/1')
  })
})

// 물리량 글(quantity.ts) — 단위 고르기 · 유효 숫자 · 지난 시간이 서버의 글과 같은 규칙인지 본다
import { describe, expect, it } from 'vitest'
import { fmtAgo, fmtCount, fmtMass, fmtSeconds, fmtSize, sig } from './quantity'

describe('물리량 글', () => {
  it('크기에 맞는 단위와 유효 숫자 셋', () => {
    expect([fmtMass(182.44), fmtMass(1820), fmtMass(0.0123), fmtMass(4e-7)]).toEqual(['182 g', '1.82 kg', '12.3 mg', '0.400 µg'])
    expect([fmtSeconds(4.12e-8), fmtSeconds(0.002), fmtSeconds(1.5)]).toEqual(['41.2 ns', '2.00 ms', '1.50 s'])
    expect([sig(12345), sig(0), sig(-0.0123)]).toEqual(['12,345', '0', '-0.0123'])
  })
  it('경계의 값은 위 단위로 올린다 — 999.6 mg 이 「1,000 mg」 이 되지 않게', () => {
    expect(fmtMass(0.9997)).toBe('1.00 g')
  })
  it('없는 값은 줄표 — 0 으로 지어내지 않는다', () => {
    expect([fmtMass(null), fmtSeconds(undefined), fmtCount(null), fmtSize(null), sig(NaN), fmtAgo(null), fmtAgo('엉뚱한 글')]).toEqual(Array(7).fill('—'))
  })
  it('크기와 수', () => {
    expect(fmtSize([72, 152.4, 8.1])).toBe('72.0 × 152 × 8.10 mm')
    expect(fmtCount(1234567.4)).toBe('1,234,567')
  })
  it('지난 시간', () => {
    const now = new Date('2026-12-26T12:00:00+09:00').getTime()
    const at = (min: number) => fmtAgo(new Date(now - min * 60_000).toISOString(), now)
    expect([at(0), at(3), at(125), at(60 * 30), at(60 * 24 * 3)]).toEqual(['방금', '3분 전', '2시간 전', '어제', '3일 전'])
    expect(fmtAgo('2026-12-01T00:00:00+09:00', now)).toMatch(/^1[12]월/)
    expect(fmtAgo('2025-06-01T00:00:00+09:00', now)).toContain('2025')
  })
})

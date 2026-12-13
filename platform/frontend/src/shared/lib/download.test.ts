// 내려받기 단추의 몸 시험 — 누를 때만 주소를 짓고 받기를 시작한 뒤 바로 거두며 문서에 링크를 남기지 않는다 · 받을 SVG 파일 이름(사용자 결정 12-13 Q2 · Q3)
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { downloadBlob, svgFileName } from './download'

// jsdom 에는 blob 주소가 없다 — URL 의 정적 함수 둘만 바꿔 끼워 지은 주소 · 거둔 주소를 적는다. 링크 누르기는 이동 대신 그때의 모습을 적는다
let log: string[] = []
const real = { create: URL.createObjectURL, revoke: URL.revokeObjectURL }
beforeEach(() => {
  log = []
  URL.createObjectURL = (b: Blob | MediaSource) => { log.push(`지음 ${(b as Blob).type}`); return 'blob:e2e/1' }
  URL.revokeObjectURL = (u: string) => { log.push(`거둠 ${u}`) }
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    log.push(`누름 ${this.getAttribute('href')} ${this.download} 붙음=${this.isConnected}`)
  })
})
afterEach(() => { vi.restoreAllMocks(); URL.createObjectURL = real.create; URL.revokeObjectURL = real.revoke })

describe('downloadBlob', () => {
  it('누를 때 주소를 짓고 · 문서에 붙이지 않은 링크로 받기를 시작한 뒤 · 그 자리에서 거둔다(살아 있는 주소 · 새 탭으로 열 링크가 남지 않는다)', () => {
    downloadBlob(new Blob(['<svg/>'], { type: 'application/octet-stream' }), '단면_a_z_2.5.svg')
    expect(log).toEqual(['지음 application/octet-stream', '누름 blob:e2e/1 단면_a_z_2.5.svg 붙음=false', '거둠 blob:e2e/1'])
    expect(document.querySelector('a')).toBeNull()
  })
})

describe('svgFileName — 받을 SVG 이름(사람이 알아볼 이름)', () => {
  it('조각을 _ 로 잇고 .svg — 빈칸 · 파일 이름에 못 쓰는 글자는 _ 로, 빈 조각은 뺀다', () => {
    expect(svgFileName(['E2E 캠페인 ab12', '구면위험도', 'peak_stress', ''])).toBe('E2E_캠페인_ab12_구면위험도_peak_stress.svg')
    expect(svgFileName(['a/b:c*?"<>|d', '부분충격자리', 'max_ratio', null])).toBe('a_b_c_d_부분충격자리_max_ratio.svg')
    expect(svgFileName([' .숨김. ', '구면위험도', undefined])).toBe('숨김_구면위험도.svg')
  })
})

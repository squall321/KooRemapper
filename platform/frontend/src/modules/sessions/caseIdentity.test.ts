// 방향 지도의 자리를 말로 바꾼 것 — 서버(tests/test_report_headline.py)와 같은 표본을 쓴다
import { describe, expect, it } from 'vitest'
import { identityWay, wayOf } from './caseIdentity'

describe('떨어진 쪽', () => {
  it.each([
    [0, 0, '뒷면(덱 -Z)'], [-180, 0, '앞면(덱 +Z)'], [90, 0, '오른쪽(덱 -X)'], [-90, 0, '왼쪽(덱 +X)'], [0, 90, '위쪽(덱 -Y)'], [0, -90, '아래쪽(덱 +Y)'],
    [45, 0, '뒷면 · 오른쪽 모서리(덱 -X-Z)'], [135, 0, '앞면 · 오른쪽 모서리(덱 -X+Z)'], [0, 45, '뒷면 · 위쪽 모서리(덱 -Y-Z)'],
    [45, 45, '뒷면 · 오른쪽 · 위쪽 꼭짓점(덱 -X-Y-Z)'], [-135, -45, '앞면 · 왼쪽 · 아래쪽 꼭짓점(덱 +X+Y+Z)'], [0, -78, '아래쪽 근처(덱 +Y)'],
  ])('경도 %d° · 위도 %d° 는 %s', (lon, lat, way) => expect(wayOf(lon, lat)).toBe(way))

  it('각도가 없는 케이스는 말하지 않는다', () => {
    expect(identityWay({ angle: { name: 'F1_Back', lon: 0, lat: 0 } })).toBe('뒷면(덱 -Z)')
    expect(identityWay({ face: 'F1', pos_id: 'P3' })).toBeNull()
    expect(identityWay(null)).toBeNull()
  })
})

// 판정 한 문장 — 넘은 것 · 모두 지킨 것 · 재지 못한 기준이 남은 것 · 기준이 없는 것
import { expect, test } from 'vitest'
import type { AutoMetric } from './api'
import { verdictLine } from './verdict'

const row = (label: string, value: number, limit: number | null): AutoMetric => ({
  name: label, label, unit: 'MPa', value, limit, limit_source: null, verdict: limit === null ? 'unknown' : value >= limit ? 'fail' : 'pass',
})

test('넘은 기준이 있으면 몇 개인지와 가장 많이 넘은 것을 말한다', () => {
  expect(verdictLine('fail', [row('파트 1', 90, 100), row('파트 2', 300, 200), row('파트 3', 110, 100), row('최대 g', 5, null)]))
    .toBe('잰 기준 3개 가운데 2개를 넘었습니다. 가장 많이 넘은 것은 파트 2 300 MPa(기준 200의 150%)입니다.')
})

test('모두 지켰으면 가장 많이 찬 것을 말하고, 재지 못한 기준이 있으면 통과라 하지 않는다', () => {
  const rows = [row('파트 1', 90, 100), row('파트 2', 100, 200)]
  expect(verdictLine('pass', rows)).toBe('잰 기준 2개를 모두 지켰습니다. 가장 많이 찬 것은 파트 1 90.0 MPa(기준 100의 90.0%)입니다.')
  expect(verdictLine('unknown', rows)).toContain('넘지 않았지만 재지 못한 기준이 있습니다')
})

test('기준과 견준 것이 없으면 그렇게 말한다', () => {
  expect(verdictLine('unknown', [row('최대 g', 5, null)])).toBe('기준과 견준 수치가 없습니다.')
})

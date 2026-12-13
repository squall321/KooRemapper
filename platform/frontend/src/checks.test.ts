// 예전 성질 시험(*.check.ts — tsc 로 옮겨 node 로 돌리던 것)을 vitest 에서도 돌린다. 파일은 그대로 두고(node 조리법도 그대로) 불러 들이기만 한다
import { describe, expect, it, vi } from 'vitest'

// 성질 시험은 불러 들일 때 돈다 — 줄마다 「OK」/「FAIL」 을 찍고, 실패가 있으면 던지거나 exit(1) 한다. 찍은 줄은 모아 두고 실패한 줄만 보인다.
async function runCheck(load: () => Promise<unknown>) {
  const lines: string[] = []
  vi.spyOn(console, 'log').mockImplementation((...a: unknown[]) => { lines.push(a.map(String).join(' ')) })
  let thrown: unknown = null
  try { await load() } catch (e) { thrown = e }
  const failed = lines.filter((l) => l.startsWith('FAIL'))
  expect({ failed, thrown: thrown ? String(thrown) : null }).toEqual({ failed: [], thrown: null })
  expect(lines.filter((l) => l.startsWith('OK')).length).toBeGreaterThan(0)
}

describe('성질 시험(*.check.ts)', () => {
  it('twMerge — 작은 tailwind-merge', () => runCheck(() => import('./shared/lib/twMerge.check')))
  it('meshView — K파일 3D 뷰어 셈', () => runCheck(() => import('./modules/sessions/meshView.check')))
  it('sphereRisk — 구면 위험도 맵 셈', () => runCheck(() => import('./modules/sessions/sphereRisk.check')))
  it('cadView — CAD 형상 뷰어 셈', () => runCheck(() => import('./modules/sessions/cadView.check')))
})

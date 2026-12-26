// 길잡이의 단계마다 콘솔 화면이 있는지 — guide.json 에 도구를 더하고 표를 잊으면 「아직 콘솔 화면에 잇지 않았습니다」 가 그대로 보인다
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { STEP_MAP } from './steps'

const guide = JSON.parse(readFileSync('../mcp_server/guide.json', 'utf-8')) as { workflows: { key: string; steps: string[]; writes?: string[] }[] }

describe('길잡이', () => {
  it('업무의 차례와 쓰기에 나오는 도구는 모두 갈 화면이 있다', () => {
    const used = guide.workflows.flatMap((w) => [...w.steps, ...(w.writes ?? [])])
    expect(used.length).toBeGreaterThan(20)
    expect([...new Set(used)].filter((t) => !STEP_MAP[t])).toEqual([])
  })
})

// 길잡이 표 REST(GET /system/guide — MCP get_guide 와 같은 guide.json)
import { api, unwrap } from '@/shared/api/client'

export interface GuideWorkflow {
  key: string
  title: string
  purpose: string
  /** MCP 도구 이름 차례 — 콘솔에서는 steps.ts 가 화면으로 옮긴다 */
  steps: string[]
  entry_tool: string
  writes: string[]
  note?: string
}
export interface Guide { app: string; entry: string; workflows: GuideWorkflow[] }

export async function getGuide(): Promise<Guide> {
  const { data } = await api.get('/system/guide')
  return unwrap<Guide>(data)
}

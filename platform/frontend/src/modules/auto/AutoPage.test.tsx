// 자동 파이프라인 — 앞 세션의 거절이 다른 세션을 고른 뒤에 남지 않고, 확인의 실패를 제출의 실패라 하지 않는다
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AxiosError, AxiosHeaders } from 'axios'

const fail = (status: number, data: unknown) => new AxiosError('x', 'E', undefined, undefined, { status, statusText: '', headers: {}, config: { headers: new AxiosHeaders() }, data } as never)
const server = { up: true }
const session = (id: string) => ({ id, name: `세션 ${id}`, task_key: 'T', dev_rev: 'R0', files: [{ id: 1, filename: `${id}.k`, kind: 'input', meta: { elements: 5 } }], main_deck: { file_id: 1, filename: `${id}.k` } })
vi.mock('@/shared/api/endpoints', async (orig) => ({ ...(await orig<object>()), getSession: async (id: string) => session(id), deckOverview: async (id: string) => ({ headline: `${id} 의 요지` }),
  deckThumbnail: async () => { throw new Error('x') } }))
vi.mock('./api', async (orig) => ({ ...(await orig<object>()),
  autoProfiles: async () => ({ app_version: '1', service_identity: true, profiles: [{ id: 'drop_26', title: '26 방향', inputs: [], cost: { cores: 100, minutes: null, cluster: null }, sync: false, criteria_source: '', outputs: [] }] }),
  autoRuns: async () => ({ items: [], total: 0 }),
  autoCheck: async () => { if (!server.up) throw fail(503, { detail: '서버가 잠시 답하지 않습니다' }); return { ready: true, missing: [], inputs: [] } },
  autoSubmit: async () => { throw fail(409, { data: { error: 'not_ready', detail: '입력이 갖춰지지 않았습니다', missing: [{ kind: 'revision', why: '이 세션의 개발 단계가 비었습니다' }] } }) } }))
vi.mock('@/modules/campaigns/CampaignChoices', () => ({ useCampaignOptions: () => ({ options: [], controls: null }) }))
vi.mock('@/modules/sessions/SessionPicker', () => ({ SessionPicker: ({ onChange }: { onChange: (v: string) => void }) => <button onClick={() => onChange('BBB')}>세션 B 고르기</button> }))
const { AutoPage } = await import('./AutoPage')

beforeEach(() => { server.up = true })
afterEach(cleanup)

async function openAndCheck() {
  render(<MemoryRouter initialEntries={['/auto?session=AAA']}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AutoPage /></QueryClientProvider></MemoryRouter>)
  await screen.findByText('세션 AAA')
  await screen.findByText('26 방향')
  const check = () => screen.getByRole('button', { name: /④ 확인/ }) as HTMLButtonElement
  await waitFor(() => expect(check().disabled).toBe(false))
  fireEvent.click(check())
}

it('다른 세션을 고르면 앞 세션의 거절과 빠진 것을 지운다', async () => {
  await openAndCheck()
  await screen.findByText('낼 수 있습니다')
  fireEvent.click(screen.getByRole('button', { name: /⑤ 제출/ }))
  await screen.findByText(/제출하지 못했습니다/)
  expect(screen.getByText(/이 세션의 개발 단계가 비었습니다/)).toBeTruthy()
  fireEvent.click(screen.getByText('세션 B 고르기'))
  await screen.findByText('세션 BBB')
  await waitFor(() => expect(screen.queryByText(/제출하지 못했습니다/)).toBeNull())
  expect(screen.queryByText(/개발 단계가 비었습니다/)).toBeNull()
})

it('확인이 실패하면 확인하지 못했다고 한다', async () => {
  server.up = false
  await openAndCheck()
  const said = await screen.findByRole('alert')
  expect(said.textContent).toContain('확인하지 못했습니다')
  expect(screen.queryByText(/제출하지 못했습니다/)).toBeNull()
})

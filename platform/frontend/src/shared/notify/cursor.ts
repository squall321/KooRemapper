// 바뀐 것 목록(GET /changes) 이어 받기 한 번의 셈 — 첫 「지금」 · 커서 · 겹침 거르기(event · id · at) · 미룬 사건 · 오류 뒤 간격. NotifyProvider 가 쓰고 단위 시험이 잰다
import axios from 'axios'
import type { ChangeEvent, ChangesPage } from './api'

export const VISIBLE_MS = 10_000   // 보는 동안
export const HIDDEN_MS = 60_000    // 다른 탭에 있는 동안
export const HELD_MS = 4_000       // 울타리에 걸려 미룬 사건이 있으면 곧 다시
export const ERROR_MS = 30_000
export const MAX_PAGES = 5         // 한 번에 이어 받는 쪽(truncated 면 다음 쪽)
export const MORE_MS = 500         // 쪽을 다 받고도 더 있으면 곧 이어 받는다
const SEEN_MAX = 2000              // 본 사건 열쇠가 이만큼 넘으면 뒤의 SEEN_KEEP 개만 남긴다
const SEEN_KEEP = 1000
// 첫 부르기 — 사건 없이 서버의 Date 머리만 받는다(먼 미래부터 묻는다)
export const FAR_FUTURE = '2999-01-01T00:00:00Z'

export interface CursorState {
  cursor: string | null
  since: string | null
  seen: Set<string>
}
export type FetchChanges = (p: { cursor?: string | null; since?: string | null; kinds?: string[]; limit?: number }) =>
  Promise<{ page: ChangesPage; serverDate: Date | null }>

export const newCursorState = (): CursorState => ({ cursor: null, since: null, seen: new Set() })

/** 사건 하나의 열쇠 — 같은 사건이 두 쪽에 걸쳐 다시 와도 한 번만 알린다 */
export const changeKey = (e: ChangeEvent) => `${e.event}|${e.id}|${e.at}`

/**
 * 한 번 이어 받기 — 새 사건(본 것 뺌)과 다음 부르기까지의 간격(ms). 간격이 null 이면 멈춘다(401 — 로그인이 끝났다).
 * st 를 고친다(커서 · 첫 시각 · 본 열쇠). hidden 은 그때그때 묻는다(다른 탭인가).
 */
export async function pollChanges(st: CursorState, fetchChanges: FetchChanges, kinds: string[], hidden: () => boolean,
  now: () => Date = () => new Date()): Promise<{ events: ChangeEvent[]; delay: number | null }> {
  let delay = hidden() ? HIDDEN_MS : VISIBLE_MS
  try {
    if (st.since == null) {
      // 브라우저 시계가 틀려도 「연 뒤」 의 사건부터 받는다 — 서버 시계(Date 머리)로 첫 시각을 잡는다
      const { serverDate } = await fetchChanges({ since: FAR_FUTURE, kinds, limit: 1 })
      st.since = (serverDate ?? now()).toISOString()
      return { events: [], delay }
    }
    const got: ChangeEvent[] = []
    for (let i = 0; i < MAX_PAGES; i++) {
      const { page } = await fetchChanges({ cursor: st.cursor, since: st.since, kinds })
      if (page.next_cursor) st.cursor = page.next_cursor      // 사건이 없으면 받은 커서 그대로 — 바꾸지 않는다
      got.push(...page.events)
      // 미룬 사건은 울타리가 풀리면 다음 호출에 온다 — 보는 동안만 곧 다시(다른 탭이면 그대로 — 울타리가 오래 갈 수 있다)
      if (page.held_back_since && !hidden()) delay = Math.min(delay, HELD_MS)
      if (!page.truncated) break
      if (i === MAX_PAGES - 1) delay = MORE_MS                 // 아직 더 있다 — 곧 이어 받는다
    }
    const events = got.filter((e) => {
      const k = changeKey(e)
      if (st.seen.has(k)) return false
      st.seen.add(k)
      return true
    })
    if (st.seen.size > SEEN_MAX) st.seen = new Set([...st.seen].slice(-SEEN_KEEP))
    return { events, delay }
  } catch (e) {
    if (axios.isAxiosError(e) && e.response?.status === 401) return { events: [], delay: null }   // 인증 처리기가 로그인 화면으로 보낸다
    // 커서를 못 읽는다(400 — 배포가 바뀐 뒤 등) — 같은 커서로 되풀이하지 않고 「지금」 부터 다시 잡는다
    if (axios.isAxiosError(e) && e.response?.status === 400) { st.cursor = null; st.since = null }
    return { events: [], delay: ERROR_MS }
  }
}

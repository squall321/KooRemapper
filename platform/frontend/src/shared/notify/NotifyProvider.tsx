// 콘솔 알림 — 콘솔이 열려 있는 동안 바뀐 것 목록(GET /changes)을 커서로 이어 받아 작업 끝남 · 리포트 반입 · 자동 파이프라인 끝남을
// 토스트 · 알림 목록 · 탭 제목 배지(읽지 않은 수)로 알린다. 브라우저 알림은 사람이 종 단추에서 켤 때만 권한을 묻는다(열 때 묻지 않는다).
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Info, X, XCircle } from 'lucide-react'
import axios from 'axios'
import { listSessions } from '@/shared/api/endpoints'
import { useAuth } from '@/shared/auth/AuthContext'
import { JOB_STATUS_LABEL, REPORT_KIND_LABEL, label } from '@/shared/lib/labels'
import { opLabel } from '@/shared/lib/operations'
import { setTitleBadge } from '@/shared/lib/title'
import { cn } from '@/shared/lib/cn'
import { AUTO_RUN_FINISHED, JOB_FINISHED, REPORT_INGESTED, WATCHED, fetchChanges } from './api'
import type { ChangeEvent } from './api'

export interface Note {
  key: string
  at: string
  title: string
  body: string
  to: string | null
  linkLabel: string
  tone: 'success' | 'danger' | 'info'
  mine: boolean
  read: boolean
}

interface NotifyCtx {
  notes: Note[]
  unread: number
  markAllRead: () => void
  markRead: (key: string) => void
  onlyMine: boolean
  setOnlyMine: (v: boolean) => void
  browserOn: boolean
  /** 종 단추에서만 부른다 — 권한을 그때 묻는다 */
  setBrowserOn: (v: boolean) => Promise<void>
  browserSupport: 'yes' | 'no' | 'denied'
}

const Ctx = createContext<NotifyCtx | null>(null)
export const useNotify = () => useContext(Ctx)

const VISIBLE_MS = 10_000   // 보는 동안
const HIDDEN_MS = 60_000    // 다른 탭에 있는 동안
const HELD_MS = 4_000       // 울타리에 걸려 미룬 사건이 있으면 곧 다시
const ERROR_MS = 30_000
const MAX_PAGES = 5         // 한 번에 이어 받는 쪽(truncated 면 다음 쪽)
const KEEP = 30             // 목록에 남기는 수
const BURST = 5             // 이보다 많으면(여섯부터) 토스트 하나로 묶는다
const SHOWN = 4             // 한꺼번에 띄우는 토스트 — 넘치면 오래된 것부터 내린다(쌓아 두면 나중에 낡은 토스트가 줄줄이 다시 뜬다)

function pref(key: string, dflt: boolean): boolean {
  try { const v = localStorage.getItem(key); return v == null ? dflt : v === '1' } catch { return dflt }
}
function savePref(key: string, v: boolean) {
  try { localStorage.setItem(key, v ? '1' : '0') } catch { /* 저장 못 해도 이번 화면에서는 쓴다 */ }
}
function support(): 'yes' | 'no' | 'denied' {
  if (typeof window === 'undefined' || !('Notification' in window)) return 'no'
  return Notification.permission === 'denied' ? 'denied' : 'yes'
}

/** 사건 한 줄 → 알림 한 줄. sessions 는 내 세션 id → 이름. */
function toNote(e: ChangeEvent, sessions: Map<string, string>): Note {
  const key = `${e.event}|${e.id}|${e.at}`
  const mine = e.event === AUTO_RUN_FINISHED || (!!e.session_id && sessions.has(e.session_id))
  const where = e.session_id ? (sessions.get(e.session_id) ?? '공유받은 세션') : ''
  if (e.event === JOB_FINISHED) {
    const st = e.status ?? ''
    return {
      key, at: e.at, mine, read: false,
      title: `작업 ${label(JOB_STATUS_LABEL, st)} — ${e.operation ?? ''}`,
      body: [e.operation ? opLabel(e.operation) : '', where].filter(Boolean).join(' · '),
      to: `/jobs/${e.id}`, linkLabel: '작업 보기',
      tone: st === 'succeeded' ? 'success' : st === 'failed' ? 'danger' : 'info',
    }
  }
  if (e.event === REPORT_INGESTED) {
    return {
      key, at: e.at, mine, read: false,
      title: `리포트 반입 — ${label(REPORT_KIND_LABEL, e.kind)}`,
      body: [e.label || e.id, where].filter(Boolean).join(' · '),
      to: `/reports/${e.id}`, linkLabel: '리포트 열기', tone: 'success',
    }
  }
  // 자동 파이프라인 — stage done · failed · cancelled. 실행 세션은 제출 계정의 것이라(「공유받은 세션」 이 아니다) 세션 이름을 싣지 않고,
  // 리포트도 낸 사람이 못 여는 박스가 있어 실행 화면(판정 · 결과 봉투 · 리포트 링크)으로 보낸다
  const st = e.state ?? ''
  return {
    key, at: e.at, mine, read: false,
    title: `자동 파이프라인 ${st === 'done' ? '끝남' : st === 'failed' ? '실패' : st === 'cancelled' ? '취소됨' : st}`,
    body: e.profile ?? '',
    to: `/auto?run=${encodeURIComponent(e.id)}`, linkLabel: '실행 보기',
    tone: st === 'done' ? 'success' : st === 'failed' ? 'danger' : 'info',
  }
}

export function NotifyProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [notes, setNotes] = useState<Note[]>([])
  const [toasts, setToasts] = useState<Note[]>([])
  const [onlyMine, setOnlyMineState] = useState(() => pref('koorm_notify_mine', true))
  const [browserOn, setBrowserOnState] = useState(() => pref('koorm_notify_browser', false) && support() === 'yes'
    && typeof Notification !== 'undefined' && Notification.permission === 'granted')
  const [browserSupport, setBrowserSupport] = useState(support)

  const unread = notes.filter((n) => !n.read).length
  useEffect(() => { setTitleBadge(unread) }, [unread])
  useEffect(() => () => setTitleBadge(0), [])

  const setOnlyMine = useCallback((v: boolean) => { setOnlyMineState(v); savePref('koorm_notify_mine', v) }, [])
  const setBrowserOn = useCallback(async (v: boolean) => {
    if (!v) { setBrowserOnState(false); savePref('koorm_notify_browser', false); return }
    if (support() !== 'yes') { setBrowserSupport(support()); return }
    // 권한은 이 누름에서만 묻는다
    const perm = Notification.permission === 'granted' ? 'granted' : await Notification.requestPermission()
    setBrowserSupport(support())
    const ok = perm === 'granted'
    setBrowserOnState(ok)
    savePref('koorm_notify_browser', ok)
  }, [])

  // 최신 설정을 폴링 고리에서 읽는다(고리를 다시 세우지 않게)
  const live = useRef({ onlyMine, browserOn, navigate })
  live.current = { onlyMine, browserOn, navigate }

  const deliver = useCallback(async (events: ChangeEvent[]) => {
    // 화면의 캐시를 새로 — 세션 화면이 따로 폴링하지 않아도 끝난 작업 · 새 리포트가 보인다
    for (const e of events) {
      if (e.session_id) {
        qc.invalidateQueries({ queryKey: ['jobs', e.session_id] })
        qc.invalidateQueries({ queryKey: ['session', e.session_id] })
        qc.invalidateQueries({ queryKey: ['reports', e.session_id] })
      }
      if (e.event === JOB_FINISHED) {
        qc.invalidateQueries({ queryKey: ['job', e.id] })
        qc.invalidateQueries({ queryKey: ['joboutputs', e.id] })
      }
      if (e.event === AUTO_RUN_FINISHED) {          // 자동 파이프라인 화면 — 실행 목록 · 그 실행의 상태
        qc.invalidateQueries({ queryKey: ['auto-runs'] })
        qc.invalidateQueries({ queryKey: ['auto-run', e.id] })
      }
    }
    qc.invalidateQueries({ queryKey: ['my-jobs'] })
    // 내 세션 — 모르는 세션이 사건에 있으면 한 번 새로 받는다(방금 만든 세션)
    const load = (fresh: boolean) => qc.fetchQuery({
      queryKey: ['notify-my-sessions'],
      queryFn: () => listSessions({ scope: 'mine', limit: 1000 }),
      staleTime: fresh ? 0 : 30_000,
    })
    let mine = await load(false).catch(() => null)
    if (mine && events.some((e) => e.session_id && !mine!.items.some((s) => s.id === e.session_id))) {
      mine = await load(true).catch(() => mine)
    }
    const names = new Map((mine?.items ?? []).map((s) => [s.id, s.name]))
    // 내 세션 목록을 못 받았으면 거르지 않는다 — 「내 것 아님」 으로 버리면 그 사건은 다시 오지 않는다
    const fresh = events.map((e) => toNote(e, names)).filter((n) => !mine || !live.current.onlyMine || n.mine)
    if (!fresh.length) return
    setNotes((old) => [...fresh.slice().reverse(), ...old].slice(0, KEEP))
    if (fresh.length > BURST) {
      const burst: Note = {
        key: `burst-${Date.now()}`, at: new Date().toISOString(), title: `새 소식 ${fresh.length}건`,
        body: '종 단추의 알림 목록에서 하나씩 볼 수 있습니다.', to: null, linkLabel: '', tone: 'info', mine: true, read: false,
      }
      setToasts((t) => [...t, burst].slice(-SHOWN))
    } else {
      setToasts((t) => [...t, ...fresh].slice(-SHOWN))
    }
    // 브라우저 알림 — 켰고 다른 탭에 있을 때만(보고 있으면 토스트로 충분하다)
    if (live.current.browserOn && document.hidden && typeof Notification !== 'undefined' && Notification.permission === 'granted') {
      const one = fresh.length === 1 ? fresh[0] : null
      const n = new Notification(one ? one.title : `DynaForge — 새 소식 ${fresh.length}건`, { body: one ? one.body : fresh.map((x) => x.title).slice(0, 4).join('\n'), tag: 'dynaforge' })
      n.onclick = () => { window.focus(); if (one?.to) live.current.navigate(one.to); n.close() }
    }
  }, [qc])

  // 폴링 고리 — 사용자가 있을 때만. 첫 커서는 「지금」(서버 시계)
  useEffect(() => {
    if (!user) return
    let stop = false
    let timer: ReturnType<typeof setTimeout> | undefined
    const st = { cursor: null as string | null, since: null as string | null, seen: new Set<string>() }
    const schedule = (ms: number) => { clearTimeout(timer); if (!stop) timer = setTimeout(poll, ms) }

    async function poll() {
      let delay = document.hidden ? HIDDEN_MS : VISIBLE_MS
      try {
        if (st.since == null) {
          // 사건 없이 서버의 Date 머리만 받는다 — 브라우저 시계가 틀려도 「연 뒤」 의 사건부터 받는다
          const { serverDate } = await fetchChanges({ since: '2999-01-01T00:00:00Z', kinds: WATCHED, limit: 1 })
          st.since = (serverDate ?? new Date()).toISOString()
          schedule(delay)
          return
        }
        const got: ChangeEvent[] = []
        for (let i = 0; i < MAX_PAGES; i++) {
          const { page } = await fetchChanges({ cursor: st.cursor, since: st.since, kinds: WATCHED })
          if (page.next_cursor) st.cursor = page.next_cursor      // 사건이 없으면 받은 커서 그대로 — 바꾸지 않는다
          got.push(...page.events)
          // 미룬 사건은 울타리가 풀리면 다음 호출에 온다 — 보는 동안만 곧 다시(다른 탭이면 그대로 — 울타리가 오래 갈 수 있다)
          if (page.held_back_since && !document.hidden) delay = Math.min(delay, HELD_MS)
          if (!page.truncated) break
          if (i === MAX_PAGES - 1) delay = 500                    // 아직 더 있다 — 곧 이어 받는다
        }
        const fresh = got.filter((e) => {
          const k = `${e.event}|${e.id}|${e.at}`
          if (st.seen.has(k)) return false
          st.seen.add(k)
          return true
        })
        if (st.seen.size > 2000) st.seen = new Set([...st.seen].slice(-1000))
        if (fresh.length && !stop) await deliver(fresh)
      } catch (e) {
        if (axios.isAxiosError(e) && e.response?.status === 401) return   // 로그인이 끝났다 — 인증 처리기가 로그인 화면으로 보낸다
        // 커서를 못 읽는다(400 — 배포가 바뀐 뒤 등) — 같은 커서로 되풀이하지 않고 「지금」 부터 다시 잡는다
        if (axios.isAxiosError(e) && e.response?.status === 400) { st.cursor = null; st.since = null }
        delay = ERROR_MS
      }
      schedule(delay)
    }
    const onVis = () => { if (!document.hidden) schedule(300) }
    document.addEventListener('visibilitychange', onVis)
    schedule(0)
    return () => { stop = true; clearTimeout(timer); document.removeEventListener('visibilitychange', onVis) }
  }, [user, deliver])

  const markAllRead = useCallback(() => setNotes((ns) => ns.map((n) => (n.read ? n : { ...n, read: true }))), [])
  const markRead = useCallback((key: string) => setNotes((ns) => ns.map((n) => (n.key === key ? { ...n, read: true } : n))), [])
  const dismiss = useCallback((key: string) => setToasts((t) => t.filter((x) => x.key !== key)), [])

  const value = useMemo<NotifyCtx>(() => ({
    notes, unread, markAllRead, markRead, onlyMine, setOnlyMine, browserOn, setBrowserOn, browserSupport,
  }), [notes, unread, markAllRead, markRead, onlyMine, setOnlyMine, browserOn, setBrowserOn, browserSupport])

  return (
    <Ctx.Provider value={value}>
      {children}
      <Toaster toasts={toasts} onDismiss={dismiss} onOpen={(n) => { markRead(n.key); dismiss(n.key) }} />
    </Ctx.Provider>
  )
}

const TONE_ICON = { success: CheckCircle2, danger: XCircle, info: Info }
const TONE_CLS = { success: 'text-success', danger: 'text-danger', info: 'text-primary' }

function Toaster({ toasts, onDismiss, onOpen }: { toasts: Note[]; onDismiss: (k: string) => void; onOpen: (n: Note) => void }) {
  return (
    <div className="fixed bottom-4 right-4 z-[60] flex w-[min(22rem,calc(100vw-2rem))] flex-col gap-2" aria-live="polite" aria-label="알림">
      {toasts.map((t) => <Toast key={t.key} note={t} onDismiss={onDismiss} onOpen={onOpen} />)}
    </div>
  )
}

function Toast({ note, onDismiss, onOpen }: { note: Note; onDismiss: (k: string) => void; onOpen: (n: Note) => void }) {
  const [hover, setHover] = useState(false)
  useEffect(() => {
    if (hover) return
    const t = setTimeout(() => onDismiss(note.key), 10_000)
    return () => clearTimeout(t)
  }, [hover, note.key, onDismiss])
  const Icon = TONE_ICON[note.tone]
  return (
    // 읽어 주기는 바깥 상자(aria-live)가 한다 — 토스트마다 role=status 를 두면 두 번 읽힌다
    <div onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)} onFocus={() => setHover(true)} onBlur={() => setHover(false)}
         className="rounded-lg border border-border bg-surface shadow-lg p-3 text-sm flex gap-2">
      <Icon size={16} className={cn('shrink-0 mt-0.5', TONE_CLS[note.tone])} aria-hidden />
      <div className="min-w-0 flex-1">
        <div className="font-medium break-words">{note.title}</div>
        {note.body && <div className="text-xs text-muted break-words">{note.body}</div>}
        {note.to && (
          <Link to={note.to} onClick={() => onOpen(note)} className="mt-1 inline-block text-xs text-primary hover:underline">
            {note.linkLabel} →
          </Link>
        )}
      </div>
      <button type="button" onClick={() => onDismiss(note.key)} aria-label="알림 닫기" className="shrink-0 self-start rounded p-0.5 text-muted hover:text-fg">
        <X size={14} aria-hidden />
      </button>
    </div>
  )
}

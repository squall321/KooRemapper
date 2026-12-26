// 콘솔 알림 — 콘솔이 열려 있는 동안 바뀐 것 목록(GET /changes)을 커서로 이어 받아 작업 끝남 · 리포트 반입 · 자동 파이프라인 끝남을
// 토스트 · 알림 목록 · 탭 제목 배지(읽지 않은 수)로 알린다. 브라우저 알림은 사람이 종 단추에서 켤 때만 권한을 묻는다(열 때 묻지 않는다).
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Info, X, XCircle } from 'lucide-react'
import { getSession, listSessions } from '@/shared/api/endpoints'
import { useAuth } from '@/shared/auth/AuthContext'
import { JOB_STATUS_LABEL, REPORT_KIND_LABEL, label } from '@/shared/lib/labels'
import { opLabel } from '@/shared/lib/operations'
import { setTitleBadge } from '@/shared/lib/title'
import { cn } from '@/shared/lib/cn'
import { AUTO_RUN_FINISHED, JOB_FINISHED, REPORT_INGESTED, WATCHED, fetchChanges } from './api'
import type { ChangeEvent } from './api'
import { ERROR_MS, newCursorState, pollChanges } from './cursor'
import { resolveMine, type MineCache } from './mine'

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
  /** 바뀐 것 목록을 받아 오지 못하고 있다 — 언제부터 · 까닭(다시 이어지면 비운다 · 그사이 사건은 다시 이어 받는다) */
  failing: { since: string; message: string } | null
}

const Ctx = createContext<NotifyCtx | null>(null)
export const useNotify = () => useContext(Ctx)
/** 시험이 종 단추를 그릴 때 쓴다 */
export const NotifyContext = Ctx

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
  const st = e.state ?? '', directions = /_(\d+)$/.exec(e.profile ?? '')?.[1]
  return {
    key, at: e.at, mine, read: false,
    title: `자동 파이프라인 ${st === 'done' ? '끝남' : st === 'failed' ? '실패' : st === 'cancelled' ? '취소됨' : st}`,
    body: directions ? `전각도 낙하 ${directions}방향` : e.profile ?? '',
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
  const [failing, setFailing] = useState<{ since: string; message: string } | null>(null)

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
  // 내 세션 목록 밖에서 하나씩 물어본 세션(내 세션이 목록 상한보다 많을 때) — 화면이 열려 있는 동안 기억한다
  const mineCache = useRef<MineCache>(new Map())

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
    // 목록이 잘렸으면(내 세션이 상한보다 많다) 목록 밖 세션은 하나씩 묻는다 — 못 물은 세션은 「모름」 으로 버리지 않는다
    const sids = events.map((e) => e.session_id).filter((s): s is string => !!s)
    const { names, unknown } = mine
      ? await resolveMine(sids, mine, (id) => getSession(id).then((s) => ({ name: s.name, mine: s.mine }), () => null), mineCache.current)
      : { names: new Map<string, string>(), unknown: new Set<string>() }
    // 내 세션 목록을 못 받았으면 거르지 않는다 — 「내 것 아님」 으로 버리면 그 사건은 다시 오지 않는다
    const fresh = events.map((e) => toNote(e, names))
      .filter((n, i) => !mine || !live.current.onlyMine || n.mine || unknown.has(events[i].session_id ?? ''))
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

  // 폴링 고리 — 사용자가 있을 때만. 첫 커서는 「지금」(서버 시계). 한 번 이어 받기의 셈(커서 · 겹침 · 미룬 사건 · 오류)은 cursor.ts
  useEffect(() => {
    if (!user) return
    let stop = false
    let timer: ReturnType<typeof setTimeout> | undefined
    const st = newCursorState()
    const schedule = (ms: number) => { clearTimeout(timer); if (!stop) timer = setTimeout(poll, ms) }

    async function poll() {
      const got = await pollChanges(st, fetchChanges, WATCHED, () => document.hidden)
      if (got.delay === null) return       // 로그인이 끝났다 — 인증 처리기가 로그인 화면으로 보낸다
      // 받기 실패를 「아직 없음」 으로 보이지 않게 — 종 단추가 언제부터 · 왜 못 받는지 말한다(검토 12-04)
      if (!stop) setFailing((f) => (got.error ? { since: f?.since ?? new Date().toISOString(), message: got.error } : null))
      let delay = got.delay
      if (got.events.length && !stop) {
        try { await deliver(got.events) } catch { delay = ERROR_MS }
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
    notes, unread, markAllRead, markRead, onlyMine, setOnlyMine, browserOn, setBrowserOn, browserSupport, failing,
  }), [notes, unread, markAllRead, markRead, onlyMine, setOnlyMine, browserOn, setBrowserOn, browserSupport, failing])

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

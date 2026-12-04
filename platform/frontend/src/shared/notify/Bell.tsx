// 종 단추 — 읽지 않은 알림 수 · 알림 목록 · 「내 세션 것만」 · 브라우저 알림 켜기(권한은 이 단추를 눌렀을 때만 묻는다)
import { useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bell as BellIcon } from 'lucide-react'
import { cn, fmtDate } from '@/shared/lib/cn'
import { useNotify } from './NotifyProvider'
import { ERROR_MS } from './cursor'

export function Bell({ align = 'left' }: { align?: 'left' | 'right' }) {
  const n = useNotify()
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const panelId = useId()

  // 밖을 누르거나 Escape 면 닫는다 · 열면 읽은 것으로
  useEffect(() => {
    if (!open) return
    n?.markAllRead()
    const onDown = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!n) return null
  return (
    <div className="relative" ref={box}>
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} aria-controls={panelId}
              aria-label={[n.unread ? `알림 — 읽지 않은 ${n.unread}건` : '알림', n.failing ? '받아 오지 못하고 있음' : ''].filter(Boolean).join(' · ')}
              className="relative rounded-md p-1.5 text-muted hover:text-fg hover:bg-bg">
        <BellIcon size={18} aria-hidden />
        {n.failing && !n.unread && <span className="absolute -top-0.5 -right-0.5 h-2.5 w-2.5 rounded-full bg-warning" aria-hidden />}
        {n.unread > 0 && (
          <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 rounded-full bg-danger px-1 text-[10px] leading-4 text-white text-center" aria-hidden>
            {n.unread > 99 ? '99+' : n.unread}
          </span>
        )}
      </button>
      {open && (
        <div id={panelId} role="region" aria-label="알림 목록"
             className={cn('absolute top-full mt-1 z-50 w-80 max-w-[calc(100vw-2rem)] rounded-lg border border-border bg-surface shadow-xl text-sm',
               align === 'left' ? 'left-0' : 'right-0')}>
          <div className="px-3 py-2 border-b border-border space-y-1.5">
            <div className="font-medium">알림</div>
            <label className="flex items-center gap-2 text-xs text-muted cursor-pointer">
              <input type="checkbox" checked={n.onlyMine} onChange={(e) => n.setOnlyMine(e.target.checked)} />
              내 세션 것만(끄면 공유받은 세션의 작업 · 리포트도)
            </label>
            <label className={cn('flex items-center gap-2 text-xs text-muted', n.browserSupport === 'yes' ? 'cursor-pointer' : 'opacity-60')}>
              <input type="checkbox" checked={n.browserOn} disabled={n.browserSupport !== 'yes'}
                     onChange={(e) => { void n.setBrowserOn(e.target.checked) }} />
              다른 탭에 있을 때 브라우저 알림
              {n.browserSupport === 'denied' && <span className="text-warning">— 브라우저 설정에서 막혀 있습니다</span>}
              {n.browserSupport === 'no' && <span>— 이 브라우저는 지원하지 않습니다</span>}
            </label>
          </div>
          {n.failing && (
            <div role="alert" className="px-3 py-2 border-b border-border text-xs text-warning break-words">
              알림을 받아 오지 못하고 있습니다({fmtDate(n.failing.since)}부터) — {n.failing.message}. {ERROR_MS / 1000}초마다 다시 묻고, 다시 이어지면
              그사이 끝난 작업 · 반입된 리포트도 받습니다.
            </div>
          )}
          {!n.notes.length ? (
            <div className="px-3 py-6 text-center text-xs text-muted">
              {n.failing ? '받은 알림이 없습니다.' : '이 화면을 연 뒤 끝난 작업 · 반입된 리포트가 여기에 쌓입니다.'}
            </div>
          ) : (
            <ul className="max-h-80 overflow-auto divide-y divide-border">
              {n.notes.map((x) => (
                <li key={x.key} className="px-3 py-2">
                  <div className={cn('text-xs font-medium', x.tone === 'danger' ? 'text-danger' : x.tone === 'success' ? 'text-success' : 'text-fg')}>{x.title}</div>
                  {x.body && <div className="text-xs text-muted break-words">{x.body}</div>}
                  <div className="flex items-center gap-2 text-[11px] text-muted">
                    <span>{fmtDate(x.at)}</span>
                    {x.to && <Link to={x.to} onClick={() => setOpen(false)} className="text-primary hover:underline">{x.linkLabel} →</Link>}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

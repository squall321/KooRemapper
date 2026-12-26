// 갈래 고르기(탭) — 고른 갈래는 부르는 쪽이 든다. 화살표 · Home · End 로 옮기고, 한 번 연 갈래는 접어 두기만 해 적던 글이 남는다
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { cn } from '@/shared/lib/cn'

export interface TabHead { key: string; label: string; count?: number | null; dot?: 'danger' | 'warning' | 'primary' | null; dotLabel?: string }
export interface TabDef extends TabHead { panel: ReactNode }

const DOT = { danger: 'bg-danger', warning: 'bg-warning', primary: 'bg-primary' }

/** 갈래의 머리 줄만 — 몸을 부르는 쪽이 그릴 때(갈래마다 주소의 거르기가 달라 함께 띄워 둘 수 없는 캠페인 작업대). 몸의 id 는 `${id}-panel-${key}` */
export function TabStrip({ id, label, tabs, value: current, onChange }: { id: string; label: string; tabs: TabHead[]; value: string; onChange: (key: string) => void }) {
  const list = useRef<HTMLDivElement>(null)
  // 좁은 화면에서 고른 갈래가 줄 밖에 있으면 보이는 자리로(화면 전체는 움직이지 않는다)
  useEffect(() => {
    const box = list.current, el = box?.querySelector<HTMLElement>('[aria-selected="true"]')
    if (box && el && (el.offsetLeft < box.scrollLeft || el.offsetLeft + el.offsetWidth > box.scrollLeft + box.clientWidth)) box.scrollLeft = el.offsetLeft - 16
  }, [current])
  const onKey = (e: KeyboardEvent) => {
    const i = tabs.findIndex((t) => t.key === current)
    const to = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : null
    if (to === null) return
    e.preventDefault()
    const next = tabs[(to + tabs.length) % tabs.length]
    onChange(next.key)
    list.current?.querySelector<HTMLElement>(`#${id}-tab-${next.key}`)?.focus()
  }
  return (
    <div ref={list} role="tablist" aria-label={label} onKeyDown={onKey}
         className="relative mb-4 flex max-w-full gap-0.5 overflow-x-auto rounded-xl bg-fg/[0.06] p-1 [scrollbar-width:none] sm:w-fit">
      {tabs.map((t) => {
        const on = t.key === current
        return (
          <button key={t.key} type="button" role="tab" id={`${id}-tab-${t.key}`} aria-selected={on} aria-controls={`${id}-panel-${t.key}`} tabIndex={on ? 0 : -1}
                  onClick={() => onChange(t.key)}
                  className={cn('flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-sm transition sm:px-3.5',
                    on ? 'bg-surface font-semibold text-fg shadow-sm dark:bg-soft' : 'text-muted hover:text-fg')}>
            {t.label}
            {t.count != null && t.count > 0 && <span className={cn('text-xs font-normal tabular-nums', on ? 'text-primary' : 'text-muted')}>{t.count}</span>}
            {t.dot && <span className={cn('h-1.5 w-1.5 rounded-full', DOT[t.dot])} role="img" aria-label={t.dotLabel ?? '볼 것이 있음'} title={t.dotLabel} />}
          </button>
        )
      })}
    </div>
  )
}

export function Tabs({ id, label, tabs, value, onChange }: { id: string; label: string; tabs: TabDef[]; value: string; onChange: (key: string) => void }) {
  const current = tabs.some((t) => t.key === value) ? value : tabs[0].key
  const [seen, setSeen] = useState<Set<string>>(() => new Set([current]))
  useEffect(() => { setSeen((s) => (s.has(current) ? s : new Set(s).add(current))) }, [current])
  return (
    <>
      <TabStrip id={id} label={label} tabs={tabs} value={current} onChange={onChange} />
      {tabs.map((t) => (seen.has(t.key) || t.key === current) && (
        <div key={t.key} role="tabpanel" id={`${id}-panel-${t.key}`} aria-labelledby={`${id}-tab-${t.key}`} hidden={t.key !== current}>{t.panel}</div>
      ))}
    </>
  )
}

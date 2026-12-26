// 한 가지 값의 크기 견주기 — 줄마다 이름 · 막대 · 값. 색은 하나만 쓰고 눈여겨볼 줄만 진하다(값을 모두 글로 적어 표를 겸한다)
import { cn } from '@/shared/lib/cn'

export interface BarRow { key: string | number; name: string; hint?: string; /** 이름 아래 한 줄 */ note?: string; value: number; text: string; title?: string; strong?: boolean }

export function BarList({ label, rows, max, onPick }: { label: string; rows: BarRow[]; /** 여러 목록을 한 자로 견줄 때의 끝 값 */ max?: number; /** 주면 이름이 단추가 된다 */ onPick?: (key: BarRow['key']) => void }) {
  const top = max ?? Math.max(...rows.map((r) => r.value), 0)
  return (
    <ul aria-label={label} className="space-y-1.5">
      {rows.map((r) => {
        const name = <><span className="block truncate">{r.name}{r.hint && <span className="ml-1.5 text-xs text-muted">{r.hint}</span>}</span>{r.note && <span className="line-clamp-2 break-words text-xs text-muted">{r.note}</span>}</>
        return (
          <li key={r.key} title={r.title} className="grid grid-cols-[minmax(0,9.5rem)_1fr] items-center gap-3 rounded text-[13px] hover:bg-soft sm:grid-cols-[minmax(0,12rem)_1fr]">
            {onPick ? <button type="button" onClick={() => onPick(r.key)} className="min-w-0 rounded text-left hover:text-primary">{name}</button> : <span className="min-w-0">{name}</span>}
            <span className="flex items-center gap-2 border-l border-border">
              <span className={cn('h-3.5 min-w-[2px] rounded-r', r.strong ? 'bg-primary' : 'bg-primary/40')} style={{ width: `calc((100% - 6rem) * ${top > 0 ? r.value / top : 0})` }} aria-hidden />
              <span className={cn('whitespace-nowrap tabular-nums', r.strong ? 'font-semibold' : 'text-muted')}>{r.text}</span>
            </span>
          </li>
        )
      })}
    </ul>
  )
}

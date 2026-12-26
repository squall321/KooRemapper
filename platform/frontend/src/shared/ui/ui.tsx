// Lightweight Tailwind UI primitives (no external component lib).
import { cloneElement, forwardRef, useId } from 'react'
import type {
  ButtonHTMLAttributes, HTMLAttributes, InputHTMLAttributes, LabelHTMLAttributes, ReactElement, ReactNode,
  SelectHTMLAttributes, TextareaHTMLAttributes,
} from 'react'
import { cn } from '@/shared/lib/cn'

type Variant = 'primary' | 'ghost' | 'outline' | 'danger'
type Size = 'sm' | 'md'

const btnVariants: Record<Variant, string> = {
  primary: 'bg-primary text-primary-fg hover:opacity-90',
  ghost: 'hover:bg-soft text-fg',
  outline: 'border border-border bg-surface hover:border-edge hover:bg-soft text-fg',
  danger: 'bg-danger text-white hover:opacity-90',
}
const btnSizes: Record<Size, string> = {
  sm: 'h-8 px-2.5 text-xs',
  md: 'h-9 px-3.5 text-sm',
}

/** 단추 모양 클래스 — 링크를 단추처럼 그릴 때(링크 안에 단추를 넣지 않는다 — 겹친 대화형) */
export function buttonClass(variant: Variant = 'outline', size: Size = 'md', className?: string): string {
  return cn(
    'inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-lg font-medium transition disabled:opacity-50 disabled:pointer-events-none',
    btnVariants[variant], btnSizes[size], className,
  )
}

export const Button = forwardRef<
  HTMLButtonElement,
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: Size }
>(({ className, variant = 'outline', size = 'md', ...props }, ref) => (
  <button ref={ref} className={buttonClass(variant, size, className)} {...props} />
))
Button.displayName = 'Button'

export const Card = forwardRef<HTMLDivElement, HTMLAttributes<HTMLDivElement>>(({ className, ...props }, ref) => (
  <div ref={ref} className={cn('rounded-xl border border-border bg-surface', className)} {...props} />
))
Card.displayName = 'Card'
export function CardHeader({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn('px-4 py-3 border-b border-border', className)} {...props} />
}
export function CardBody({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn('p-4', className)} {...props} />
}

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input
      ref={ref}
      className={cn('h-9 w-full rounded-lg border border-border bg-surface px-3 text-sm outline-none focus:border-primary', className)}
      {...props}
    />
  ),
)
Input.displayName = 'Input'

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(
  ({ className, ...props }, ref) => (
    <textarea
      ref={ref}
      className={cn('w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm outline-none focus:border-primary mono', className)}
      {...props}
    />
  ),
)
Textarea.displayName = 'Textarea'

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className, ...props }, ref) => (
    <select
      ref={ref}
      className={cn('h-9 w-full rounded-lg border border-border bg-surface px-2 text-sm outline-none focus:border-primary', className)}
      {...props}
    />
  ),
)
Select.displayName = 'Select'

export function Label({ className, ...props }: LabelHTMLAttributes<HTMLLabelElement>) {
  return <label className={cn('text-xs font-medium text-muted', className)} {...props} />
}

/** 이름표 + 입력 칸 하나 — 칸에 id 를 주고(없으면 만든다) 이름표의 htmlFor 로 잇는다. */
export function FormField({ label, hint, children, className }: {
  label: ReactNode; hint?: ReactNode; children: ReactElement<{ id?: string }>; className?: string
}) {
  const auto = useId()
  const id = children.props.id ?? auto
  return (
    <div className={cn('space-y-1', className)}>
      <Label htmlFor={id} className="block">{label}</Label>
      {cloneElement(children, { id })}
      {hint && <div className="text-xs text-muted">{hint}</div>}
    </div>
  )
}

const toneMap: Record<string, string> = {
  queued: 'bg-muted/20 text-muted',
  running: 'bg-primary/15 text-primary',
  succeeded: 'bg-success/15 text-success',
  failed: 'bg-danger/15 text-danger',
  canceled: 'bg-warning/15 text-warning',
  default: 'bg-muted/15 text-muted',
}

export function Badge({ tone = 'default', children, className, title }: { tone?: string; children: React.ReactNode; className?: string; title?: string }) {
  return (
    <span title={title} className={cn('inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium', toneMap[tone] ?? toneMap.default, className)}>
      {children}
    </span>
  )
}

export function Spinner({ className }: { className?: string }) {
  return (
    <span className={cn('inline-block h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent', className)} />
  )
}

/** 빈 자리 — 왜 비었나(title) · 무엇을 하면 차나(hint) · 바로 할 수 있으면 단추(action) */
export function EmptyState({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="text-center py-10 text-muted">
      <div className="text-sm font-medium">{title}</div>
      {hint && <div className="text-xs mt-1 opacity-80">{hint}</div>}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  )
}

import { clsx, type ClassValue } from 'clsx'
import { twMerge } from './twMerge'

/** 클래스 합치기 — 충돌하는 Tailwind 클래스는 뒤의 것이 이긴다(공용 Input/Select 의 w-full 을 넘긴 폭이 덮는다 · twMerge.ts). */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs))
}

export function fmtBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`
  return `${(n / 1024 / 1024 / 1024).toFixed(2)} GB`
}

export function fmtDate(iso: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return d.toLocaleString()
}

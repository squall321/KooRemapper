// cn(clsx + 작은 twMerge) 시험 — 공용 Input/Select 의 w-full 을 넘긴 폭이 덮는다(예전 clsx 만 쓸 때 칸이 세로로 쌓였다)
import { describe, expect, it } from 'vitest'
import { cn } from './cn'

describe('cn', () => {
  it('공용 칸의 기본 폭 · 높이를 넘긴 클래스가 덮는다', () => {
    expect(cn('h-9 w-full rounded-md border px-3 text-sm', 'w-24 h-8 text-xs')).toBe('rounded-md border px-3 w-24 h-8 text-xs')
  })
  it('조건부 클래스(false · undefined · 객체)는 clsx 가 거른 뒤 합친다', () => {
    expect(cn('px-3', false && 'px-1', undefined, { 'bg-primary': true, 'bg-danger': false }, ['text-sm', 'text-xs'])).toBe('px-3 bg-primary text-xs')
  })
  it('글자 크기와 글자 색은 서로 지우지 않는다', () => {
    expect(cn('text-danger text-sm', 'text-xs')).toBe('text-danger text-xs')
  })
  it('변형 머리는 따로 — lg:w-44 는 w-28 이 지우지 않는다', () => {
    expect(cn('w-full lg:w-44', 'w-28')).toBe('lg:w-44 w-28')
  })
})

// 실패 글 짓기(errorInfo · errorMessage)와 실패 상자(QueryError) 시험 — 422 의 Pydantic errors[] 를 칸 이름 · 한글 까닭으로, 봉투 없는 응답 · 끊긴 서버를 빈 결과와 가른다
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { AxiosError, AxiosHeaders, type AxiosResponse } from 'axios'
import { errorInfo, errorMessage } from '@/shared/api/client'
import { QueryError } from './QueryError'

afterEach(cleanup)

function axiosFail(status: number, data: unknown, headers: Record<string, string> = {}, statusText = ''): AxiosError {
  const res = { status, statusText, data, headers, config: { headers: new AxiosHeaders() } } as AxiosResponse
  return new AxiosError(`Request failed with status code ${status}`, 'ERR_BAD_REQUEST', undefined, undefined, res)
}

// FastAPI RequestValidationError 가 errors.py 를 거쳐 나가는 꼴(app/shared/errors.py — fail(..., errors=exc.errors()))
const PYDANTIC_422 = axiosFail(422, {
  success: false, data: null, message: '요청 형식이 올바르지 않습니다.',
  errors: [
    { type: 'string_too_long', loc: ['body', 'dev_rev'], msg: 'String should have at most 8 characters', ctx: { max_length: 8 } },
    { type: 'missing', loc: ['query', 'limit'], msg: 'Field required' },
    { type: 'greater_than_equal', loc: ['body', 'items', 0, 'n'], msg: 'Input should be >= 1', ctx: { ge: 1 } },
    { type: 'some_new_kind', loc: ['body', 'body'], msg: '서버가 쓴 글 그대로' },
    { type: 'missing', loc: ['body'], msg: 'Field required' },
    '글 하나로 온 까닭',
  ],
}, { 'x-request-id': 'req-123' }, 'Unprocessable Entity')

describe('errorInfo — 422 의 errors[]', () => {
  it('loc 머리(body · query · path)를 떼고 칸 이름 · 한글 까닭으로 — 모르는 종류는 서버 글 그대로', () => {
    const i = errorInfo(PYDANTIC_422)
    expect(i.status).toBe(422)
    expect(i.requestId).toBe('req-123')
    expect(i.message).toBe('요청 형식이 올바르지 않습니다.')
    expect(i.details).toEqual([
      'dev_rev: 8자 이하여야 합니다',
      'limit: 꼭 넣어야 합니다',
      'items.0.n: 1 이상이어야 합니다',
      'body: 서버가 쓴 글 그대로',   // 머리는 첫 자리만 뗀다 — 칸 이름이 「body」 인 것은 남긴다
      '꼭 넣어야 합니다',            // 본문 전체가 빠졌다 — 칸 이름 없이
      '글 하나로 온 까닭',
    ])
  })

  it('errorMessage 는 메시지 뒤에 까닭을 줄마다 붙인다', () => {
    expect(errorMessage(PYDANTIC_422).split('\n')).toEqual([
      '요청 형식이 올바르지 않습니다.', '· dev_rev: 8자 이하여야 합니다', '· limit: 꼭 넣어야 합니다', '· items.0.n: 1 이상이어야 합니다',
      '· body: 서버가 쓴 글 그대로', '· 꼭 넣어야 합니다', '· 글 하나로 온 까닭',
    ])
  })

  it('errors 가 목록이 아니어도(객체 하나) 한 줄로 싣는다 · 없으면 빈 목록', () => {
    expect(errorInfo(axiosFail(409, { success: false, message: '이미 있다', errors: { reason: 'dup' } })).details).toEqual(['{"reason":"dup"}'])
    expect(errorInfo(axiosFail(404, { success: false, message: '없다', errors: null })).details).toEqual([])
  })

  it('봉투 없는 응답(프록시의 502 HTML)은 상태로 말한다', () => {
    const i = errorInfo(axiosFail(502, '<html>bad gateway</html>', {}, 'Bad Gateway'))
    expect(i).toMatchObject({ message: '요청이 실패했습니다(502 Bad Gateway)', details: [], status: 502 })
  })

  it('응답이 없으면(서버 꺼짐) 닿지 못했다고 말한다 — 빈 결과가 아니다', () => {
    const e = new AxiosError('Network Error', 'ERR_NETWORK')
    expect(errorInfo(e)).toMatchObject({ message: '서버에 닿지 못했습니다 — Network Error', status: null })
  })

  it('봉투의 message 가 비면 상태로', () => {
    expect(errorInfo(axiosFail(500, { success: false, message: '', errors: null })).message).toBe('요청이 실패했습니다(500)')
  })

  it('axios 가 아닌 오류는 그 글', () => {
    expect(errorInfo(new Error('그리다 터졌다'))).toEqual({ message: '그리다 터졌다', details: [], status: null, requestId: null })
  })
})

describe('QueryError 상자', () => {
  it('무엇을 못 했나 · 상태 · 메시지 · 까닭 목록 · 진단 번호를 alert 로 그린다', () => {
    render(<QueryError error={PYDANTIC_422} what="세션을 고치지 못했습니다" />)
    const box = screen.getByRole('alert')
    expect(within(box).getByText('세션을 고치지 못했습니다 (422)')).toBeTruthy()
    expect(within(box).getByText('요청 형식이 올바르지 않습니다.')).toBeTruthy()
    expect(within(box).getAllByRole('listitem').map((li) => li.textContent)).toContain('dev_rev: 8자 이하여야 합니다')
    expect(box.textContent).toContain('진단 번호 req-123')
    expect(within(box).queryByRole('button')).toBeNull()       // 다시 시도를 주지 않았으면 단추가 없다
  })

  it('다시 시도 단추가 onRetry 를 부른다', () => {
    const retry = vi.fn()
    render(<QueryError error={new AxiosError('Network Error', 'ERR_NETWORK')} onRetry={retry} />)
    fireEvent.click(screen.getByRole('button', { name: /다시 시도/ }))
    expect(retry).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('alert').textContent).toContain('불러오지 못했습니다')
  })

  it('까닭은 스무 줄까지만 그린다', () => {
    const errors = Array.from({ length: 25 }, (_, i) => `까닭 ${i}`)
    render(<QueryError error={axiosFail(422, { success: false, message: 'm', errors })} />)
    expect(screen.getAllByRole('listitem')).toHaveLength(20)
  })
})

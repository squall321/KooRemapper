import axios, { AxiosError } from 'axios'
import type { Envelope } from './types'

const TOKEN_KEY = 'koorm_token'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}
export function setToken(t: string | null) {
  if (t) localStorage.setItem(TOKEN_KEY, t)
  else localStorage.removeItem(TOKEN_KEY)
}

// 서브패스 배포(HEAX 포탈 /apps/kooremapper/) 대응 — BASE_URL 기준으로 API 경로 파생.
// standalone 빌드는 BASE_URL '/' → '/api/v1' 그대로.
const base = import.meta.env.BASE_URL.replace(/\/$/, '')
export const api = axios.create({ baseURL: `${base}/api/v1` })

api.interceptors.request.use((cfg) => {
  const t = getToken()
  if (t) cfg.headers.Authorization = `Bearer ${t}`
  return cfg
})

let onUnauthorized: (() => void) | null = null
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn
}

api.interceptors.response.use(
  (r) => r,
  (err: AxiosError<Envelope<unknown>>) => {
    if (err.response?.status === 401 && onUnauthorized) onUnauthorized()
    return Promise.reject(err)
  },
)

/** Unwrap the {success,data,message} envelope, throwing the message on failure. */
export function unwrap<T>(env: Envelope<T>): T {
  if (!env.success) throw new Error(env.message || 'request failed')
  return env.data
}

/** 실패를 사람이 읽을 꼴로 — 서버 `message` 와 `errors[]`(422 의 Pydantic 항목 · 글 목록) · 상태 · 진단 번호. */
export interface ErrorInfo {
  message: string
  details: string[]
  status: number | null
  requestId: string | null
}

// Pydantic 항목 {loc, msg} → 「name: 글」. loc 의 머리(body · query · path)는 사람에게 뜻이 없어 뗀다.
function detailLine(e: unknown): string {
  if (typeof e === 'string') return e
  if (e && typeof e === 'object') {
    const o = e as { loc?: unknown; msg?: unknown; message?: unknown }
    const msg = typeof o.msg === 'string' ? o.msg : typeof o.message === 'string' ? o.message : null
    if (msg != null) {
      const loc = Array.isArray(o.loc) ? o.loc.filter((x, i) => !(i === 0 && ['body', 'query', 'path'].includes(String(x)))) : []
      return loc.length ? `${loc.join('.')}: ${msg}` : msg
    }
    try { return JSON.stringify(e) } catch { return String(e) }
  }
  return String(e)
}

export function errorInfo(err: unknown): ErrorInfo {
  if (axios.isAxiosError(err)) {
    const res = err.response
    const requestId = (res?.headers?.['x-request-id'] as string | undefined) ?? null
    if (!res) {
      // 응답이 없다 — 서버가 꺼졌거나 네트워크가 끊겼다(빈 결과가 아니다)
      return { message: `서버에 닿지 못했습니다 — ${err.message}`, details: [], status: null, requestId }
    }
    const env = res.data as Envelope<unknown> | undefined
    if (env && typeof env === 'object' && 'success' in env) {
      const raw = env.errors
      const details = Array.isArray(raw) ? raw.map(detailLine) : raw != null ? [detailLine(raw)] : []
      return { message: env.message || `요청이 실패했습니다(${res.status})`, details, status: res.status, requestId }
    }
    // 봉투가 아닌 응답(프록시의 502 HTML · 내려받기 blob 등)
    return { message: `요청이 실패했습니다(${res.status}${res.statusText ? ` ${res.statusText}` : ''})`, details: [], status: res.status, requestId }
  }
  return { message: err instanceof Error ? err.message : String(err), details: [], status: null, requestId: null }
}

/** 한 줄 글 — 메시지 뒤에 `errors[]` 를 줄마다 붙인다(422 의 어느 칸이 왜 틀렸는지). */
export function errorMessage(err: unknown): string {
  const i = errorInfo(err)
  return [i.message, ...i.details.map((d) => `· ${d}`)].join('\n')
}

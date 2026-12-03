import { useEffect, useState } from 'react'
import { Boxes } from 'lucide-react'
import { useAuth } from '@/shared/auth/AuthContext'
import { Button, Card, CardBody, Input, Label } from '@/shared/ui/ui'
import { errorMessage } from '@/shared/api/client'
import { getAuthConfig } from '@/shared/api/endpoints'
import { PRODUCT, usePageTitle } from '@/shared/lib/title'

// 개발 기본 계정 프리필 (seed.sh 기본값) — 배포 빌드에서 끄려면 VITE_DEV_LOGIN=off
const DEV_PREFILL = import.meta.env.VITE_DEV_LOGIN !== 'off'
const DEV_EMAIL = DEV_PREFILL ? 'admin@kooremapper.local' : ''
const DEV_PASSWORD = DEV_PREFILL ? 'admin' : ''

export function LoginPage() {
  const { login, signup } = useAuth()
  usePageTitle('로그인')
  const [mode, setMode] = useState<'login' | 'signup'>('login')
  const [allowSignup, setAllowSignup] = useState(false)
  const [email, setEmail] = useState(DEV_EMAIL)
  const [password, setPassword] = useState(DEV_PASSWORD)
  const [displayName, setDisplayName] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    getAuthConfig().then((c) => setAllowSignup(c.allow_signup)).catch(() => {})
  }, [])

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setErr(null)
    if (!email || !password) {
      setErr('이메일과 비밀번호를 입력하세요.')
      return
    }
    if (mode === 'signup' && password.length < 8) {
      setErr('비밀번호는 최소 8자 이상이어야 합니다.')
      return
    }
    setBusy(true)
    try {
      if (mode === 'signup') await signup(email, password, displayName || undefined)
      else await login(email, password)
    } catch (x) {
      setErr(errorMessage(x))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="h-full grid place-items-center">
      <Card className="w-80">
        <CardBody>
          <div className="flex items-center gap-2 mb-5">
            <Boxes className="text-primary" />
            <span className="font-semibold text-lg">{PRODUCT}</span>
          </div>
          <form onSubmit={submit} className="space-y-3">
            <div>
              <Label>이메일</Label>
              <Input value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" />
            </div>
            {mode === 'signup' && (
              <div>
                <Label>이름 (선택)</Label>
                <Input value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
              </div>
            )}
            <div>
              <Label>비밀번호</Label>
              <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={mode === 'signup' ? 'new-password' : 'current-password'} />
            </div>
            {err && <div className="text-xs text-danger whitespace-pre-line">{err}</div>}
            {DEV_PREFILL && mode === 'login' && (
              <div className="text-xs text-muted-foreground">
                개발 서버 기본 계정이 입력되어 있습니다 (admin@kooremapper.local).
              </div>
            )}
            <Button type="submit" variant="primary" className="w-full" disabled={busy}>
              {busy ? '처리 중…' : mode === 'signup' ? '회원가입' : '로그인'}
            </Button>
          </form>
          {allowSignup && (
            <button
              className="mt-3 text-xs text-primary w-full text-center"
              onClick={() => { setErr(null); setEmail(''); setPassword(''); setDisplayName(''); setMode(mode === 'login' ? 'signup' : 'login') }}
            >
              {mode === 'login' ? '계정이 없으신가요? 회원가입' : '이미 계정이 있으신가요? 로그인'}
            </button>
          )}
        </CardBody>
      </Card>
    </div>
  )
}

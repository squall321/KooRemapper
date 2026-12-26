// 밝은 화면 · 어두운 화면 — 고르지 않았으면 형제 앱과 같은 밝은 화면이다
import { createContext, useContext, useLayoutEffect, useState } from 'react'
import type { ReactNode } from 'react'

type Theme = 'light' | 'dark'
// 예전 열쇠(koorm_theme)는 고르지 않은 사람에게도 'dark' 를 적어 두었다 — 사람이 고른 것인지 가릴 수 없어 새 열쇠에 고른 것만 적는다
const KEY = 'koorm_theme_choice'
const chosen = (): Theme => (localStorage.getItem(KEY) === 'dark' ? 'dark' : 'light')
const apply = (t: Theme) => document.documentElement.classList.toggle('dark', t === 'dark')
apply(chosen())   // 첫 그림부터 맞는 색으로(그린 뒤에 바꾸면 번쩍인다)

const Ctx = createContext<{ theme: Theme; toggle: () => void }>({ theme: 'light', toggle: () => {} })
export const useTheme = () => useContext(Ctx)

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(chosen)
  useLayoutEffect(() => { apply(theme) }, [theme])
  const toggle = () => {
    const next: Theme = theme === 'dark' ? 'light' : 'dark'
    localStorage.setItem(KEY, next)
    setTheme(next)
  }
  return <Ctx.Provider value={{ theme, toggle }}>{children}</Ctx.Provider>
}

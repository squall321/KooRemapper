import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  Activity, BarChart3, BookOpen, Boxes, Compass, FileBarChart, FlaskConical, FolderOpen, KeyRound, LayoutDashboard, ListChecks, LogOut, Menu,
  Moon, Network, Sun, Target, UserCog, Users, Workflow, X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { ontologyState } from '@/shared/api/endpoints'
import { useAuth } from '@/shared/auth/AuthContext'
import { useTheme } from '@/shared/theme/ThemeContext'
import { cn } from '@/shared/lib/cn'
import { PRODUCT } from '@/shared/lib/title'
import { NotifyProvider } from '@/shared/notify/NotifyProvider'
import { Bell } from '@/shared/notify/Bell'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'

type NavItem = { to: string; label: string; icon: LucideIcon; end?: boolean }
type NavGroup = { label: string; items: NavItem[] }

export function AppShell() {
  const { user, logout } = useAuth()
  const { theme, toggle } = useTheme()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)   // 좁은 화면의 서랍
  // 과제·개정 기능이 꺼져 있으면 메뉴도 **없어진다**(개정 패널과 같은 규율 — 포탈 옵션이 정한다)
  const onto = useQuery({ queryKey: ['ontology-state'], queryFn: ontologyState, staleTime: 60_000, enabled: !!user })

  const groups: NavGroup[] = [
    { label: '시작', items: [
      { to: '/', label: '대시보드', icon: LayoutDashboard, end: true },
      { to: '/guide', label: '길잡이', icon: Compass },
    ] },
    { label: '작업', items: [
      { to: '/sessions', label: '세션', icon: FolderOpen },
      { to: '/jobs', label: '작업 목록', icon: ListChecks },
      { to: '/reports', label: '리포트', icon: FileBarChart },
      { to: '/campaigns', label: '캠페인', icon: Target },
      { to: '/auto', label: '자동 파이프라인', icon: Workflow },
      { to: '/recipes', label: '레시피', icon: FlaskConical },
    ] },
    { label: '참고', items: [
      { to: '/operations', label: '오퍼레이션 목록', icon: BookOpen },
      { to: '/corpus', label: '코퍼스 통계', icon: BarChart3 },
      ...(onto.data?.enabled ? [{ to: '/ontology', label: '온톨로지', icon: Network }] : []),
      { to: '/system', label: '시스템 상태', icon: Activity },
    ] },
    { label: '계정', items: [
      { to: '/account', label: '내 계정', icon: UserCog },
      { to: '/tokens', label: 'MCP / Claude 연결', icon: KeyRound },
      ...(user?.is_system_admin ? [{ to: '/admin/users', label: '사용자 관리', icon: Users }] : []),
    ] },
  ]

  // 화면을 옮기면 서랍을 닫는다 · Escape 로도 닫는다
  useEffect(() => { setOpen(false) }, [pathname])
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  const brand = (
    <div className="flex items-center gap-2">
      <Boxes className="text-primary" size={20} aria-hidden />
      <span className="font-semibold">{PRODUCT}</span>
    </div>
  )

  return (
    <NotifyProvider>
    <div className="flex h-full">
      {/* 좁은 화면 — 서랍이 열리면 뒤를 덮는다(누르면 닫힌다) */}
      {open && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setOpen(false)} aria-hidden />}
      <aside
        id="app-nav"
        className={cn(
          'w-60 shrink-0 border-r border-border bg-surface flex flex-col z-40',
          'fixed inset-y-0 left-0 transition-[transform,visibility] duration-200 lg:static lg:translate-x-0 lg:visible',
          // 닫힌 서랍은 보이지 않게(invisible) — 화면 밖 링크에 Tab 초점이 가지 않는다(lg 이상은 늘 보인다)
          open ? 'translate-x-0 visible' : '-translate-x-full invisible',
        )}
        aria-label="주 메뉴"
      >
        <div className="px-4 h-14 flex items-center justify-between border-b border-border">
          {brand}
          <div className="hidden lg:block"><Bell /></div>
          <button className="lg:hidden rounded-md p-1.5 text-muted hover:text-fg hover:bg-bg" onClick={() => setOpen(false)} aria-label="메뉴 닫기">
            <X size={18} />
          </button>
        </div>
        <nav className="flex-1 overflow-y-auto p-2 space-y-3">
          {groups.map((g) => (
            <div key={g.label}>
              <div className="px-3 pb-1 text-[11px] font-medium text-muted/80">{g.label}</div>
              <div className="space-y-0.5">
                {g.items.map((n) => (
                  <NavLink
                    key={n.to}
                    to={n.to}
                    end={n.end}
                    className={({ isActive }) =>
                      cn(
                        'flex items-center gap-2.5 rounded-md px-3 py-1.5 text-sm transition',
                        isActive ? 'bg-primary/15 text-primary font-medium' : 'text-muted hover:bg-bg hover:text-fg',
                      )
                    }
                  >
                    <n.icon size={16} aria-hidden />
                    {n.label}
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>
        <div className="p-2 border-t border-border space-y-1">
          <button onClick={toggle} className="flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm text-muted hover:bg-bg hover:text-fg">
            {theme === 'dark' ? <Sun size={16} aria-hidden /> : <Moon size={16} aria-hidden />}
            {theme === 'dark' ? '라이트 모드' : '다크 모드'}
          </button>
          <div className="px-3 py-1 text-xs text-muted truncate" title={user?.email}>{user?.email}</div>
          <button onClick={logout} className="flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm text-muted hover:bg-bg hover:text-fg">
            <LogOut size={16} aria-hidden /> 로그아웃
          </button>
        </div>
      </aside>
      <div className="flex-1 min-w-0 flex flex-col">
        {/* 좁은 화면의 머리 — 메뉴 단추와 제품 이름 */}
        <header className="lg:hidden h-12 shrink-0 flex items-center gap-2 px-3 border-b border-border bg-surface">
          <button className="rounded-md p-1.5 text-muted hover:text-fg hover:bg-bg" onClick={() => setOpen(true)}
                  aria-label="메뉴 열기" aria-expanded={open} aria-controls="app-nav">
            <Menu size={20} />
          </button>
          {brand}
          <span className="flex-1" />
          <Bell align="right" />
        </header>
        <main className="flex-1 overflow-auto">
          <div className="mx-auto max-w-6xl p-4 sm:p-6">
            {/* 화면 하나가 터져도 사이드바는 남는다 — 주소를 옮기면 다시 그린다 */}
            <PanelBoundary name="화면" resetKey={pathname}><Outlet /></PanelBoundary>
          </div>
        </main>
      </div>
    </div>
    </NotifyProvider>
  )
}

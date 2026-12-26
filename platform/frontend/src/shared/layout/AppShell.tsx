// 화면 틀 — 위 막대(제품 · 주 메뉴 · 도구 · 알림 · 계정)와 본문. 좁은 화면에서는 메뉴가 서랍으로 들어간다
import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  Activity, BarChart3, BookOpen, Boxes, ChevronDown, CircleUserRound, Compass, FileBarChart, FlaskConical, FolderOpen, KeyRound, LayoutDashboard, ListChecks,
  LogOut, Menu, Moon, Network, Sun, Target, UserCog, Users, Workflow, Wrench, X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { ontologyState } from '@/shared/api/endpoints'
import { useAuth } from '@/shared/auth/AuthContext'
import { useTheme } from '@/shared/theme/ThemeContext'
import { cn } from '@/shared/lib/cn'
import { PRODUCT } from '@/shared/lib/title'
import { useDismiss } from '@/shared/lib/useDismiss'
import { NotifyProvider } from '@/shared/notify/NotifyProvider'
import { Bell } from '@/shared/notify/Bell'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'

type NavItem = { to: string; label: string; icon: LucideIcon; end?: boolean; hint?: string }

const MAIN: NavItem[] = [
  { to: '/', label: '대시보드', icon: LayoutDashboard, end: true },
  { to: '/sessions', label: '세션', icon: FolderOpen },
  { to: '/jobs', label: '작업 목록', icon: ListChecks },
  { to: '/reports', label: '리포트', icon: FileBarChart },
  { to: '/campaigns', label: '캠페인', icon: Target },
  { to: '/auto', label: '자동 파이프라인', icon: Workflow },
]

export function AppShell() {
  const { user, logout } = useAuth()
  const { theme, toggle } = useTheme()
  const { pathname } = useLocation()
  const [drawer, setDrawer] = useState(false)
  const main = useRef<HTMLElement>(null)
  // 과제·개정 기능이 꺼져 있으면 메뉴도 **없어진다**(개정 패널과 같은 규율 — 포탈 옵션이 정한다)
  const onto = useQuery({ queryKey: ['ontology-state'], queryFn: ontologyState, staleTime: 60_000, enabled: !!user })

  const tools: NavItem[] = [
    { to: '/operations', label: '오퍼레이션 목록', icon: BookOpen, hint: '덱에 할 수 있는 일을 분류별로 봅니다' },
    { to: '/recipes', label: '레시피', icon: FlaskConical, hint: '빌드 없이 더하는 분석 함수' },
    { to: '/corpus', label: '코퍼스 통계', icon: BarChart3, hint: '쌓인 덱과 리포트의 분포' },
    ...(onto.data?.enabled ? [{ to: '/ontology', label: '온톨로지', icon: Network, hint: '과제 · 개정 · 규격의 관계' }] : []),
    { to: '/system', label: '시스템 상태', icon: Activity, hint: '판 · 바이너리 · 연결 점검' },
    { to: '/guide', label: '길잡이', icon: Compass, hint: '대표 업무를 화면의 차례로 안내합니다' },
  ]
  const account: NavItem[] = [
    { to: '/account', label: '내 계정', icon: UserCog },
    { to: '/tokens', label: 'MCP / Claude 연결', icon: KeyRound },
    ...(user?.is_system_admin ? [{ to: '/admin/users', label: '사용자 관리', icon: Users }] : []),
  ]

  // 화면을 옮기면 서랍을 닫고 맨 위에서 시작한다 · Escape 로도 닫는다
  useEffect(() => { setDrawer(false); main.current?.scrollTo({ top: 0 }) }, [pathname])
  useEffect(() => {
    if (!drawer) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setDrawer(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [drawer])

  const brand = (
    <Link to="/" className="flex shrink-0 items-center gap-2 rounded-md">
      <Boxes className="text-primary" size={22} aria-hidden />
      <span className="text-[17px] font-bold">{PRODUCT}</span>
    </Link>
  )
  const themeLabel = theme === 'dark' ? '밝은 화면으로' : '어두운 화면으로'
  const ThemeIcon = theme === 'dark' ? Sun : Moon

  return (
    <NotifyProvider>
      <div className="flex h-full flex-col">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2 focus:text-sm">본문으로 건너뛰기</a>
        <header className="relative z-30 flex h-14 shrink-0 items-center gap-1 border-b border-border bg-surface px-3 lg:h-[60px] lg:px-6">
          <button className="mr-1 rounded-md p-1.5 text-muted hover:bg-soft hover:text-fg lg:hidden" onClick={() => setDrawer(true)}
                  aria-label="메뉴 열기" aria-expanded={drawer} aria-controls="app-nav">
            <Menu size={20} />
          </button>
          {brand}
          <nav className="ml-5 hidden h-full items-stretch gap-0.5 lg:flex xl:ml-8 xl:gap-1" aria-label="주 메뉴">
            {MAIN.map((n) => (
              <NavLink key={n.to} to={n.to} end={n.end}
                       className={({ isActive }) => cn('relative flex items-center rounded-md px-2.5 text-sm transition xl:px-3',
                         isActive ? 'font-semibold text-primary after:absolute after:inset-x-2.5 after:bottom-0 after:h-0.5 after:rounded-full after:bg-primary' : 'text-muted hover:text-fg')}>
                {n.label}
              </NavLink>
            ))}
            <Dropdown label="도구" icon={Wrench} active={tools.some((t) => pathname.startsWith(t.to))}>
              {(close) => tools.map((t) => <MenuLink key={t.to} item={t} onClick={close} />)}
            </Dropdown>
          </nav>
          <span className="flex-1" />
          <Bell align="right" />
          <div className="hidden h-full items-stretch lg:flex">
            <Dropdown label={user?.display_name || user?.email || '계정'} icon={CircleUserRound} align="right" active={account.some((t) => pathname.startsWith(t.to))} compact>
              {(close) => (
                <>
                  <div className="truncate px-3 pb-2 pt-1 text-xs text-muted" title={user?.email}>{user?.email}</div>
                  {account.map((t) => <MenuLink key={t.to} item={t} onClick={close} />)}
                  <MenuButton icon={ThemeIcon} onClick={toggle}>{themeLabel}</MenuButton>
                  <MenuButton icon={LogOut} onClick={logout}>로그아웃</MenuButton>
                </>
              )}
            </Dropdown>
          </div>
        </header>

        {/* 좁은 화면의 서랍 — 닫힌 서랍은 보이지 않게(invisible) 두어 화면 밖 링크에 Tab 초점이 가지 않는다 */}
        {drawer && <div className="fixed inset-0 z-40 bg-black/40 lg:hidden" onClick={() => setDrawer(false)} aria-hidden />}
        <aside id="app-nav" aria-label="메뉴 서랍"
               className={cn('fixed inset-y-0 left-0 z-50 flex w-72 flex-col border-r border-border bg-surface transition-[transform,visibility] duration-200 lg:hidden',
                 drawer ? 'visible translate-x-0' : 'invisible -translate-x-full')}>
          <div className="flex h-14 items-center justify-between border-b border-border px-4">
            {brand}
            <button className="rounded-md p-1.5 text-muted hover:bg-soft hover:text-fg" onClick={() => setDrawer(false)} aria-label="메뉴 닫기"><X size={18} /></button>
          </div>
          <nav className="flex-1 space-y-4 overflow-y-auto p-3" aria-label="좁은 화면 메뉴">
            {([['', MAIN], ['도구', tools], ['계정', account]] as const).map(([label, items]) => (
              <div key={label || 'main'} className="space-y-0.5">
                {label && <div className="px-3 pb-1 text-xs font-medium text-muted">{label}</div>}
                {items.map((n) => (
                  <NavLink key={n.to} to={n.to} end={n.end}
                           className={({ isActive }) => cn('flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm', isActive ? 'bg-soft font-semibold text-primary' : 'text-fg hover:bg-soft')}>
                    <n.icon size={16} aria-hidden /> {n.label}
                  </NavLink>
                ))}
              </div>
            ))}
          </nav>
          <div className="space-y-0.5 border-t border-border p-3">
            <div className="truncate px-3 py-1 text-xs text-muted" title={user?.email}>{user?.email}</div>
            <MenuButton icon={ThemeIcon} onClick={toggle}>{themeLabel}</MenuButton>
            <MenuButton icon={LogOut} onClick={logout}>로그아웃</MenuButton>
          </div>
        </aside>

        <main id="main" ref={main} tabIndex={-1} className="flex-1 overflow-auto outline-none">
          {/* 세션 화면(왼쪽 목록)과 3D 화면은 더 넓게 쓴다 */}
          <div className={cn('mx-auto px-4 py-5 sm:px-6', pathname.startsWith('/sessions/') ? 'max-w-[1500px]' : 'max-w-[1240px]')}>
            {/* 화면 하나가 터져도 메뉴는 남는다 — 주소를 옮기면 다시 그린다 */}
            <PanelBoundary name="화면" resetKey={pathname}><Outlet /></PanelBoundary>
          </div>
        </main>
      </div>
    </NotifyProvider>
  )
}

/** 누르면 펼치는 메뉴 — 고르거나 밖을 누르거나 Escape 면 닫힌다. */
function Dropdown({ label, icon: Icon, active, align = 'left', compact = false, children }: {
  label: string; icon: LucideIcon; active?: boolean; align?: 'left' | 'right'; compact?: boolean; children: (close: () => void) => React.ReactNode
}) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  useDismiss(box, open, () => setOpen(false))
  return (
    <div className="relative flex items-center" ref={box}>
      <button type="button" aria-expanded={open} aria-haspopup="true" onClick={() => setOpen((v) => !v)}
              className={cn('flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-sm hover:bg-soft hover:text-fg', active ? 'font-semibold text-primary' : 'text-muted')}>
        {compact && <Icon size={18} aria-hidden />}
        <span className={cn('truncate', compact && 'max-w-[9rem]')}>{label}</span>
        <ChevronDown size={14} className={cn('transition', open && 'rotate-180')} aria-hidden />
      </button>
      {open && (
        <div className={cn('absolute top-full z-50 w-72 rounded-xl border border-border bg-surface p-1.5 shadow-xl', align === 'right' ? 'right-0' : 'left-0')}>
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  )
}

function MenuLink({ item, onClick }: { item: NavItem; onClick: () => void }) {
  return (
    <NavLink to={item.to} onClick={onClick}
             className={({ isActive }) => cn('flex items-start gap-2.5 rounded-lg px-3 py-2 text-sm', isActive ? 'bg-soft text-primary' : 'text-fg hover:bg-soft')}>
      <item.icon size={16} className="mt-0.5 shrink-0 text-muted" aria-hidden />
      <span><span className="font-medium">{item.label}</span>{item.hint && <span className="block text-xs text-muted">{item.hint}</span>}</span>
    </NavLink>
  )
}

function MenuButton({ icon: Icon, onClick, children }: { icon: LucideIcon; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" onClick={onClick} className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium text-fg hover:bg-soft">
      <Icon size={16} className="text-muted" aria-hidden /> {children}
    </button>
  )
}

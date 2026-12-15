import { BookOpen, LayoutDashboard, LogOut, Menu, Monitor, Moon, Sun } from 'lucide-react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useEffect } from 'react'
import { useCourses } from '@/api/hooks'
import { cn } from '@/lib/utils'
import { getSupabase } from '@/lib/supabase'
import { useAuth } from '@/stores/auth'
import { useUI, type Theme } from '@/stores/ui'
import { useConfig } from '@/api/hooks'
import { DropdownContent, DropdownItem, DropdownMenu, DropdownSeparator, DropdownTrigger } from '../ui/dropdown'
import { Button } from '../ui/button'

function Logo() {
  return (
    <div className="flex items-center gap-2 px-2">
      <img src="/favicon.svg" alt="" className="size-8" />
      <span className="display text-[22px]">ScholarFlow</span>
    </div>
  )
}

const navCls = ({ isActive }: { isActive: boolean }) =>
  cn('flex items-center gap-2.5 rounded-md px-3 py-2.5 text-[13px] font-medium transition-colors [&_svg]:size-4', isActive ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground')

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { data: courses } = useCourses()
  const user = useAuth((s) => s.user)
  const { theme, setTheme } = useUI()
  const { data: cfg } = useConfig()
  const clear = useAuth((s) => s.clear)
  const logout = async () => {
    if (cfg?.auth_mode === 'supabase' && cfg.supabase_url && cfg.supabase_anon_key) await getSupabase(cfg.supabase_url, cfg.supabase_anon_key).auth.signOut()
    clear()
  }
  const icons: Record<Theme, React.ReactNode> = { light: <Sun />, dark: <Moon />, system: <Monitor /> }
  return (
    <div className="flex h-full flex-col gap-4 p-3" onClick={onNavigate}>
      <Logo />
      <nav className="flex flex-col gap-0.5" aria-label="Main">
        <NavLink to="/" end className={navCls}><LayoutDashboard />Home</NavLink>
        <NavLink to="/courses" end className={navCls}><BookOpen />All courses</NavLink>
      </nav>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <p className="mb-1 px-2 text-[11px] font-medium uppercase tracking-wider text-muted-foreground/80">Courses</p>
        <nav className="flex flex-col gap-0.5" aria-label="Courses">
          {courses?.map((c) => (
            <NavLink key={c.id} to={`/courses/${c.id}`} className={({ isActive }) => cn(navCls({ isActive }), 'min-w-0')}>
              <span className="size-2 shrink-0 rounded-full" style={{ background: c.color }} />
              <span className="truncate">{c.name}</span>
              {c.stats && c.stats.flashcards_due > 0 && <span className="ml-auto rounded-full bg-primary-soft px-1.5 text-[10px] font-semibold text-primary">{c.stats.flashcards_due}</span>}
            </NavLink>
          ))}
          {courses?.length === 0 && <p className="px-2 py-1 text-xs text-muted-foreground">No courses yet</p>}
        </nav>
      </div>
      <div className="flex items-center gap-1 border-t border-border pt-3">
        <DropdownMenu>
          <DropdownTrigger asChild>
            <button className="flex min-w-0 flex-1 items-center gap-2.5 rounded-md px-3 py-2.5 text-left hover:bg-muted" aria-label="Account menu">
              <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-primary-soft text-[11px] font-semibold text-primary">{(user?.display_name || user?.email || '?')[0].toUpperCase()}</span>
              <span className="truncate text-[13px]">{user?.display_name || user?.email}</span>
            </button>
          </DropdownTrigger>
          <DropdownContent align="start" side="top">
            <p className="truncate px-2 py-1 text-xs text-muted-foreground">{user?.email}</p>
            <DropdownSeparator />
            {(['light', 'dark', 'system'] as Theme[]).map((t) => (
              <DropdownItem key={t} onSelect={() => setTheme(t)}>{icons[t]}<span className="capitalize">{t}</span>{theme === t && <span className="ml-auto text-primary">✓</span>}</DropdownItem>
            ))}
            <DropdownSeparator />
            <DropdownItem onSelect={logout}><LogOut />Sign out</DropdownItem>
          </DropdownContent>
        </DropdownMenu>
      </div>
    </div>
  )
}

export function AppShell() {
  const open = useUI((s) => s.sidebarOpen)
  const setOpen = useUI((s) => s.setSidebarOpen)
  const loc = useLocation()
  useEffect(() => setOpen(false), [loc.pathname, setOpen])
  return (
    <div className="flex h-dvh bg-background">
      <aside className="hidden w-60 shrink-0 border-r border-border bg-sidebar md:block"><SidebarContent /></aside>
      {open && (
        <div className="fixed inset-0 z-40 md:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 border-r border-border bg-sidebar shadow-xl"><SidebarContent onNavigate={() => setOpen(false)} /></aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 items-center gap-2 border-b border-border px-3 md:hidden">
          <Button variant="ghost" size="icon" onClick={() => setOpen(true)} aria-label="Open navigation"><Menu /></Button>
          <Logo />
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto" id="main"><Outlet /></main>
      </div>
    </div>
  )
}

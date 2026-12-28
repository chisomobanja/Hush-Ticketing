import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from './api'
import { AuthProvider, useAuth } from './auth'
import {
  BarChartIcon,
  BellIcon,
  CheckCircleIcon,
  ChevronDownIcon,
  ChevronUpIcon,
  ClockIcon,
  GridIcon,
  InboxIcon,
  LogOutIcon,
  PlayCircleIcon,
  PlusIcon,
  SearchIcon,
  TicketIcon,
  WrenchIcon,
} from './icons'
import { AdminCatalogPage } from './pages/AdminCatalogPage'
import { AdminReportsPage } from './pages/AdminReportsPage'
import { AdminUsersPage } from './pages/AdminUsersPage'
import { AuthPage } from './pages/AuthPage'
import { DashboardPage } from './pages/DashboardPage'
import { NewTicketPage } from './pages/NewTicketPage'
import { NotificationsPage } from './pages/NotificationsPage'
import { TicketDetailPage } from './pages/TicketDetailPage'
import { TicketsPage } from './pages/TicketsPage'
import { getRecentViews } from './recentViews'
import type { RecentView } from './recentViews'
import type { Page, Ticket, TicketStatus } from './types'
import { EmptyState, RoleBadge, Spinner, initialsOf, navigate, useHashPath } from './ui'

const TOOLBAR_KEY = 'hush_toolbar_collapsed'

const VIEW_ITEMS: { key: string; status: TicketStatus; label: string; tone: string; Icon: typeof InboxIcon }[] = [
  { key: 'open', status: 'open', label: 'Open', tone: 'brand', Icon: InboxIcon },
  { key: 'in_progress', status: 'in_progress', label: 'In Progress', tone: 'blue', Icon: PlayCircleIcon },
  { key: 'pending', status: 'pending', label: 'Pending', tone: 'purple', Icon: ClockIcon },
  { key: 'resolved', status: 'resolved', label: 'Resolved', tone: 'green', Icon: CheckCircleIcon },
]

function Shell() {
  const { user, loading, logout } = useAuth()
  const rawPath = useHashPath()
  const path = rawPath.split('?')[0] || '/'
  const normalizedPath = path.length > 1 && path.endsWith('/') ? path.slice(0, -1) : path
  const [unread, setUnread] = useState(0)
  const [viewCounts, setViewCounts] = useState<Record<string, number> | null>(null)
  const [recent, setRecent] = useState<RecentView[]>([])
  const [toolbarCollapsed, setToolbarCollapsed] = useState(
    () => localStorage.getItem(TOOLBAR_KEY) === '1',
  )
  const [menuOpen, setMenuOpen] = useState(false)
  const [searchValue, setSearchValue] = useState('')
  const searchRef = useRef<HTMLInputElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (loading) return
    if (!user) {
      if (normalizedPath !== '/login' && normalizedPath !== '/register') {
        navigate('/login')
      }
    } else if (normalizedPath === '/login' || normalizedPath === '/register') {
      navigate('/')
    }
  }, [user, loading, normalizedPath])

  useEffect(() => {
    if (!user) {
      setUnread(0)
      return
    }
    let cancelled = false
    const loadUnread = async () => {
      try {
        const data = await api.get<{ unread_count: number }>('/api/notifications/unread-count')
        if (!cancelled) setUnread(data.unread_count)
      } catch {
        // ignore transient polling failures
      }
    }
    void loadUnread()
    const onUpdated = () => void loadUnread()
    window.addEventListener('hush:notifications-updated', onUpdated)
    const timer = window.setInterval(() => void loadUnread(), 60_000)
    return () => {
      cancelled = true
      window.removeEventListener('hush:notifications-updated', onUpdated)
      window.clearInterval(timer)
    }
  }, [user, normalizedPath])

  useEffect(() => {
    if (!user) {
      setViewCounts(null)
      setRecent([])
      return
    }
    setRecent(getRecentViews())
    const onRecentUpdated = () => setRecent(getRecentViews())
    window.addEventListener('hush:recent-views-updated', onRecentUpdated)
    let cancelled = false
    const loadViews = async () => {
      try {
        const results = await Promise.all(
          VIEW_ITEMS.map((view) =>
            api.get<Page<Ticket>>(`/api/tickets?status=${view.status}&page=1&page_size=1`),
          ),
        )
        if (cancelled) return
        const next: Record<string, number> = {}
        VIEW_ITEMS.forEach((view, index) => {
          next[view.key] = results[index].total
        })
        setViewCounts(next)
      } catch {
        if (!cancelled) setViewCounts(null)
      }
    }
    void loadViews()
    return () => {
      cancelled = true
      window.removeEventListener('hush:recent-views-updated', onRecentUpdated)
    }
  }, [user, normalizedPath])

  useEffect(() => {
    setMenuOpen(false)
  }, [normalizedPath])

  useEffect(() => {
    if (!menuOpen) return
    const onPointerDown = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false)
      }
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMenuOpen(false)
    }
    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [menuOpen])

  useEffect(() => {
    localStorage.setItem(TOOLBAR_KEY, toolbarCollapsed ? '1' : '0')
  }, [toolbarCollapsed])

  const focusSearch = () => {
    if (toolbarCollapsed) {
      setToolbarCollapsed(false)
      window.setTimeout(() => searchRef.current?.focus(), 0)
    } else {
      searchRef.current?.focus()
    }
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const submitSearch = (event: FormEvent) => {
    event.preventDefault()
    const query = searchValue.trim()
    setSearchValue('')
    navigate(query ? `/tickets?search=${encodeURIComponent(query)}` : '/tickets')
  }

  if (loading) {
    return (
      <div className="boot-screen">
        <Spinner label="Starting Hush Ticketing…" />
      </div>
    )
  }

  if (!user) {
    return <AuthPage initialMode={normalizedPath === '/register' ? 'register' : 'login'} />
  }

  const isAdmin = user.role === 'admin'
  const ticketMatch = normalizedPath.match(/^\/tickets\/([^/]+)$/)
  const detailId = ticketMatch && ticketMatch[1] !== 'new' ? ticketMatch[1] : null

  let pageContent
  if (normalizedPath === '/') {
    pageContent = <DashboardPage />
  } else if (normalizedPath === '/tickets') {
    pageContent = <TicketsPage />
  } else if (normalizedPath === '/tickets/new') {
    pageContent = <NewTicketPage />
  } else if (detailId) {
    pageContent = <TicketDetailPage ticketId={detailId} />
  } else if (normalizedPath === '/notifications') {
    pageContent = <NotificationsPage />
  } else if (normalizedPath === '/admin/users') {
    pageContent = isAdmin ? (
      <AdminUsersPage />
    ) : (
      <EmptyState title="Administrator access required" hint="This page is only available to administrators." />
    )
  } else if (normalizedPath === '/admin/catalog') {
    pageContent = isAdmin ? (
      <AdminCatalogPage />
    ) : (
      <EmptyState title="Administrator access required" hint="This page is only available to administrators." />
    )
  } else if (normalizedPath === '/admin/reports') {
    pageContent = isAdmin ? (
      <AdminReportsPage />
    ) : (
      <EmptyState title="Administrator access required" hint="This page is only available to administrators." />
    )
  } else {
    pageContent = (
      <EmptyState
        title="Page not found"
        hint="The page you are looking for does not exist."
        action={
          <button className="btn btn-primary" onClick={() => navigate('/')}>
            Go to dashboard
          </button>
        }
      />
    )
  }

  const navItems: { href: string; label: string }[] = [
    { href: '/', label: 'Dashboard' },
    { href: '/tickets', label: 'Tickets' },
    { href: '/tickets/new', label: 'New Ticket' },
    { href: '/notifications', label: 'Notifications' },
  ]
  if (isAdmin) {
    navItems.push(
      { href: '/admin/users', label: 'Users' },
      { href: '/admin/catalog', label: 'Categories & SLA' },
      { href: '/admin/reports', label: 'Reports' },
    )
  }
  const isNavActive = (href: string) =>
    href === '/'
      ? normalizedPath === '/'
      : normalizedPath === href || (href === '/tickets' && detailId !== null)

  return (
    <div className="app-shell">
      <header className="topbar">
        <a href="#/" className="topbar-brand">
          <img className="brand-logo topbar-logo" src="/hush-logo.png" alt="Hush Solutions Ltd." />
        </a>
        <nav className="topbar-nav" aria-label="Primary">
          {navItems.map((item) => (
            <a
              key={item.href}
              href={`#${item.href}`}
              className={`topbar-link${isNavActive(item.href) ? ' active' : ''}`}
              aria-current={isNavActive(item.href) ? 'page' : undefined}
            >
              {item.label}
            </a>
          ))}
        </nav>
        <div className="topbar-actions">
          <button
            type="button"
            className="topbar-icon-btn"
            onClick={focusSearch}
            aria-label="Search tickets"
            title="Search tickets"
          >
            <SearchIcon size={18} />
          </button>
          <button
            type="button"
            className="topbar-icon-btn"
            onClick={() => navigate('/notifications')}
            aria-label={`Notifications${unread > 0 ? ` (${unread} unread)` : ''}`}
            title={unread > 0 ? `${unread} unread notification${unread === 1 ? '' : 's'}` : 'Notifications'}
          >
            <BellIcon size={18} />
            {unread > 0 && <span className="notif-dot" />}
          </button>
          <div className="topbar-user" ref={menuRef}>
            <button
              type="button"
              className="topbar-avatar"
              onClick={() => setMenuOpen((value) => !value)}
              aria-label="Account menu"
              aria-expanded={menuOpen}
              aria-haspopup="menu"
            >
              {initialsOf(user.full_name)}
            </button>
            {menuOpen && (
              <div className="user-menu" role="menu">
                <div className="user-menu-head">
                  <span className="user-menu-avatar">{initialsOf(user.full_name)}</span>
                  <div className="user-menu-id">
                    <strong>{user.full_name}</strong>
                    <span className="muted">{user.email}</span>
                  </div>
                </div>
                <div className="user-menu-meta">
                  <RoleBadge role={user.role} />
                  {user.department && <span className="muted">{user.department}</span>}
                </div>
                <button type="button" className="user-menu-item" role="menuitem" onClick={logout}>
                  <LogOutIcon size={14} /> Sign out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <div className={`toolbar-shell${toolbarCollapsed ? ' collapsed' : ''}`}>
        {!toolbarCollapsed && (
          <div className="toolbar">
            <div className="toolbar-section">
              <span className="toolbar-label">Overviews</span>
              <div className="toolbar-items">
                <a className={`tool-icon${normalizedPath === '/' ? ' active' : ''}`} href="#/" title="Dashboard" aria-label="Dashboard">
                  <GridIcon size={15} />
                </a>
                <a className={`tool-icon${normalizedPath === '/tickets' || detailId ? ' active' : ''}`} href="#/tickets" title="Tickets" aria-label="Tickets">
                  <TicketIcon size={15} />
                </a>
                <a className={`tool-icon${normalizedPath === '/notifications' ? ' active' : ''}`} href="#/notifications" title="Notifications" aria-label="Notifications">
                  <BellIcon size={15} />
                </a>
                <a className={`tool-icon${normalizedPath === '/tickets/new' ? ' active' : ''}`} href="#/tickets/new" title="New ticket" aria-label="New ticket">
                  <PlusIcon size={15} />
                </a>
              </div>
            </div>
            <div className="toolbar-section">
              <span className="toolbar-label">Actions</span>
              <div className="toolbar-items">
                <a className="tool-icon" href="#/tickets/new" title="Create a new ticket" aria-label="Create a new ticket">
                  <PlusIcon size={15} />
                </a>
                <button type="button" className="tool-icon" title="Search tickets" aria-label="Search tickets" onClick={focusSearch}>
                  <SearchIcon size={15} />
                </button>
                {isAdmin ? (
                  <a className={`tool-icon${normalizedPath === '/admin/reports' ? ' active' : ''}`} href="#/admin/reports" title="Reports" aria-label="Reports">
                    <BarChartIcon size={15} />
                  </a>
                ) : (
                  <a className="tool-icon" href="#/tickets" title="My tickets" aria-label="My tickets">
                    <InboxIcon size={15} />
                  </a>
                )}
                <button type="button" className="tool-icon" title="Sign out" aria-label="Sign out" onClick={logout}>
                  <LogOutIcon size={15} />
                </button>
              </div>
            </div>
            <div className="toolbar-section">
              <span className="toolbar-label">Personal Views</span>
              <div className="toolbar-items views-items">
                {VIEW_ITEMS.map((view) => {
                  const count = viewCounts?.[view.key]
                  const ViewIcon = view.Icon
                  return (
                    <a
                      key={view.key}
                      className={`view-icon tone-${view.tone}`}
                      href={`#/tickets?status=${view.status}`}
                      title={`${view.label} tickets${count !== undefined ? ` (${count})` : ''}`}
                      aria-label={`${view.label} tickets${count !== undefined ? `: ${count}` : ''}`}
                    >
                      <ViewIcon size={13} />
                      {count !== undefined && count > 0 && (
                        <span className="view-badge">{count > 99 ? '99+' : count}</span>
                      )}
                    </a>
                  )
                })}
              </div>
            </div>
            <div className="toolbar-section">
              <span className="toolbar-label">Last views</span>
              <div className="toolbar-items">
                {recent.length === 0 ? (
                  <span className="toolbar-empty">No recent views</span>
                ) : (
                  recent.map((item) => (
                    <a key={item.id} className="last-view" href={`#/tickets/${item.id}`} title={item.title || item.ticket_code}>
                      <WrenchIcon size={11} />
                      {item.ticket_code}
                    </a>
                  ))
                )}
              </div>
            </div>
            <div className="toolbar-section search-section">
              <span className="toolbar-label">Search tools</span>
              <form className="toolbar-search" onSubmit={submitSearch}>
                <SearchIcon size={13} />
                <input
                  ref={searchRef}
                  value={searchValue}
                  onChange={(event) => setSearchValue(event.target.value)}
                  placeholder="Search tickets…"
                  aria-label="Search tickets"
                />
              </form>
            </div>
          </div>
        )}
        <button
          type="button"
          className="toolbar-toggle"
          aria-label={toolbarCollapsed ? 'Show toolbar' : 'Hide toolbar'}
          aria-expanded={!toolbarCollapsed}
          onClick={() => setToolbarCollapsed((value) => !value)}
        >
          {toolbarCollapsed ? <ChevronDownIcon size={13} /> : <ChevronUpIcon size={13} />}
        </button>
      </div>

      <main className="main-content">{pageContent}</main>
    </div>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <Shell />
    </AuthProvider>
  )
}

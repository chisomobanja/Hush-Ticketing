import { useCallback, useEffect, useMemo, useState } from 'react'
import type { MouseEvent as ReactMouseEvent } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { ArrowRightIcon, ChevronDownIcon, MoreVerticalIcon, RefreshIcon } from '../icons'
import { rememberTicket } from '../recentViews'
import type { AgentDashboard, Page, Ticket, TicketStatus, User } from '../types'
import { ErrorBanner, Spinner, formatAge, initialsOf, labelize, navigate } from '../ui'

const STATUSES: TicketStatus[] = ['open', 'in_progress', 'pending', 'resolved', 'closed']
const ACTIVE_STATUSES: TicketStatus[] = ['open', 'in_progress', 'pending']

type TabKey = 'all' | TicketStatus
type CardFilter = 'all' | 'high' | 'overdue' | 'unassigned'

const TAB_ORDER: TabKey[] = ['all', ...STATUSES]
const TAB_LABELS: Record<TabKey, string> = {
  all: 'All',
  open: 'Open Tickets',
  in_progress: 'In Progress',
  pending: 'Pending',
  resolved: 'Resolved',
  closed: 'Closed',
}
const CARD_TITLES: Record<TabKey, string> = {
  all: 'Open Tickets',
  open: 'Open Tickets',
  in_progress: 'In Progress Tickets',
  pending: 'Pending Tickets',
  resolved: 'Resolved Tickets',
  closed: 'Closed Tickets',
}

function isOverdue(ticket: Ticket, now: number): boolean {
  return (
    ticket.due_at !== null &&
    new Date(ticket.due_at).getTime() < now &&
    ACTIVE_STATUSES.includes(ticket.status)
  )
}

function byNewest(a: Ticket, b: Ticket): number {
  const diff = new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
  return diff !== 0 ? diff : b.ticket_code.localeCompare(a.ticket_code)
}

function statusSwitchClass(status: TicketStatus): string {
  if (status === 'resolved') return 'done'
  if (status === 'closed') return 'closed'
  return ''
}

function closeDetails(event: ReactMouseEvent<HTMLElement>): void {
  const details = event.currentTarget.closest('details')
  if (details) details.removeAttribute('open')
}

function openTicket(ticket: Ticket): void {
  rememberTicket(ticket)
  navigate(`/tickets/${ticket.id}`)
}

function formatDueIn(dueAt: string, now: number): string {
  const diff = new Date(dueAt).getTime() - now
  if (diff <= 0) return 'due now'
  const minutes = Math.round(diff / 60000)
  if (minutes < 60) return `due in ${Math.max(1, minutes)} min`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `due in ${hours} h`
  return `due in ${Math.round(hours / 24)} d`
}

interface DayStat {
  label: string
  created: number
  closed: number
}

function buildWeekStats(tickets: Ticket[], now: number): DayStat[] {
  const today = new Date(now)
  today.setHours(0, 0, 0, 0)
  const days = Array.from({ length: 7 }, (_, index) => {
    const day = new Date(today)
    day.setDate(today.getDate() - (6 - index))
    return day
  })
  const created = new Map<string, number>()
  const closed = new Map<string, number>()
  for (const day of days) {
    created.set(day.toDateString(), 0)
    closed.set(day.toDateString(), 0)
  }
  for (const ticket of tickets) {
    const createdDate = new Date(ticket.created_at)
    if (!Number.isNaN(createdDate.getTime())) {
      const key = createdDate.toDateString()
      if (created.has(key)) created.set(key, (created.get(key) ?? 0) + 1)
    }
    if (ticket.closed_at) {
      const closedDate = new Date(ticket.closed_at)
      if (!Number.isNaN(closedDate.getTime())) {
        const key = closedDate.toDateString()
        if (closed.has(key)) closed.set(key, (closed.get(key) ?? 0) + 1)
      }
    }
  }
  return days.map((day) => ({
    label: day.toLocaleDateString(undefined, { weekday: 'short' }),
    created: created.get(day.toDateString()) ?? 0,
    closed: closed.get(day.toDateString()) ?? 0,
  }))
}

function WeekChart({ data }: { data: DayStat[] }) {
  const width = 292
  const height = 176
  const left = 26
  const right = 8
  const top = 10
  const bottom = 24
  const plotWidth = width - left - right
  const plotHeight = height - top - bottom
  const maxValue = Math.max(1, ...data.map((day) => Math.max(day.created, day.closed)))
  const step = maxValue <= 4 ? 1 : Math.ceil(maxValue / 4)
  const maxY = step * 4
  const x = (index: number) =>
    left + (data.length <= 1 ? plotWidth / 2 : (plotWidth * index) / (data.length - 1))
  const y = (value: number) => top + plotHeight - (value / maxY) * plotHeight
  const points = (key: 'created' | 'closed') =>
    data.map((day, index) => `${x(index).toFixed(1)},${y(day[key]).toFixed(1)}`).join(' ')
  const ticks = Array.from({ length: 5 }, (_, index) => index * step)

  return (
    <svg
      className="week-chart"
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label="Created and closed tickets over the last 7 days"
    >
      {ticks.map((value) => (
        <text key={value} x={left - 8} y={y(value) + 3.2} textAnchor="end" className="chart-tick">
          {value}
        </text>
      ))}
      {data.map((day, index) => (
        <text
          key={`${day.label}-${index}`}
          x={x(index)}
          y={height - 6}
          textAnchor="middle"
          className="chart-tick"
        >
          {day.label}
        </text>
      ))}
      <polyline
        fill="none"
        stroke="#2f7b32"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={points('created')}
      />
      <polyline
        fill="none"
        stroke="var(--accent-green)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={points('closed')}
      />
      {data.map((day, index) => (
        <circle key={`created-${index}`} cx={x(index)} cy={y(day.created)} r="3.2" fill="#2f7b32" />
      ))}
      {data.map((day, index) => (
        <circle key={`closed-${index}`} cx={x(index)} cy={y(day.closed)} r="3.2" fill="var(--accent-green)" />
      ))}
    </svg>
  )
}

interface TicketCardProps {
  title: string
  baseTickets: Ticket[]
  filter: CardFilter
  onFilterChange: (filter: CardFilter) => void
  now: number
  emptyHint: string
  viewAllHref: string
}

function TicketCard({
  title,
  baseTickets,
  filter,
  onFilterChange,
  now,
  emptyHint,
  viewAllHref,
}: TicketCardProps) {
  const [sortAsc, setSortAsc] = useState(false)
  const { counts, filtered } = useMemo(() => {
    const byFilter: Record<CardFilter, Ticket[]> = {
      all: baseTickets,
      high: baseTickets.filter(
        (ticket) => ticket.priority === 'high' || ticket.priority === 'critical',
      ),
      overdue: baseTickets.filter((ticket) => isOverdue(ticket, now)),
      unassigned: baseTickets.filter((ticket) => !ticket.assigned_agent_id),
    }
    return {
      counts: {
        all: byFilter.all.length,
        high: byFilter.high.length,
        overdue: byFilter.overdue.length,
        unassigned: byFilter.unassigned.length,
      } as Record<CardFilter, number>,
      filtered: byFilter[filter],
    }
  }, [baseTickets, filter, now])

  const sorted = useMemo(() => {
    const copy = [...filtered].sort(byNewest)
    return sortAsc ? copy.reverse() : copy
  }, [filtered, sortAsc])
  const rows = sorted.slice(0, 5)

  return (
    <section className="dash-card ticket-card" aria-label={title}>
      <div className="dash-card-head">
        <div className="dash-card-title">
          <h2>{title}</h2>
          <span className="count-badge">{sorted.length}</span>
        </div>
        <div className="dash-card-tools">
          <label className="show-select">
            <span>Show:</span>
            <select
              value={filter}
              onChange={(event) => onFilterChange(event.target.value as CardFilter)}
              aria-label={`Show tickets in ${title}`}
            >
              <option value="all">All tickets ({counts.all})</option>
              <option value="high">High priority ({counts.high})</option>
              <option value="overdue">Overdue ({counts.overdue})</option>
              <option value="unassigned">Unassigned ({counts.unassigned})</option>
            </select>
          </label>
          <details className="kebab">
            <summary aria-label={`${title} actions`}>
              <MoreVerticalIcon size={16} />
            </summary>
            <div className="kebab-menu">
              <a href={`#${viewAllHref}`} onClick={closeDetails}>
                View all tickets
              </a>
              <a href="#/tickets/new" onClick={closeDetails}>
                Create new ticket
              </a>
            </div>
          </details>
        </div>
      </div>
      <div className="table-wrap">
        <table className="dash-table">
          <thead>
            <tr>
              <th className="col-switch">
                <span className="sr-only">Status</span>
              </th>
              <th className="col-star">
                <span className="sr-only">Rating</span>
              </th>
              <th className="col-code">
                <button
                  type="button"
                  className="th-sort"
                  onClick={() => setSortAsc((value) => !value)}
                  title="Sort by ticket number"
                >
                  Ticket #
                  <ChevronDownIcon size={12} className={sortAsc ? 'flip' : ''} />
                </button>
              </th>
              <th className="col-age">Age</th>
              <th>Title</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={5}>
                  <div className="dash-empty">
                    {counts.all === 0 ? emptyHint : 'No tickets match this filter.'}
                  </div>
                </td>
              </tr>
            ) : (
              rows.map((ticket) => (
                <tr key={ticket.id} className="clickable" onClick={() => openTicket(ticket)}>
                  <td className="col-switch">
                    <span
                      className={`mini-switch ${statusSwitchClass(ticket.status)}`}
                      title={`${labelize(ticket.status)} · ${labelize(ticket.priority)} priority`}
                    />
                  </td>
                  <td className="col-star">
                    <span
                      className={`row-star${ticket.satisfaction_rating ? ' filled' : ''}`}
                      title={ticket.satisfaction_rating ? `Rated ${ticket.satisfaction_rating}/5` : 'Not rated'}
                    >
                      ★
                    </span>
                  </td>
                  <td className="col-code">
                    <a
                      className="ticket-code"
                      href={`#/tickets/${ticket.id}`}
                      onClick={(event) => {
                        event.stopPropagation()
                        rememberTicket(ticket)
                      }}
                    >
                      {ticket.ticket_code}
                    </a>
                  </td>
                  <td className="col-age">{formatAge(ticket.created_at, now)}</td>
                  <td className="cell-title">
                    <span className="title-ellipsis" title={ticket.title}>
                      {ticket.title}
                    </span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      {sorted.length > rows.length && (
        <div className="dash-card-more">
          <a href={`#${viewAllHref}`}>
            View all {sorted.length} tickets <ArrowRightIcon size={13} />
          </a>
        </div>
      )}
    </section>
  )
}

interface DashboardData {
  tickets: Ticket[]
  total: number
  counts: Record<TicketStatus, number>
  activeUsers: User[]
  agentMetrics: AgentDashboard | null
}

export function DashboardPage() {
  const { user } = useAuth()
  const [tickets, setTickets] = useState<Ticket[]>([])
  const [total, setTotal] = useState(0)
  const [statusCounts, setStatusCounts] = useState<Record<TicketStatus, number>>({
    open: 0,
    in_progress: 0,
    pending: 0,
    resolved: 0,
    closed: 0,
  })
  const [activeUsers, setActiveUsers] = useState<User[]>([])
  const [agentMetrics, setAgentMetrics] = useState<AgentDashboard | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [activeTab, setActiveTab] = useState<TabKey>('all')
  const [openFilter, setOpenFilter] = useState<CardFilter>('all')
  const [newFilter, setNewFilter] = useState<CardFilter>('all')
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [compact, setCompact] = useState(() => localStorage.getItem('hush_dash_compact') === '1')
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60_000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    const closeMenus = (event: MouseEvent) => {
      document.querySelectorAll('details.kebab[open]').forEach((details) => {
        if (!details.contains(event.target as Node)) details.removeAttribute('open')
      })
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      document.querySelectorAll('details.kebab[open]').forEach((details) => {
        details.removeAttribute('open')
      })
    }
    document.addEventListener('mousedown', closeMenus)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', closeMenus)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [])

  useEffect(() => {
    localStorage.setItem('hush_dash_compact', compact ? '1' : '0')
  }, [compact])

  const fetchDashboard = useCallback(async (): Promise<DashboardData> => {
    const [pageRes, ...statusPages] = await Promise.all([
      api.get<Page<Ticket>>('/api/tickets?page=1&page_size=100'),
      ...STATUSES.map((status) =>
        api.get<Page<Ticket>>(`/api/tickets?status=${status}&page=1&page_size=1`),
      ),
    ])
    const counts: Record<TicketStatus, number> = {
      open: 0,
      in_progress: 0,
      pending: 0,
      resolved: 0,
      closed: 0,
    }
    STATUSES.forEach((status, index) => {
      counts[status] = statusPages[index].total
    })
    let users: User[] = []
    if (user?.role === 'admin') {
      try {
        users = (await api.get<Page<User>>('/api/users?is_active=true&page=1&page_size=8')).items
      } catch {
        users = []
      }
    }
    let metrics: AgentDashboard | null = null
    if (user && user.role !== 'end_user') {
      try {
        metrics = await api.get<AgentDashboard>('/api/dashboard/agent')
      } catch {
        metrics = null
      }
    }
    return { tickets: pageRes.items, total: pageRes.total, counts, activeUsers: users, agentMetrics: metrics }
  }, [user])

  const applyData = useCallback((data: DashboardData) => {
    setTickets(data.tickets)
    setTotal(data.total)
    setStatusCounts(data.counts)
    setActiveUsers(data.activeUsers)
    setAgentMetrics(data.agentMetrics)
    setNow(Date.now())
  }, [])

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      applyData(await fetchDashboard())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load dashboard')
    } finally {
      setLoading(false)
    }
  }, [fetchDashboard, applyData])

  useEffect(() => {
    void load()
  }, [load])

  const onRefresh = async () => {
    setRefreshing(true)
    setError(null)
    try {
      applyData(await fetchDashboard())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to refresh dashboard')
    } finally {
      setRefreshing(false)
    }
  }

  const isAdmin = user?.role === 'admin'
  const scoped = useMemo(
    () => (activeTab === 'all' ? tickets : tickets.filter((ticket) => ticket.status === activeTab)),
    [tickets, activeTab],
  )
  const openBase = useMemo(
    () =>
      (activeTab === 'all'
        ? tickets.filter((ticket) => ACTIVE_STATUSES.includes(ticket.status))
        : scoped
      )
        .slice()
        .sort(byNewest),
    [tickets, activeTab, scoped],
  )
  const newBase = useMemo(() => scoped.slice().sort(byNewest), [scoped])
  const weekStats = useMemo(() => buildWeekStats(tickets, now), [tickets, now])
  const upcoming = useMemo(
    () =>
      tickets
        .filter(
          (ticket) =>
            ACTIVE_STATUSES.includes(ticket.status) &&
            ticket.due_at !== null &&
            new Date(ticket.due_at).getTime() > now,
        )
        .sort(
          (a, b) =>
            new Date(a.due_at as string).getTime() - new Date(b.due_at as string).getTime(),
        )
        .slice(0, 3),
    [tickets, now],
  )
  const otherUsers = useMemo(
    () => activeUsers.filter((member) => member.id !== user?.id && member.is_active !== false).slice(0, 3),
    [activeUsers, user?.id],
  )
  const visibleUsers = user ? [user, ...otherUsers].slice(0, 4) : []
  const viewAllForTab = activeTab === 'all' ? '/tickets' : `/tickets?status=${activeTab}`
  const openEmptyHint =
    activeTab === 'all' || activeTab === 'open'
      ? 'No open tickets. Everything is up to date.'
      : `No ${TAB_LABELS[activeTab].toLowerCase()} tickets.`

  if (loading) return <Spinner label="Loading dashboard…" />
  if (error && tickets.length === 0 && total === 0) {
    return (
      <div className="stack">
        <ErrorBanner message={error} />
        <div>
          <button type="button" className="btn btn-primary" onClick={() => void load()}>
            Try again
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className={`dash-stack${compact ? ' compact' : ''}`}>
      <h1 className="sr-only">Dashboard</h1>
      {error && <ErrorBanner message={error} />}
      {agentMetrics && (
        <section className="triage-grid" aria-label="Tickets needing attention">
          <a className="triage-card" href="#/tickets?unassigned_only=true">
            <span className="triage-count">{agentMetrics.unassigned}</span>
            <span className="triage-label">Unassigned tickets</span>
            <span className="triage-hint">Open the queue and assign an owner</span>
          </a>
          <a className="triage-card triage-card-alert" href="#/tickets?overdue_only=true">
            <span className="triage-count">{agentMetrics.overdue}</span>
            <span className="triage-label">Past SLA deadline</span>
            <span className="triage-hint">Review active tickets past due</span>
          </a>
        </section>
      )}
      <div className="pill-tabs" role="tablist" aria-label="Ticket views">
        {TAB_ORDER.map((key) => {
          const count = key === 'all' ? total : statusCounts[key]
          const selected = activeTab === key
          return (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={selected}
              className={`pill-tab${selected ? ' active' : ''}`}
              onClick={() => setActiveTab(key)}
            >
              {TAB_LABELS[key]} ({count})
            </button>
          )
        })}
      </div>

      <div className="dash-grid">
        <div className="dash-main">
          <TicketCard
            title={CARD_TITLES[activeTab]}
            baseTickets={openBase}
            filter={openFilter}
            onFilterChange={setOpenFilter}
            now={now}
            emptyHint={openEmptyHint}
            viewAllHref={viewAllForTab}
          />
          <TicketCard
            title="New Tickets"
            baseTickets={newBase}
            filter={newFilter}
            onFilterChange={setNewFilter}
            now={now}
            emptyHint="No tickets yet. Create a ticket to get started."
            viewAllHref={viewAllForTab}
          />
        </div>

        <aside className="dash-side" aria-label="Dashboard insights">
          <section className="side-card" aria-label="Settings">
            <button
              type="button"
              className="side-card-head as-button"
              aria-expanded={settingsOpen}
              onClick={() => setSettingsOpen((value) => !value)}
            >
              <h2>Settings</h2>
              <ChevronDownIcon size={15} className={settingsOpen ? 'flip' : ''} />
            </button>
            {settingsOpen && (
              <div className="side-card-body">
                <label className="switch-row">
                  <span>Compact table rows</span>
                  <input
                    type="checkbox"
                    checked={compact}
                    onChange={(event) => setCompact(event.target.checked)}
                  />
                </label>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm btn-block"
                  disabled={refreshing}
                  onClick={() => void onRefresh()}
                >
                  <RefreshIcon size={13} /> {refreshing ? 'Refreshing…' : 'Refresh dashboard'}
                </button>
              </div>
            )}
          </section>

          <section className="side-card" aria-label="7 Day Stats">
            <div className="side-card-head">
              <h2>7 Day Stats</h2>
              <details className="kebab">
                <summary aria-label="7 day stats actions">
                  <MoreVerticalIcon size={16} />
                </summary>
                <div className="kebab-menu">
                  {isAdmin && (
                    <a href="#/admin/reports" onClick={closeDetails}>
                      Open reports
                    </a>
                  )}
                  <a href="#/tickets" onClick={closeDetails}>
                    View all tickets
                  </a>
                </div>
              </details>
            </div>
            <div className="chart-legend">
              <span className="legend-item">
                <span className="legend-dot created" />
                Created
              </span>
              <span className="legend-item">
                <span className="legend-dot closed" />
                Closed
              </span>
            </div>
            <div className="week-chart-wrap">
              <WeekChart data={weekStats} />
            </div>
          </section>

          <section className="side-card" aria-label="Upcoming events">
            <div className="side-card-head">
              <h2>Upcoming events</h2>
              <details className="kebab">
                <summary aria-label="Upcoming events actions">
                  <MoreVerticalIcon size={16} />
                </summary>
                <div className="kebab-menu">
                  <a href="#/tickets" onClick={closeDetails}>
                    View all tickets
                  </a>
                </div>
              </details>
            </div>
            {upcoming.length === 0 ? (
              <p className="side-empty">None</p>
            ) : (
              <ul className="event-list">
                {upcoming.map((ticket) => (
                  <li key={ticket.id}>
                    <a
                      className="event-item"
                      href={`#/tickets/${ticket.id}`}
                      onClick={() => rememberTicket(ticket)}
                    >
                      <span className="event-code">{ticket.ticket_code}</span>
                      <span className="event-when">SLA {formatDueIn(ticket.due_at as string, now)}</span>
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="side-card" aria-label="Logged-in Users">
            <div className="side-card-head">
              <h2>Logged-in Users</h2>
              <details className="kebab">
                <summary aria-label="Users actions">
                  <MoreVerticalIcon size={16} />
                </summary>
                <div className="kebab-menu">
                  {isAdmin && (
                    <a href="#/admin/users" onClick={closeDetails}>
                      Manage users
                    </a>
                  )}
                  <a href="#/notifications" onClick={closeDetails}>
                    Open notifications
                  </a>
                </div>
              </details>
            </div>
            <ul className="side-user-list">
              {visibleUsers.map((member) => (
                <li className="side-user" key={member.id}>
                  <span className={`side-avatar${member.id === user?.id ? ' online' : ''}`}>
                    {initialsOf(member.full_name)}
                  </span>
                  <span className="side-user-text">
                    <strong>
                      {member.full_name}
                      {member.id === user?.id ? ' (you)' : ''}
                    </strong>
                    <span className="muted">
                      {labelize(member.role)}
                      {member.department ? ` · ${member.department}` : ''}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          </section>
        </aside>
      </div>
    </div>
  )
}

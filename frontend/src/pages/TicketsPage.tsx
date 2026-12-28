import { useCallback, useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { rememberTicket } from '../recentViews'
import type { Category, Page, Ticket } from '../types'
import {
  EmptyState,
  ErrorBanner,
  Pagination,
  PriorityBadge,
  Spinner,
  StatusBadge,
  formatAge,
  navigate,
} from '../ui'

const STATUS_OPTIONS = ['open', 'in_progress', 'pending', 'resolved', 'closed']
const PRIORITY_OPTIONS = ['low', 'medium', 'high', 'critical']

interface HashFilters {
  search: string
  status: string
  priority: string
  categoryId: string
  unassignedOnly: boolean
  overdueOnly: boolean
}

interface SavedTicketView {
  id: string
  name: string
  filters: HashFilters
}

function readFiltersFromHash(): HashFilters {
  const hash = window.location.hash.slice(1) || '/'
  const queryIndex = hash.indexOf('?')
  const params = new URLSearchParams(queryIndex >= 0 ? hash.slice(queryIndex + 1) : '')
  const statusValue = params.get('status') ?? ''
  const priorityValue = params.get('priority') ?? ''
  const categoryValue = params.get('category_id') ?? ''
  const categoryId =
    Number.isInteger(Number(categoryValue)) && Number(categoryValue) > 0 ? categoryValue : ''
  return {
    search: params.get('search') ?? '',
    status: STATUS_OPTIONS.includes(statusValue) ? statusValue : '',
    priority: PRIORITY_OPTIONS.includes(priorityValue) ? priorityValue : '',
    categoryId,
    unassignedOnly: params.get('unassigned_only') === 'true',
    overdueOnly: params.get('overdue_only') === 'true',
  }
}

function readSavedViews(key: string): SavedTicketView[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(key) ?? '[]')
    return Array.isArray(parsed)
      ? parsed.filter(
          (view): view is SavedTicketView =>
            Boolean(
              view &&
                typeof view === 'object' &&
                typeof (view as SavedTicketView).id === 'string' &&
                typeof (view as SavedTicketView).name === 'string' &&
                (view as SavedTicketView).filters &&
                typeof (view as SavedTicketView).filters === 'object',
            ),
        )
      : []
  } catch {
    return []
  }
}

export function TicketsPage() {
  const { user } = useAuth()
  const isEndUser = user?.role === 'end_user'
  const [categories, setCategories] = useState<Category[]>([])
  const [search, setSearch] = useState(() => readFiltersFromHash().search)
  const [debouncedSearch, setDebouncedSearch] = useState(() => readFiltersFromHash().search)
  const [status, setStatus] = useState(() => readFiltersFromHash().status)
  const [priority, setPriority] = useState(() => readFiltersFromHash().priority)
  const [categoryId, setCategoryId] = useState(() => readFiltersFromHash().categoryId)
  const [unassignedOnly, setUnassignedOnly] = useState(() => readFiltersFromHash().unassignedOnly)
  const [overdueOnly, setOverdueOnly] = useState(() => readFiltersFromHash().overdueOnly)
  const savedStorageKey = `hush_saved_ticket_views:${user?.id ?? 'guest'}`
  const [savedViews, setSavedViews] = useState<SavedTicketView[]>(() => readSavedViews(savedStorageKey))
  const [savedSelection, setSavedSelection] = useState('')
  const [saveName, setSaveName] = useState('')
  const [viewNotice, setViewNotice] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Page<Ticket> | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(search.trim())
      setPage(1)
    }, 300)
    return () => window.clearTimeout(timer)
  }, [search])

  useEffect(() => {
    const applyHashFilters = () => {
      const next = readFiltersFromHash()
      setSearch(next.search)
      setDebouncedSearch(next.search)
      setStatus(next.status)
      setPriority(next.priority)
      setCategoryId(next.categoryId)
      setUnassignedOnly(next.unassignedOnly)
      setOverdueOnly(next.overdueOnly)
      setPage(1)
    }
    window.addEventListener('hashchange', applyHashFilters)
    return () => window.removeEventListener('hashchange', applyHashFilters)
  }, [])

  useEffect(() => {
    setSavedViews(readSavedViews(savedStorageKey))
    setSavedSelection('')
  }, [savedStorageKey])

  useEffect(() => {
    const params = new URLSearchParams()
    if (debouncedSearch) params.set('search', debouncedSearch)
    if (status) params.set('status', status)
    if (priority) params.set('priority', priority)
    if (categoryId) params.set('category_id', categoryId)
    if (unassignedOnly) params.set('unassigned_only', 'true')
    if (overdueOnly) params.set('overdue_only', 'true')
    const route = params.size > 0 ? `#/tickets?${params.toString()}` : '#/tickets'
    window.history.replaceState(
      window.history.state,
      '',
      `${window.location.pathname}${window.location.search}${route}`,
    )
  }, [debouncedSearch, status, priority, categoryId, unassignedOnly, overdueOnly])

  useEffect(() => {
    api
      .get<{ items: Category[] }>('/api/categories')
      .then((res) => setCategories(res.items))
      .catch(() => setCategories([]))
  }, [])

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    const params = new URLSearchParams()
    params.set('page', String(page))
    params.set('page_size', '10')
    if (debouncedSearch) params.set('search', debouncedSearch)
    if (status) params.set('status', status)
    if (priority) params.set('priority', priority)
    if (categoryId) params.set('category_id', categoryId)
    if (unassignedOnly) params.set('unassigned_only', 'true')
    if (overdueOnly) params.set('overdue_only', 'true')
    try {
      const result = await api.get<Page<Ticket>>(`/api/tickets?${params.toString()}`)
      setData(result)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load tickets')
    } finally {
      setLoading(false)
    }
  }, [page, debouncedSearch, status, priority, categoryId, unassignedOnly, overdueOnly])

  useEffect(() => {
    void load()
  }, [load])

  const categoryName = useMemo(() => {
    const map = new Map<number, string>()
    for (const category of categories) map.set(category.id, category.name)
    return map
  }, [categories])

  const resetFilters = () => {
    setSearch('')
    setDebouncedSearch('')
    setStatus('')
    setPriority('')
    setCategoryId('')
    setUnassignedOnly(false)
    setOverdueOnly(false)
    setPage(1)
  }

  const hasFilters = Boolean(search || status || priority || categoryId || unassignedOnly || overdueOnly)

  const currentFilters: HashFilters = {
    search: debouncedSearch,
    status,
    priority,
    categoryId,
    unassignedOnly,
    overdueOnly,
  }

  const saveCurrentView = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const name = saveName.trim()
    if (!name) return
    const next = [
      { id: crypto.randomUUID(), name, filters: currentFilters },
      ...savedViews.filter((view) => view.name.toLowerCase() !== name.toLowerCase()),
    ].slice(0, 12)
    setSavedViews(next)
    setSavedSelection(next[0].id)
    setSaveName('')
    setViewNotice(`Saved “${name}”.`)
    try {
      localStorage.setItem(savedStorageKey, JSON.stringify(next))
    } catch {
      setViewNotice('This view is available until you close the app, but could not be saved on this device.')
    }
  }

  const loadSavedView = (id: string) => {
    setSavedSelection(id)
    const selected = savedViews.find((view) => view.id === id)
    if (!selected) return
    setSearch(selected.filters.search)
    setDebouncedSearch(selected.filters.search)
    setStatus(selected.filters.status)
    setPriority(selected.filters.priority)
    setCategoryId(selected.filters.categoryId)
    setUnassignedOnly(selected.filters.unassignedOnly)
    setOverdueOnly(selected.filters.overdueOnly)
    setPage(1)
    setViewNotice(`Loaded “${selected.name}”.`)
  }

  const deleteSavedView = () => {
    const next = savedViews.filter((view) => view.id !== savedSelection)
    setSavedViews(next)
    setSavedSelection('')
    try {
      localStorage.setItem(savedStorageKey, JSON.stringify(next))
    } catch {
      // The saved view is already removed from this page.
    }
  }

  const copyShareLink = async () => {
    const params = new URLSearchParams()
    if (debouncedSearch) params.set('search', debouncedSearch)
    if (status) params.set('status', status)
    if (priority) params.set('priority', priority)
    if (categoryId) params.set('category_id', categoryId)
    if (unassignedOnly) params.set('unassigned_only', 'true')
    if (overdueOnly) params.set('overdue_only', 'true')
    const route = params.size > 0 ? `#/tickets?${params.toString()}` : '#/tickets'
    const url = `${window.location.origin}${window.location.pathname}${window.location.search}${route}`
    try {
      await navigator.clipboard.writeText(url)
      setViewNotice('Share link copied.')
    } catch {
      setViewNotice('Copy is unavailable in this browser. Copy the page address to share this view.')
    }
  }

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <h1>Tickets</h1>
          <p className="muted">Browse and filter support requests.</p>
        </div>
        <button className="btn btn-primary" onClick={() => navigate('/tickets/new')}>
          + New ticket
        </button>
      </div>

      <div className="card filters-card">
        <div className="filters-grid">
          <label className="field field-grow">
            <span>Search</span>
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Ticket code, title or description…"
            />
          </label>
          <label className="field">
            <span>Status</span>
            <select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}>
              <option value="">All statuses</option>
              {STATUS_OPTIONS.map((item) => (
                <option key={item} value={item}>{item.replace('_', ' ')}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Priority</span>
            <select value={priority} onChange={(e) => { setPriority(e.target.value); setPage(1) }}>
              <option value="">All priorities</option>
              {PRIORITY_OPTIONS.map((item) => (
                <option key={item} value={item}>{item}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Category</span>
            <select value={categoryId} onChange={(e) => { setCategoryId(e.target.value); setPage(1) }}>
              <option value="">All categories</option>
              {categories.map((category) => (
                <option key={category.id} value={String(category.id)}>{category.name}</option>
              ))}
            </select>
          </label>
          {!isEndUser && (
            <label className="checkbox filter-toggle">
              <input
                type="checkbox"
                checked={unassignedOnly}
                onChange={(event) => { setUnassignedOnly(event.target.checked); setPage(1) }}
              />
              Unassigned only
            </label>
          )}
          <label className="checkbox filter-toggle">
            <input
              type="checkbox"
              checked={overdueOnly}
              onChange={(event) => { setOverdueOnly(event.target.checked); setPage(1) }}
            />
            Overdue only
          </label>
          {hasFilters && (
            <button type="button" className="btn btn-ghost btn-sm filter-clear" onClick={resetFilters}>
              Clear filters
            </button>
          )}
        </div>
        <div className="saved-views">
          <form className="saved-view-form" onSubmit={saveCurrentView}>
            <label className="field">
              <span>Save current filters</span>
              <input
                value={saveName}
                onChange={(event) => setSaveName(event.target.value)}
                maxLength={50}
                placeholder="e.g. My overdue tickets"
              />
            </label>
            <button className="btn btn-secondary btn-sm" type="submit" disabled={!saveName.trim()}>
              Save view
            </button>
          </form>
          <div className="saved-view-actions">
            <label className="field">
              <span>Saved views</span>
              <select value={savedSelection} onChange={(event) => loadSavedView(event.target.value)}>
                <option value="">Choose a saved view…</option>
                {savedViews.map((view) => (
                  <option key={view.id} value={view.id}>{view.name}</option>
                ))}
              </select>
            </label>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => void copyShareLink()}>
              Copy share link
            </button>
            {savedSelection && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={deleteSavedView}>
                Delete saved view
              </button>
            )}
          </div>
          <p className="saved-view-notice" aria-live="polite">{viewNotice}</p>
        </div>
      </div>

      <ErrorBanner message={error} />

      <div className="card table-card">
        {loading ? (
          <Spinner label="Loading tickets…" />
        ) : !data || data.items.length === 0 ? (
          <EmptyState
            title={hasFilters ? 'No tickets match your filters' : 'No tickets yet'}
            hint={hasFilters ? 'Try adjusting or clearing the filters.' : 'Create the first ticket to get started.'}
          />
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Ticket #</th>
                    <th>Age</th>
                    <th>Title</th>
                    <th>Status</th>
                    <th>Priority</th>
                    <th>Category</th>
                    {!isEndUser && <th>Requester</th>}
                    <th>Assignee</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((ticket) => (
                    <tr
                      key={ticket.id}
                      className="clickable"
                      onClick={() => {
                        rememberTicket(ticket)
                        navigate(`/tickets/${ticket.id}`)
                      }}
                    >
                      <td>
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
                      <td className="cell-age">{formatAge(ticket.created_at)}</td>
                      <td className="cell-title">
                        <a
                          className="table-title-link"
                          href={`#/tickets/${ticket.id}`}
                          onClick={(event) => {
                            event.stopPropagation()
                            rememberTicket(ticket)
                          }}
                        >
                          {ticket.title}
                        </a>
                      </td>
                      <td><StatusBadge status={ticket.status} /></td>
                      <td><PriorityBadge priority={ticket.priority} /></td>
                      <td>{ticket.category_name ?? (ticket.category_id ? categoryName.get(ticket.category_id) : '—') ?? '—'}</td>
                      {!isEndUser && <td>{ticket.requester_name ?? '—'}</td>}
                      <td>{ticket.assigned_agent_name ?? <span className="muted">Unassigned</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="table-foot">
              <span className="muted">
                Showing {data.items.length} of {data.total} ticket{data.total === 1 ? '' : 's'}
              </span>
              <Pagination
                page={data.page}
                totalPages={data.total_pages}
                hasNext={data.has_next}
                hasPrevious={data.has_previous}
                onPage={setPage}
              />
            </div>
          </>
        )}
      </div>
    </div>
  )
}

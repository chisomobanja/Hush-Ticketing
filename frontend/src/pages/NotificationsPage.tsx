import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import type { Notification, Page } from '../types'
import { EmptyState, ErrorBanner, Pagination, Spinner, formatDateTime, navigate } from '../ui'

export function NotificationsPage() {
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Page<Notification> | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const result = await api.get<Page<Notification>>(
        `/api/notifications?page=${page}&page_size=15&unread_only=${unreadOnly}`,
      )
      setData(result)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load notifications')
    } finally {
      setLoading(false)
    }
  }, [page, unreadOnly])

  useEffect(() => {
    void load()
  }, [load])

  const notifyChanged = () => window.dispatchEvent(new Event('hush:notifications-updated'))

  const markRead = async (notification: Notification) => {
    if (notification.is_read) return
    setBusy(true)
    try {
      await api.post(`/api/notifications/${notification.id}/read`)
      notifyChanged()
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to mark notification as read')
    } finally {
      setBusy(false)
    }
  }

  const markAllRead = async () => {
    setBusy(true)
    try {
      await api.post('/api/notifications/read-all')
      notifyChanged()
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to mark all as read')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <h1>Notifications</h1>
          <p className="muted">Updates about your tickets and replies.</p>
        </div>
        <div className="action-row">
          <label className="checkbox">
            <input
              type="checkbox"
              checked={unreadOnly}
              onChange={(e) => {
                setUnreadOnly(e.target.checked)
                setPage(1)
              }}
            />
            Unread only
          </label>
          <button className="btn btn-secondary" disabled={busy} onClick={markAllRead}>
            Mark all as read
          </button>
        </div>
      </div>

      <ErrorBanner message={error} />

      <div className="card table-card">
        {loading ? (
          <Spinner label="Loading notifications…" />
        ) : !data || data.items.length === 0 ? (
          <EmptyState
            title={unreadOnly ? 'No unread notifications' : 'No notifications yet'}
            hint="You will be notified here when tickets are created, updated, or replied to."
          />
        ) : (
          <>
            <ul className="notification-list">
              {data.items.map((item) => (
                <li key={item.id} className={`notification-item${item.is_read ? '' : ' unread'}`}>
                  <div className="notification-body">
                    <div className="notification-title">
                      {!item.is_read && <span className="unread-dot" />}
                      <strong>{item.title}</strong>
                    </div>
                    <p>{item.message}</p>
                    <span className="muted">{formatDateTime(item.created_at)}</span>
                  </div>
                  <div className="notification-actions">
                    {item.ticket_id && (
                      <button
                        className="btn btn-ghost btn-sm"
                        onClick={() => navigate(`/tickets/${item.ticket_id}`)}
                      >
                        Open ticket
                      </button>
                    )}
                    {!item.is_read && (
                      <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => markRead(item)}>
                        Mark read
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
            <div className="table-foot">
              <span className="muted">
                {data.total} notification{data.total === 1 ? '' : 's'}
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

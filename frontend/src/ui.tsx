import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import type { Role, TicketPriority, TicketStatus } from './types'

export function navigate(path: string) {
  if (window.location.hash !== `#${path}`) {
    window.location.hash = path
  }
}

export function useHashPath(): string {
  const [path, setPath] = useState(() => window.location.hash.slice(1) || '/')
  useEffect(() => {
    const onChange = () => {
      setPath(window.location.hash.slice(1) || '/')
      window.scrollTo({ top: 0 })
    }
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return path
}

export function labelize(value: string): string {
  return value
    .split('_')
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
}

export function formatMinutes(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return '—'
  if (minutes < 60) return `${Math.round(minutes)} min`
  const hours = minutes / 60
  if (hours < 24) return `${hours.toFixed(1)} h`
  return `${(hours / 24).toFixed(1)} d`
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function formatAge(value: string | null | undefined, now: number = Date.now()): string {
  if (!value) return '—'
  const created = new Date(value).getTime()
  if (Number.isNaN(created)) return '—'
  const minutes = Math.max(0, Math.floor((now - created) / 60000))
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes} min`
  const hours = Math.floor(minutes / 60)
  const days = Math.floor(hours / 24)
  if (days >= 1) {
    const rest = hours % 24
    return rest > 0 ? `${days} d ${rest} h` : `${days} d`
  }
  return `${hours} h`
}

export function initialsOf(name: string | null | undefined): string {
  const parts = (name ?? '').trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return '?'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
}

export function StatusBadge({ status }: { status: TicketStatus }) {
  return <span className={`badge status-${status}`}>{labelize(status)}</span>
}

export function PriorityBadge({ priority }: { priority: TicketPriority }) {
  return <span className={`badge priority-${priority}`}>{labelize(priority)}</span>
}

export function RoleBadge({ role }: { role: Role }) {
  return <span className={`badge role-${role}`}>{labelize(role)}</span>
}

export function ErrorBanner({ message }: { message: string | null | undefined }) {
  if (!message) return null
  return <div className="alert alert-error">{message}</div>
}

export function SuccessBanner({ message }: { message: string | null | undefined }) {
  if (!message) return null
  return <div className="alert alert-success">{message}</div>
}

export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="spinner-wrap">
      <div className="spinner" />
      <span>{label}</span>
    </div>
  )
}

export function EmptyState({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="empty-state">
      <h3>{title}</h3>
      {hint && <p>{hint}</p>}
      {action}
    </div>
  )
}

interface PaginationProps {
  page: number
  totalPages: number
  hasNext: boolean
  hasPrevious: boolean
  onPage: (page: number) => void
}

export function Pagination({ page, totalPages, hasNext, hasPrevious, onPage }: PaginationProps) {
  if (totalPages <= 1) return null
  return (
    <div className="pagination">
      <button className="btn btn-ghost btn-sm" disabled={!hasPrevious} onClick={() => onPage(page - 1)}>
        ← Previous
      </button>
      <span className="muted">
        Page {page} of {totalPages}
      </span>
      <button className="btn btn-ghost btn-sm" disabled={!hasNext} onClick={() => onPage(page + 1)}>
        Next →
      </button>
    </div>
  )
}

export function StatCard({
  label,
  value,
  tone = 'default',
  onClick,
}: {
  label: string
  value: number | string
  tone?: 'default' | 'warn' | 'danger' | 'good' | 'info'
  onClick?: () => void
}) {
  const clickable = onClick ? ' stat-clickable' : ''
  return (
    <button
      type="button"
      className={`stat-card tone-${tone}${clickable}`}
      onClick={onClick}
      disabled={!onClick}
    >
      <span className="stat-value">{value}</span>
      <span className="stat-label">{label}</span>
    </button>
  )
}

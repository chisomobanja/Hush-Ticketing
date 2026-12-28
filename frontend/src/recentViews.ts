export interface RecentView {
  id: string
  ticket_code: string
  title: string
  viewed_at: number
}

const KEY = 'hush_recent_views'
const MAX = 4

export function getRecentViews(): RecentView[] {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed
      .filter(
        (item): item is RecentView =>
          Boolean(
            item &&
              typeof item === 'object' &&
              typeof (item as RecentView).id === 'string' &&
              typeof (item as RecentView).ticket_code === 'string',
          ),
      )
      .slice(0, MAX)
  } catch {
    return []
  }
}

export function rememberTicket(ticket: { id: string; ticket_code: string; title?: string | null }): void {
  try {
    const next: RecentView[] = [
      {
        id: ticket.id,
        ticket_code: ticket.ticket_code,
        title: ticket.title ?? '',
        viewed_at: Date.now(),
      },
      ...getRecentViews().filter((item) => item.id !== ticket.id),
    ].slice(0, MAX)
    localStorage.setItem(KEY, JSON.stringify(next))
    window.dispatchEvent(new Event('hush:recent-views-updated'))
  } catch {
    // Ignore storage failures (private mode or quota).
  }
}

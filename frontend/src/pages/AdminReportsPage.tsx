import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import type { AdminReport } from '../types'
import { EmptyState, ErrorBanner, Spinner, formatDateTime, formatMinutes } from '../ui'

export function AdminReportsPage() {
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [appliedFrom, setAppliedFrom] = useState('')
  const [appliedTo, setAppliedTo] = useState('')
  const [report, setReport] = useState<AdminReport | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [exporting, setExporting] = useState(false)

  const buildQuery = (from: string, to: string) => {
    const params = new URLSearchParams()
    if (from) params.set('date_from', new Date(`${from}T00:00:00`).toISOString())
    if (to) params.set('date_to', new Date(`${to}T23:59:59.999`).toISOString())
    return params.toString()
  }

  const load = useCallback(async (from: string, to: string) => {
    setLoading(true)
    setError(null)
    try {
      const query = buildQuery(from, to)
      const data = await api.get<AdminReport>(`/api/reports/admin${query ? `?${query}` : ''}`)
      setReport(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load report')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load('', '')
  }, [load])

  const onApply = (event: FormEvent) => {
    event.preventDefault()
    if (dateFrom && dateTo && dateFrom > dateTo) {
      setError('Start date must not be after end date.')
      return
    }
    setAppliedFrom(dateFrom)
    setAppliedTo(dateTo)
    void load(dateFrom, dateTo)
  }

  const onReset = () => {
    setDateFrom('')
    setDateTo('')
    setAppliedFrom('')
    setAppliedTo('')
    void load('', '')
  }

  const onExport = async () => {
    setExporting(true)
    setError(null)
    try {
      const query = buildQuery(appliedFrom, appliedTo)
      await api.download(
        `/api/reports/admin/export${query ? `?${query}` : ''}`,
        `hush-admin-report-${new Date().toISOString().slice(0, 10)}.csv`,
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed')
    } finally {
      setExporting(false)
    }
  }

  const maxCategory = Math.max(1, ...(report?.volume_by_category.map((row) => row.count) ?? [1]))
  const maxPriority = Math.max(1, ...(report?.volume_by_priority.map((row) => row.count) ?? [1]))

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <h1>Reports</h1>
          <p className="muted">Ticket volumes, response and resolution times, and agent performance.</p>
        </div>
        <button className="btn btn-secondary" disabled={exporting} onClick={onExport}>
          {exporting ? 'Exporting…' : 'Export CSV'}
        </button>
      </div>

      <form className="card filters-card" onSubmit={onApply}>
        <div className="filters-grid">
          <label className="field">
            <span>From date</span>
            <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          </label>
          <label className="field">
            <span>To date</span>
            <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
          </label>
          <div className="filter-actions">
            <button type="submit" className="btn btn-primary">Apply</button>
            {(appliedFrom || appliedTo) && (
              <button type="button" className="btn btn-ghost" onClick={onReset}>
                Reset
              </button>
            )}
          </div>
        </div>
      </form>

      <ErrorBanner message={error} />

      {loading ? (
        <Spinner label="Generating report…" />
      ) : !report ? (
        <EmptyState title="No report data" />
      ) : (
        <>
          <div className="stat-grid">
            <div className="stat-card tone-info">
              <span className="stat-value">{formatMinutes(report.average_first_response_minutes)}</span>
              <span className="stat-label">Average first response</span>
            </div>
            <div className="stat-card tone-good">
              <span className="stat-value">{formatMinutes(report.average_resolution_minutes)}</span>
              <span className="stat-label">Average resolution time</span>
            </div>
            <div className="stat-card">
              <span className="stat-value">
                {report.volume_by_category.reduce((sum, row) => sum + row.count, 0)}
              </span>
              <span className="stat-label">Tickets in range</span>
            </div>
          </div>

          <div className="report-grid">
            <div className="card stack">
              <div className="card-head">
                <h2>Volume by category</h2>
              </div>
              {report.volume_by_category.length === 0 ? (
                <p className="muted">No tickets in this range.</p>
              ) : (
                <div className="bar-list">
                  {report.volume_by_category.map((row) => (
                    <div className="bar-row" key={`${row.category_id ?? 'none'}-${row.category_name ?? 'none'}`}>
                      <div className="bar-label">
                        <span>{row.category_name ?? 'Uncategorized'}</span>
                        <strong>{row.count}</strong>
                      </div>
                      <div className="bar-track">
                        <div className="bar-fill" style={{ width: `${(row.count / maxCategory) * 100}%` }} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="card stack">
              <div className="card-head">
                <h2>Volume by priority</h2>
              </div>
              {report.volume_by_priority.length === 0 ? (
                <p className="muted">No tickets in this range.</p>
              ) : (
                <div className="bar-list">
                  {report.volume_by_priority.map((row) => (
                    <div className="bar-row" key={row.priority}>
                      <div className="bar-label">
                        <span className={`badge priority-${row.priority}`}>{row.priority}</span>
                        <strong>{row.count}</strong>
                      </div>
                      <div className="bar-track">
                        <div className={`bar-fill bar-${row.priority}`} style={{ width: `${(row.count / maxPriority) * 100}%` }} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="card table-card">
            <div className="card-head">
              <h2>Resolved tickets per agent</h2>
            </div>
            {report.resolved_per_agent.length === 0 ? (
              <p className="muted">No resolved tickets in this range.</p>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Agent</th>
                      <th>Resolved tickets</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.resolved_per_agent.map((row) => (
                      <tr key={row.agent_id}>
                        <td>{row.agent_name}</td>
                        <td>{row.resolved_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <p className="muted">Generated {formatDateTime(report.generated_at)}</p>
        </>
      )}
    </div>
  )
}

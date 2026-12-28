import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import type { Category, SlaPolicy } from '../types'
import {
  ErrorBanner,
  PriorityBadge,
  Spinner,
  SuccessBanner,
  formatDateTime,
  formatMinutes,
} from '../ui'

interface SlaDraft {
  first_response_minutes: string
  resolution_minutes: string
}

export function AdminCatalogPage() {
  const [categories, setCategories] = useState<Category[]>([])
  const [policies, setPolicies] = useState<SlaPolicy[]>([])
  const [drafts, setDrafts] = useState<Record<string, SlaDraft>>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const [newName, setNewName] = useState('')
  const [newDescription, setNewDescription] = useState('')
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editName, setEditName] = useState('')
  const [editDescription, setEditDescription] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [categoryRes, policyRes] = await Promise.all([
        api.get<{ items: Category[] }>('/api/categories'),
        api.get<{ items: SlaPolicy[] }>('/api/sla-policies'),
      ])
      setCategories(categoryRes.items)
      setPolicies(policyRes.items)
      const nextDrafts: Record<string, SlaDraft> = {}
      for (const policy of policyRes.items) {
        nextDrafts[policy.priority] = {
          first_response_minutes: String(policy.first_response_minutes),
          resolution_minutes: String(policy.resolution_minutes),
        }
      }
      setDrafts(nextDrafts)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load catalog')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const run = async (label: string, action: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await action()
      setNotice(label)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed')
    } finally {
      setBusy(false)
    }
  }

  const onCreateCategory = (event: FormEvent) => {
    event.preventDefault()
    void run('Category created', async () => {
      await api.post<Category>('/api/categories', {
        name: newName.trim(),
        description: newDescription.trim() || null,
      })
      setNewName('')
      setNewDescription('')
    })
  }

  const startEdit = (category: Category) => {
    setEditingId(category.id)
    setEditName(category.name)
    setEditDescription(category.description ?? '')
  }

  const saveEdit = (category: Category) => {
    void run(`Category "${editName.trim()}" updated`, async () => {
      await api.patch<Category>(`/api/categories/${category.id}`, {
        name: editName.trim(),
        description: editDescription.trim() || null,
      })
      setEditingId(null)
    })
  }

  const toggleCategory = (category: Category) => {
    void run(`Category ${category.is_active ? 'deactivated' : 'activated'}`, () =>
      api.patch<Category>(`/api/categories/${category.id}`, { is_active: !category.is_active }),
    )
  }

  const savePolicy = (policy: SlaPolicy) => {
    const draft = drafts[policy.priority]
    if (!draft) return
    const first = Number(draft.first_response_minutes)
    const resolution = Number(draft.resolution_minutes)
    if (!Number.isInteger(first) || first <= 0 || !Number.isInteger(resolution) || resolution <= 0) {
      setError('SLA minutes must be positive integers.')
      return
    }
    void run(`${policy.priority} SLA policy updated`, () =>
      api.put<SlaPolicy>(`/api/sla-policies/${policy.priority}`, {
        first_response_minutes: first,
        resolution_minutes: resolution,
      }),
    )
  }

  if (loading) return <Spinner label="Loading catalog…" />

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <h1>Categories &amp; SLA policies</h1>
          <p className="muted">Manage ticket categories and response/resolution targets per priority.</p>
        </div>
      </div>

      <ErrorBanner message={error} />
      <SuccessBanner message={notice} />

      <div className="card">
        <div className="card-head">
          <h2>Categories</h2>
          <span className="muted">{categories.length} total</span>
        </div>
        <form className="inline-form" onSubmit={onCreateCategory}>
          <label className="field field-grow">
            <span>New category name</span>
            <input value={newName} onChange={(e) => setNewName(e.target.value)} required maxLength={80} placeholder="e.g. Network" />
          </label>
          <label className="field field-grow">
            <span>Description</span>
            <input value={newDescription} onChange={(e) => setNewDescription(e.target.value)} placeholder="Optional description" />
          </label>
          <button type="submit" className="btn btn-primary" disabled={busy || !newName.trim()}>
            Add category
          </button>
        </form>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Description</th>
                <th>Status</th>
                <th>Created</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {categories.map((category) => (
                <tr key={category.id}>
                  <td>
                    {editingId === category.id ? (
                      <input value={editName} onChange={(e) => setEditName(e.target.value)} maxLength={80} />
                    ) : (
                      category.name
                    )}
                  </td>
                  <td>
                    {editingId === category.id ? (
                      <input
                        value={editDescription}
                        onChange={(e) => setEditDescription(e.target.value)}
                        placeholder="Description"
                      />
                    ) : (
                      category.description ?? <span className="muted">—</span>
                    )}
                  </td>
                  <td>
                    <span className={`badge ${category.is_active ? 'status-resolved' : 'badge-neutral'}`}>
                      {category.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  <td className="muted">{formatDateTime(category.created_at)}</td>
                  <td className="cell-actions">
                    {editingId === category.id ? (
                      <>
                        <button className="btn btn-primary btn-sm" disabled={busy} onClick={() => saveEdit(category)}>
                          Save
                        </button>
                        <button className="btn btn-ghost btn-sm" onClick={() => setEditingId(null)}>
                          Cancel
                        </button>
                      </>
                    ) : (
                      <>
                        <button className="btn btn-ghost btn-sm" onClick={() => startEdit(category)}>
                          Edit
                        </button>
                        <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => toggleCategory(category)}>
                          {category.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card table-card">
        <div className="card-head">
          <h2>SLA policies</h2>
        </div>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Priority</th>
                <th>First response (minutes)</th>
                <th>Resolution target (minutes)</th>
                <th>Current targets</th>
                <th>Updated</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {policies.map((policy) => {
                const draft = drafts[policy.priority] ?? {
                  first_response_minutes: String(policy.first_response_minutes),
                  resolution_minutes: String(policy.resolution_minutes),
                }
                const dirty =
                  draft.first_response_minutes !== String(policy.first_response_minutes) ||
                  draft.resolution_minutes !== String(policy.resolution_minutes)
                return (
                  <tr key={policy.priority}>
                    <td><PriorityBadge priority={policy.priority} /></td>
                    <td>
                      <input
                        type="number"
                        min={1}
                        className="input-sm"
                        value={draft.first_response_minutes}
                        onChange={(e) =>
                          setDrafts((current) => ({
                            ...current,
                            [policy.priority]: { ...draft, first_response_minutes: e.target.value },
                          }))
                        }
                      />
                    </td>
                    <td>
                      <input
                        type="number"
                        min={1}
                        className="input-sm"
                        value={draft.resolution_minutes}
                        onChange={(e) =>
                          setDrafts((current) => ({
                            ...current,
                            [policy.priority]: { ...draft, resolution_minutes: e.target.value },
                          }))
                        }
                      />
                    </td>
                    <td className="muted">
                      {formatMinutes(policy.first_response_minutes)} / {formatMinutes(policy.resolution_minutes)}
                    </td>
                    <td className="muted">{formatDateTime(policy.updated_at)}</td>
                    <td>
                      <button
                        className="btn btn-primary btn-sm"
                        disabled={busy || !dirty}
                        onClick={() => savePolicy(policy)}
                      >
                        Save
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

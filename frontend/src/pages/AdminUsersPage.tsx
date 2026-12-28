import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import type { Page, Role, User } from '../types'
import {
  EmptyState,
  ErrorBanner,
  Pagination,
  RoleBadge,
  Spinner,
  SuccessBanner,
  formatDate,
  labelize,
} from '../ui'

const ROLES: Role[] = ['end_user', 'agent', 'admin']

export function AdminUsersPage() {
  const { user: me } = useAuth()
  const [roleFilter, setRoleFilter] = useState('')
  const [activeFilter, setActiveFilter] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Page<User> | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [department, setDepartment] = useState('')
  const [role, setRole] = useState<Role>('end_user')
  const [showCreate, setShowCreate] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    const params = new URLSearchParams({ page: String(page), page_size: '10' })
    if (roleFilter) params.set('role', roleFilter)
    if (activeFilter) params.set('is_active', activeFilter)
    try {
      const result = await api.get<Page<User>>(`/api/users?${params.toString()}`)
      setData(result)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load users')
    } finally {
      setLoading(false)
    }
  }, [page, roleFilter, activeFilter])

  useEffect(() => {
    void load()
  }, [load])

  const onCreate = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await api.post<User>('/api/users', {
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        department: department.trim() || null,
        role,
      })
      setNotice(`User ${email.trim()} created`)
      setFullName('')
      setEmail('')
      setPassword('')
      setDepartment('')
      setRole('end_user')
      setShowCreate(false)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create user')
    } finally {
      setBusy(false)
    }
  }

  const updateUser = async (target: User, patch: { role?: Role; is_active?: boolean }, label: string) => {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await api.patch<User>(`/api/users/${target.id}`, patch)
      setNotice(label)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update user')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <h1>User management</h1>
          <p className="muted">Create accounts and manage roles and activation.</p>
        </div>
        <button className="btn btn-primary" onClick={() => setShowCreate((value) => !value)}>
          {showCreate ? 'Close form' : '+ New user'}
        </button>
      </div>

      <ErrorBanner message={error} />
      <SuccessBanner message={notice} />

      {showCreate && (
        <form className="card stack" onSubmit={onCreate}>
          <h2>Create user</h2>
          <div className="form-row">
            <label className="field">
              <span>Full name</span>
              <input value={fullName} onChange={(e) => setFullName(e.target.value)} required minLength={2} maxLength={120} />
            </label>
            <label className="field">
              <span>Email</span>
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </label>
          </div>
          <div className="form-row">
            <label className="field">
              <span>Password</span>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={8}
                maxLength={128}
              />
            </label>
            <label className="field">
              <span>Department</span>
              <input value={department} onChange={(e) => setDepartment(e.target.value)} maxLength={100} />
            </label>
            <label className="field">
              <span>Role</span>
              <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
                {ROLES.map((item) => (
                  <option key={item} value={item}>{labelize(item)}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="form-actions">
            <button type="button" className="btn btn-ghost" onClick={() => setShowCreate(false)}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              Create user
            </button>
          </div>
        </form>
      )}

      <div className="card filters-card">
        <div className="filters-grid">
          <label className="field">
            <span>Role</span>
            <select value={roleFilter} onChange={(e) => { setRoleFilter(e.target.value); setPage(1) }}>
              <option value="">All roles</option>
              {ROLES.map((item) => (
                <option key={item} value={item}>{labelize(item)}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Status</span>
            <select value={activeFilter} onChange={(e) => { setActiveFilter(e.target.value); setPage(1) }}>
              <option value="">All</option>
              <option value="true">Active</option>
              <option value="false">Inactive</option>
            </select>
          </label>
        </div>
      </div>

      <div className="card table-card">
        {loading ? (
          <Spinner label="Loading users…" />
        ) : !data || data.items.length === 0 ? (
          <EmptyState title="No users found" hint="Try a different filter or create a new user." />
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Email</th>
                    <th>Role</th>
                    <th>Department</th>
                    <th>Status</th>
                    <th>Created</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((item) => {
                    const isSelf = item.id === me?.id
                    return (
                      <tr key={item.id}>
                        <td>
                          {item.full_name} {isSelf && <span className="badge badge-neutral">You</span>}
                        </td>
                        <td>{item.email}</td>
                        <td>
                          {isSelf ? (
                            <RoleBadge role={item.role} />
                          ) : (
                            <select
                              className="select-sm"
                              value={item.role}
                              disabled={busy}
                              onChange={(e) =>
                                void updateUser(
                                  item,
                                  { role: e.target.value as Role },
                                  `${item.full_name} is now ${labelize(e.target.value)}`,
                                )
                              }
                            >
                              {ROLES.map((r) => (
                                <option key={r} value={r}>{labelize(r)}</option>
                              ))}
                            </select>
                          )}
                        </td>
                        <td>{item.department ?? '—'}</td>
                        <td>
                          <span className={`badge ${item.is_active ? 'status-resolved' : 'badge-neutral'}`}>
                            {item.is_active ? 'Active' : 'Inactive'}
                          </span>
                        </td>
                        <td className="muted">{formatDate(item.created_at)}</td>
                        <td>
                          {!isSelf && (
                            <button
                              className="btn btn-ghost btn-sm"
                              disabled={busy}
                              onClick={() =>
                                void updateUser(
                                  item,
                                  { is_active: !item.is_active },
                                  `${item.full_name} ${item.is_active ? 'deactivated' : 'activated'}`,
                                )
                              }
                            >
                              {item.is_active ? 'Deactivate' : 'Activate'}
                            </button>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <div className="table-foot">
              <span className="muted">{data.total} user{data.total === 1 ? '' : 's'}</span>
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

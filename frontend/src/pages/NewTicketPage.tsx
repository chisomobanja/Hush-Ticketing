import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import type { Category, Ticket } from '../types'
import { ErrorBanner, Spinner, formatBytes, navigate } from '../ui'

const ALLOWED_EXTENSIONS = '.jpg,.jpeg,.png,.gif,.webp,.bmp,.pdf,.txt,.log'

export function NewTicketPage() {
  const [categories, setCategories] = useState<Category[]>([])
  const [loading, setLoading] = useState(true)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const [priority, setPriority] = useState('medium')
  const [files, setFiles] = useState<File[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState<Ticket | null>(null)

  useEffect(() => {
    api
      .get<{ items: Category[] }>('/api/categories?active_only=true')
      .then((res) => {
        setCategories(res.items)
        if (res.items.length > 0) setCategoryId(String(res.items[0].id))
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load categories'))
      .finally(() => setLoading(false))
  }, [])

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault()
    setError(null)
    setCreated(null)
    if (!categoryId) {
      setError('Please choose a category.')
      return
    }
    setBusy(true)
    try {
      const ticket = await api.post<Ticket>('/api/tickets', {
        title: title.trim(),
        description: description.trim(),
        category_id: Number(categoryId),
        priority,
      })
      setCreated(ticket)
      const failures: string[] = []
      for (const file of files) {
        const form = new FormData()
        form.append('file', file, file.name)
        try {
          await api.upload(`/api/tickets/${ticket.id}/attachments`, form)
        } catch (err) {
          failures.push(`${file.name}: ${err instanceof Error ? err.message : 'upload failed'}`)
        }
      }
      if (failures.length > 0) {
        setError(`Ticket ${ticket.ticket_code} was created, but some attachments failed: ${failures.join('; ')}`)
        setBusy(false)
        return
      }
      navigate(`/tickets/${ticket.id}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create ticket')
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <Spinner label="Loading form…" />

  return (
    <div className="stack-lg narrow-page">
      <div className="page-head">
        <div>
          <h1>New support ticket</h1>
          <p className="muted">Describe the issue and we will route it to the right team.</p>
        </div>
        <button className="btn btn-ghost" onClick={() => navigate('/tickets')}>
          ← Back to tickets
        </button>
      </div>

      <form className="card stack" onSubmit={onSubmit}>
        <ErrorBanner message={error} />
        {created && (
          <div className="alert alert-info">
            <span>
              Ticket <strong>{created.ticket_code}</strong> was created.
            </span>
            <button type="button" className="link-btn" onClick={() => navigate(`/tickets/${created.id}`)}>
              Open ticket →
            </button>
          </div>
        )}

        <label className="field">
          <span>Title</span>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
            maxLength={200}
            placeholder="Short summary of the issue"
          />
        </label>

        <label className="field">
          <span>Description</span>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            required
            rows={7}
            placeholder="What happened? Include error messages, steps to reproduce, and any details that may help."
          />
        </label>

        <div className="form-row">
          <label className="field">
            <span>Category</span>
            <select value={categoryId} onChange={(e) => setCategoryId(e.target.value)} required>
              {categories.length === 0 && <option value="">No categories available</option>}
              {categories.map((category) => (
                <option key={category.id} value={String(category.id)}>
                  {category.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Priority</span>
            <select value={priority} onChange={(e) => setPriority(e.target.value)}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
          </label>
        </div>

        <label className="field">
          <span>Attachments (optional)</span>
          <input
            type="file"
            multiple
            accept={ALLOWED_EXTENSIONS}
            onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
          />
          <small className="muted">
            Images, PDF, TXT or LOG files up to 10 MB each.
          </small>
        </label>
        {files.length > 0 && (
          <ul className="file-list">
            {files.map((file) => (
              <li key={`${file.name}-${file.size}`}>
                <span>{file.name}</span>
                <span className="muted">{formatBytes(file.size)}</span>
                <button
                  type="button"
                  className="link-btn danger"
                  onClick={() => setFiles((current) => current.filter((item) => item !== file))}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}

        <div className="form-actions">
          <button type="button" className="btn btn-ghost" onClick={() => navigate('/tickets')}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy || categories.length === 0}>
            {busy ? 'Submitting…' : 'Submit ticket'}
          </button>
        </div>
      </form>
    </div>
  )
}

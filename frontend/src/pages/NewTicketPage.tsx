import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api'
import type { Category, Page, Ticket } from '../types'
import { ErrorBanner, Spinner, formatBytes, navigate } from '../ui'

const ALLOWED_EXTENSIONS = '.jpg,.jpeg,.png,.gif,.webp,.bmp,.pdf,.txt,.log'
const MAX_FILE_SIZE = 10 * 1024 * 1024

function detailPrompts(categoryName: string) {
  const category = categoryName.toLowerCase()
  if (/network|internet|wi.?fi|vpn/.test(category)) {
    return ['Where is the connection affected?', 'Does this affect anyone else?']
  }
  if (/email|outlook|mail/.test(category)) {
    return ['Which mailbox or email app is affected?', 'Does the issue happen on web and desktop?']
  }
  if (/account|password|access|login/.test(category)) {
    return ['Which system or resource do you need?', 'What error do you see when you sign in?']
  }
  if (/printer|print/.test(category)) {
    return ['Which printer and location?', 'Can other people print to it?']
  }
  if (/computer|laptop|device|hardware/.test(category)) {
    return ['Which device is affected?', 'What were you doing when this started?']
  }
  return ['What system, device, or location is affected?', 'What have you already tried?']
}

export function NewTicketPage() {
  const [categories, setCategories] = useState<Category[]>([])
  const [loading, setLoading] = useState(true)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [impact, setImpact] = useState('Just me')
  const [detailOne, setDetailOne] = useState('')
  const [detailTwo, setDetailTwo] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const [priority, setPriority] = useState('medium')
  const [files, setFiles] = useState<File[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState<Ticket | null>(null)
  const [similarTickets, setSimilarTickets] = useState<Ticket[]>([])
  const [dragging, setDragging] = useState(false)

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

  useEffect(() => {
    const query = title.trim()
    setSimilarTickets([])
    if (query.length < 4) return
    let cancelled = false
    const timer = window.setTimeout(() => {
      const params = new URLSearchParams({ search: query, page: '1', page_size: '5' })
      void api
        .get<Page<Ticket>>(`/api/tickets?${params.toString()}`)
        .then((result) => {
          if (!cancelled) setSimilarTickets(result.items.slice(0, 4))
        })
        .catch(() => {
          if (!cancelled) setSimilarTickets([])
        })
    }, 450)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [title])

  const addFiles = (incoming: File[]) => {
    const tooLarge = incoming.filter((file) => file.size > MAX_FILE_SIZE)
    if (tooLarge.length > 0) {
      setError(`Each attachment must be 10 MB or smaller: ${tooLarge.map((file) => file.name).join(', ')}`)
    }
    const valid = incoming.filter((file) => file.size <= MAX_FILE_SIZE)
    setFiles((current) => {
      const next = [...current]
      for (const file of valid) {
        if (!next.some((item) => item.name === file.name && item.size === file.size)) next.push(file)
      }
      return next
    })
  }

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
      const category = categories.find((item) => String(item.id) === categoryId)
      const prompts = detailPrompts(category?.name ?? '')
      const extraDetails = [
        `Impact: ${impact}`,
        detailOne.trim() ? `${prompts[0]}: ${detailOne.trim()}` : '',
        detailTwo.trim() ? `${prompts[1]}: ${detailTwo.trim()}` : '',
      ].filter(Boolean)
      const ticket = await api.post<Ticket>('/api/tickets', {
        title: title.trim(),
        description: `${description.trim()}\n\nAdditional details:\n${extraDetails.join('\n')}`,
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

      {(() => {
        const selectedCategory = categories.find((item) => String(item.id) === categoryId)
        const prompts = detailPrompts(selectedCategory?.name ?? '')
        return (
          <>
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
        {similarTickets.length > 0 && (
          <section className="similar-tickets" aria-label="Possibly related tickets">
            <div>
              <strong>These tickets may be related</strong>
              <p className="muted">Check for an existing request before submitting a duplicate.</p>
            </div>
            <ul>
              {similarTickets.map((ticket) => (
                <li key={ticket.id}>
                  <a href={`#/tickets/${ticket.id}`} onClick={() => navigate(`/tickets/${ticket.id}`)}>
                    <span className="mono">{ticket.ticket_code}</span> {ticket.title}
                  </a>
                  <span className="muted">{ticket.status.replace('_', ' ')}</span>
                </li>
              ))}
            </ul>
          </section>
        )}

        <label className="field">
          <span>What is happening?</span>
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
            {selectedCategory?.description && <small className="muted">{selectedCategory.description}</small>}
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

        <div className="form-row">
          <label className="field">
            <span>Who is affected?</span>
            <select value={impact} onChange={(event) => setImpact(event.target.value)}>
              <option>Just me</option>
              <option>My team</option>
              <option>Several teams</option>
              <option>Most of the organization</option>
            </select>
          </label>
          <label className="field field-grow">
            <span>{prompts[0]}</span>
            <input value={detailOne} onChange={(event) => setDetailOne(event.target.value)} maxLength={300} />
          </label>
          <label className="field field-grow">
            <span>{prompts[1]}</span>
            <input value={detailTwo} onChange={(event) => setDetailTwo(event.target.value)} maxLength={300} />
          </label>
        </div>

        <label className="field">
          <span>Attachments (optional)</span>
          <span
            className={`upload-dropzone${dragging ? ' dragging' : ''}`}
            onDragOver={(event) => { event.preventDefault(); setDragging(true) }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault()
              setDragging(false)
              addFiles(Array.from(event.dataTransfer.files))
            }}
          >
            <span>Drop files here or choose them from your device.</span>
            <input
              type="file"
              multiple
              accept={ALLOWED_EXTENSIONS}
              aria-label="Choose ticket attachments"
              onChange={(event) => {
                addFiles(Array.from(event.target.files ?? []))
                event.target.value = ''
              }}
            />
          </span>
          <small className="muted">
            Images, PDF, TXT or LOG files up to 10 MB each. Files are checked before upload.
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
          </>
        )
      })()}
    </div>
  )
}

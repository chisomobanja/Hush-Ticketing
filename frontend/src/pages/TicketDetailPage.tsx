import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api, fileUrl } from '../api'
import { useAuth } from '../auth'
import { rememberTicket } from '../recentViews'
import type {
  Attachment,
  Category,
  Comment,
  HistoryEntry,
  Page,
  Ticket,
  TicketActionResponse,
  User,
} from '../types'
import {
  ErrorBanner,
  PriorityBadge,
  Spinner,
  StatusBadge,
  SuccessBanner,
  formatBytes,
  formatDateTime,
  labelize,
  navigate,
} from '../ui'

const ALLOWED_EXTENSIONS = '.jpg,.jpeg,.png,.gif,.webp,.bmp,.pdf,.txt,.log'

const ACTION_LABELS: Record<string, string> = {
  start: 'Start Work',
  mark_pending: 'Mark Pending',
  resume: 'Resume Work',
  resolve: 'Resolve Ticket',
  close: 'Close Ticket',
  reopen: 'Reopen Ticket',
  confirm_resolution: 'Confirm Fixed & Close',
}

const ACTION_STYLES: Record<string, string> = {
  resolve: 'btn-primary',
  confirm_resolution: 'btn-primary',
  close: 'btn-primary',
  reopen: 'btn-secondary',
  start: 'btn-primary',
  resume: 'btn-primary',
  mark_pending: 'btn-secondary',
}

function StarDisplay({ value }: { value: number }) {
  return (
    <span className="stars" aria-label={`${value} out of 5`}>
      {'★'.repeat(value)}
      <span className="star-dim">{'★'.repeat(Math.max(0, 5 - value))}</span>
    </span>
  )
}

export function TicketDetailPage({ ticketId }: { ticketId: string }) {
  const { user } = useAuth()
  const [ticket, setTicket] = useState<Ticket | null>(null)
  const [actions, setActions] = useState<string[]>([])
  const [comments, setComments] = useState<Comment[]>([])
  const [attachments, setAttachments] = useState<Attachment[]>([])
  const [history, setHistory] = useState<HistoryEntry[]>([])
  const [categories, setCategories] = useState<Category[]>([])
  const [staff, setStaff] = useState<User[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const [commentBody, setCommentBody] = useState('')
  const [commentInternal, setCommentInternal] = useState(false)
  const [commentFiles, setCommentFiles] = useState<File[]>([])
  const [attachmentFile, setAttachmentFile] = useState<File | null>(null)
  const [assignAgentId, setAssignAgentId] = useState('')
  const [editPriority, setEditPriority] = useState('')
  const [editCategoryId, setEditCategoryId] = useState('')
  const [rating, setRating] = useState(0)
  const [feedback, setFeedback] = useState('')

  const isSupport = user?.role === 'agent' || user?.role === 'admin'
  const isAdmin = user?.role === 'admin'
  const isRequester = Boolean(user && ticket && user.id === ticket.requester_id)

  const load = useCallback(
    async (initial: boolean) => {
      if (initial) setLoading(true)
      setError(null)
      try {
        const ticketData = await api.get<Ticket>(`/api/tickets/${ticketId}`)
        const [actionsRes, commentsRes, attachmentsRes, historyRes, categoriesRes] = await Promise.all([
          api.get<TicketActionResponse>(`/api/tickets/${ticketId}/actions`),
          api.get<Page<Comment>>(`/api/tickets/${ticketId}/comments?page=1&page_size=100`),
          api.get<{ items: Attachment[] }>(`/api/tickets/${ticketId}/attachments`),
          api.get<Page<HistoryEntry>>(`/api/tickets/${ticketId}/history?page=1&page_size=50`),
          api.get<{ items: Category[] }>('/api/categories'),
        ])
        setTicket(ticketData)
        rememberTicket(ticketData)
        setActions(actionsRes.actions)
        setComments(commentsRes.items)
        setAttachments(attachmentsRes.items)
        setHistory(historyRes.items)
        setCategories(categoriesRes.items)
        setEditPriority(ticketData.priority)
        setEditCategoryId(ticketData.category_id ? String(ticketData.category_id) : '')
        if (user?.role === 'admin') {
          const [agentsPage, adminsPage] = await Promise.all([
            api.get<Page<User>>('/api/users?role=agent&is_active=true&page_size=100'),
            api.get<Page<User>>('/api/users?role=admin&is_active=true&page_size=100'),
          ])
          setStaff([...agentsPage.items, ...adminsPage.items])
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load ticket')
      } finally {
        if (initial) setLoading(false)
      }
    },
    [ticketId, user?.role],
  )

  useEffect(() => {
    void load(true)
  }, [load])

  const refresh = async () => {
    await load(false)
  }

  const uploadFiles = async (files: File[], commentId?: string): Promise<string[]> => {
    const failures: string[] = []
    for (const file of files) {
      const form = new FormData()
      form.append('file', file, file.name)
      if (commentId) form.append('comment_id', commentId)
      try {
        await api.upload(`/api/tickets/${ticketId}/attachments`, form)
      } catch (err) {
        failures.push(`${file.name}: ${err instanceof Error ? err.message : 'upload failed'}`)
      }
    }
    return failures
  }

  const runAction = async (label: string, action: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await action()
      setNotice(label)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed')
    } finally {
      setBusy(false)
    }
  }

  const onStatusAction = (action: string) => {
    const calls: Record<string, () => Promise<unknown>> = {
      start: () => api.patch(`/api/tickets/${ticketId}/status`, { status: 'in_progress' }),
      mark_pending: () => api.patch(`/api/tickets/${ticketId}/status`, { status: 'pending' }),
      resume: () => api.patch(`/api/tickets/${ticketId}/status`, { status: 'in_progress' }),
      resolve: () => api.post(`/api/tickets/${ticketId}/resolve`),
      close: () => api.post(`/api/tickets/${ticketId}/close`),
      reopen: () => api.post(`/api/tickets/${ticketId}/reopen`),
      confirm_resolution: () => api.post(`/api/tickets/${ticketId}/confirm-resolution`),
    }
    const call = calls[action]
    if (!call) return
    void runAction(`${ACTION_LABELS[action] ?? labelize(action)} — done`, call)
  }

  const onClaim = () => void runAction('Ticket claimed', () => api.post(`/api/tickets/${ticketId}/claim`))

  const onAssign = (event: FormEvent) => {
    event.preventDefault()
    if (!assignAgentId) {
      setError('Select an agent to assign the ticket to.')
      return
    }
    void runAction('Ticket assigned', () =>
      api.post(`/api/tickets/${ticketId}/assign`, { agent_id: assignAgentId }),
    )
  }

  const onUpdateTicket = (event: FormEvent) => {
    event.preventDefault()
    void runAction('Ticket updated', () =>
      api.patch(`/api/tickets/${ticketId}`, {
        priority: editPriority,
        category_id: editCategoryId ? Number(editCategoryId) : undefined,
      }),
    )
  }

  const onAddComment = async (event: FormEvent) => {
    event.preventDefault()
    if (!commentBody.trim()) {
      setError('Comment cannot be empty.')
      return
    }
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const created = await api.post<Comment>(`/api/tickets/${ticketId}/comments`, {
        body: commentBody.trim(),
        is_internal: isSupport ? commentInternal : false,
      })
      let uploadFailures: string[] = []
      if (commentFiles.length > 0) {
        uploadFailures = await uploadFiles(commentFiles, created.id)
      }
      setCommentBody('')
      setCommentInternal(false)
      setCommentFiles([])
      if (uploadFailures.length > 0) {
        setError(`Comment posted, but some attachments failed: ${uploadFailures.join('; ')}`)
      } else {
        setNotice('Comment posted')
      }
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to post comment')
    } finally {
      setBusy(false)
    }
  }

  const onUploadAttachment = async () => {
    if (!attachmentFile) return
    setBusy(true)
    setError(null)
    setNotice(null)
    const failures = await uploadFiles([attachmentFile])
    if (failures.length > 0) {
      setError(`Upload failed: ${failures.join('; ')}`)
    } else {
      setAttachmentFile(null)
      setNotice('Attachment uploaded')
    }
    await refresh()
    setBusy(false)
  }

  const onRate = async (event: FormEvent) => {
    event.preventDefault()
    if (rating < 1) {
      setError('Choose a rating between 1 and 5 stars.')
      return
    }
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await api.post(`/api/tickets/${ticketId}/rate`, { rating, feedback: feedback.trim() || null })
      setNotice('Thank you for your feedback!')
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit rating')
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <Spinner label="Loading ticket…" />
  if (!ticket) {
    return (
      <div className="stack">
        <ErrorBanner message={error ?? 'Ticket not found.'} />
        <button className="btn btn-ghost" onClick={() => navigate('/tickets')}>
          ← Back to tickets
        </button>
      </div>
    )
  }

  const isOverdue =
    ticket.due_at !== null &&
    new Date(ticket.due_at).getTime() < Date.now() &&
    ['open', 'in_progress', 'pending'].includes(ticket.status)
  const isOpenForChanges = ticket.status !== 'resolved' && ticket.status !== 'closed'
  const canEdit = isSupport && isOpenForChanges
  const canUpload = ticket.status !== 'closed'
  const canAssign = isAdmin && isOpenForChanges
  const canClaim = isSupport && !ticket.assigned_agent_id && isOpenForChanges
  const commentAttachmentMap = new Map<string, Attachment[]>()
  for (const attachment of attachments) {
    if (attachment.comment_id) {
      const list = commentAttachmentMap.get(attachment.comment_id) ?? []
      list.push(attachment)
      commentAttachmentMap.set(attachment.comment_id, list)
    }
  }
  const ticketLevelAttachments = attachments.filter((item) => !item.comment_id)

  return (
    <div className="stack-lg">
      <div className="page-head">
        <div>
          <button className="link-btn" onClick={() => navigate('/tickets')}>
            ← All tickets
          </button>
          <h1 className="ticket-heading">
            <span className="mono muted">{ticket.ticket_code}</span> {ticket.title}
          </h1>
          <div className="badge-row">
            <StatusBadge status={ticket.status} />
            <PriorityBadge priority={ticket.priority} />
            {isOverdue && <span className="badge badge-overdue">Overdue</span>}
            {ticket.satisfaction_rating !== null && <StarDisplay value={ticket.satisfaction_rating} />}
          </div>
        </div>
      </div>

      <ErrorBanner message={error} />
      <SuccessBanner message={notice} />

      <div className="detail-grid">
        <div className="stack-lg">
          <div className="card">
            <div className="card-head">
              <h2>Description</h2>
            </div>
            <p className="prewrap">{ticket.description}</p>

            <dl className="meta-grid">
              <div><dt>Requester</dt><dd>{ticket.requester_name ?? '—'}</dd></div>
              <div><dt>Assigned to</dt><dd>{ticket.assigned_agent_name ?? 'Unassigned'}</dd></div>
              <div><dt>Category</dt><dd>{ticket.category_name ?? '—'}</dd></div>
              <div><dt>Created</dt><dd>{formatDateTime(ticket.created_at)}</dd></div>
              <div><dt>SLA due</dt><dd>{formatDateTime(ticket.due_at)}</dd></div>
              <div><dt>First response</dt><dd>{formatDateTime(ticket.first_responded_at)}</dd></div>
              {ticket.resolved_at && <div><dt>Resolved</dt><dd>{formatDateTime(ticket.resolved_at)}</dd></div>}
              {ticket.closed_at && <div><dt>Closed</dt><dd>{formatDateTime(ticket.closed_at)}</dd></div>}
            </dl>
          </div>

          {(isSupport || isRequester) && (
            <div className="card stack">
              <div className="card-head">
                <h2>Actions</h2>
              </div>
              {actions.length === 0 && !canClaim && !canAssign && !canEdit && (
                <p className="muted">No actions are available for you on this ticket right now.</p>
              )}
              {actions.length > 0 && (
                <div className="action-row">
                  {actions.map((action) => (
                    <button
                      key={action}
                      className={`btn ${ACTION_STYLES[action] ?? 'btn-secondary'}`}
                      disabled={busy}
                      onClick={() => onStatusAction(action)}
                    >
                      {ACTION_LABELS[action] ?? labelize(action)}
                    </button>
                  ))}
                </div>
              )}

              {canClaim && (
                <div>
                  <button className="btn btn-primary" disabled={busy} onClick={onClaim}>
                    Claim Ticket
                  </button>
                </div>
              )}

              {canAssign && (
                <form className="inline-form" onSubmit={onAssign}>
                  <label className="field field-grow">
                    <span>{ticket.assigned_agent_id ? 'Reassign to' : 'Assign to'}</span>
                    <select value={assignAgentId} onChange={(e) => setAssignAgentId(e.target.value)}>
                      <option value="">Select staff member…</option>
                      {staff.map((member) => (
                        <option key={member.id} value={member.id}>
                          {member.full_name} ({labelize(member.role)})
                        </option>
                      ))}
                    </select>
                  </label>
                  <button type="submit" className="btn btn-secondary" disabled={busy || !assignAgentId}>
                    {ticket.assigned_agent_id ? 'Reassign' : 'Assign'}
                  </button>
                </form>
              )}

              {canEdit && (
                <form className="inline-form" onSubmit={onUpdateTicket}>
                  <label className="field">
                    <span>Priority</span>
                    <select value={editPriority} onChange={(e) => setEditPriority(e.target.value)}>
                      {['low', 'medium', 'high', 'critical'].map((item) => (
                        <option key={item} value={item}>{labelize(item)}</option>
                      ))}
                    </select>
                  </label>
                  <label className="field">
                    <span>Category</span>
                    <select value={editCategoryId} onChange={(e) => setEditCategoryId(e.target.value)}>
                      {categories
                        .filter((category) => category.is_active || String(category.id) === editCategoryId)
                        .map((category) => (
                          <option key={category.id} value={String(category.id)}>
                            {category.name}
                          </option>
                        ))}
                    </select>
                  </label>
                  <button type="submit" className="btn btn-secondary" disabled={busy}>
                    Save changes
                  </button>
                </form>
              )}
            </div>
          )}

          {isRequester && ticket.status === 'closed' && ticket.satisfaction_rating === null && (
            <form className="card stack" onSubmit={onRate}>
              <div className="card-head">
                <h2>Rate your support experience</h2>
              </div>
              <div className="star-picker">
                {[1, 2, 3, 4, 5].map((value) => (
                  <button
                    key={value}
                    type="button"
                    className={`star-btn${value <= rating ? ' active' : ''}`}
                    onClick={() => setRating(value)}
                    aria-label={`${value} star${value === 1 ? '' : 's'}`}
                  >
                    ★
                  </button>
                ))}
              </div>
              <label className="field">
                <span>Feedback (optional)</span>
                <textarea
                  value={feedback}
                  onChange={(e) => setFeedback(e.target.value)}
                  rows={3}
                  placeholder="Tell us how the support experience was…"
                />
              </label>
              <div>
                <button type="submit" className="btn btn-primary" disabled={busy}>
                  Submit rating
                </button>
              </div>
            </form>
          )}

          {ticket.satisfaction_rating !== null && ticket.satisfaction_feedback && (
            <div className="card">
              <div className="card-head">
                <h2>Requester feedback</h2>
              </div>
              <StarDisplay value={ticket.satisfaction_rating} />
              <p className="prewrap" style={{ marginTop: 8 }}>{ticket.satisfaction_feedback}</p>
            </div>
          )}

          <div className="card stack">
            <div className="card-head">
              <h2>Conversation</h2>
              <span className="muted">{comments.length} comment{comments.length === 1 ? '' : 's'}</span>
            </div>

            {comments.length === 0 ? (
              <p className="muted">No comments yet. Start the conversation below.</p>
            ) : (
              <div className="comment-list">
                {comments.map((comment) => (
                  <div key={comment.id} className={`comment${comment.is_internal ? ' comment-internal' : ''}`}>
                    <div className="comment-head">
                      <strong>{comment.author_name ?? 'Unknown user'}</strong>
                      {comment.is_internal && <span className="badge badge-internal">Internal note</span>}
                      <span className="muted">{formatDateTime(comment.created_at)}</span>
                    </div>
                    <p className="prewrap">{comment.body}</p>
                    {(comment.attachments.length > 0 || (commentAttachmentMap.get(comment.id)?.length ?? 0) > 0) && (
                      <div className="attachment-list">
                        {(comment.attachments.length > 0
                          ? comment.attachments
                          : commentAttachmentMap.get(comment.id) ?? []
                        ).map((attachment) => (
                          <a
                            key={attachment.id}
                            className="attachment-chip"
                            href={fileUrl(attachment.file_url)}
                            target="_blank"
                            rel="noreferrer"
                          >
                            📎 {attachment.file_name}
                          </a>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            {canUpload ? (
              <form className="comment-form" onSubmit={onAddComment}>
                <label className="field">
                  <span>Add a comment</span>
                  <textarea
                    value={commentBody}
                    onChange={(e) => setCommentBody(e.target.value)}
                    rows={3}
                    placeholder={isSupport ? 'Reply to the requester or add an internal note…' : 'Write a reply…'}
                    required
                  />
                </label>
                <div className="comment-controls">
                  {isSupport && (
                    <label className="checkbox">
                      <input
                        type="checkbox"
                        checked={commentInternal}
                        onChange={(e) => setCommentInternal(e.target.checked)}
                      />
                      Internal note (hidden from requester)
                    </label>
                  )}
                  <input
                    type="file"
                    multiple
                    accept={ALLOWED_EXTENSIONS}
                    onChange={(e) => setCommentFiles(Array.from(e.target.files ?? []))}
                  />
                  {commentFiles.length > 0 && (
                    <span className="muted">{commentFiles.length} file(s) attached</span>
                  )}
                </div>
                <div>
                  <button type="submit" className="btn btn-primary" disabled={busy}>
                    {busy ? 'Posting…' : 'Post comment'}
                  </button>
                </div>
              </form>
            ) : (
              <p className="muted">This ticket is closed, so new comments and attachments are disabled.</p>
            )}
          </div>
        </div>

        <aside className="stack-lg">
          <div className="card stack">
            <div className="card-head">
              <h2>Attachments</h2>
            </div>
            {ticketLevelAttachments.length === 0 ? (
              <p className="muted">No ticket-level attachments.</p>
            ) : (
              <ul className="attachment-items">
                {ticketLevelAttachments.map((attachment) => (
                  <li key={attachment.id}>
                    <a href={fileUrl(attachment.file_url)} target="_blank" rel="noreferrer">
                      {attachment.file_name}
                    </a>
                    <span className="muted">
                      {formatBytes(attachment.file_size_bytes)} · {formatDateTime(attachment.created_at)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            {canUpload && (
              <div className="stack-sm">
                <input
                  type="file"
                  accept={ALLOWED_EXTENSIONS}
                  onChange={(e) => setAttachmentFile(e.target.files?.[0] ?? null)}
                />
                <button
                  className="btn btn-secondary btn-sm"
                  disabled={busy || !attachmentFile}
                  onClick={onUploadAttachment}
                >
                  Upload attachment
                </button>
                <small className="muted">Max 10 MB. Images, PDF, TXT, LOG.</small>
              </div>
            )}
          </div>

          <div className="card stack">
            <div className="card-head">
              <h2>Activity history</h2>
            </div>
            {history.length === 0 ? (
              <p className="muted">No history recorded.</p>
            ) : (
              <ul className="timeline">
                {history.map((entry) => (
                  <li key={entry.id}>
                    <div className="timeline-dot" />
                    <div>
                      <div>
                        <strong>{labelize(entry.field_changed)}</strong>
                        {entry.old_value !== null && (
                          <>
                            {' '}changed from <code>{entry.old_value || '—'}</code>
                          </>
                        )}{' '}
                        {entry.new_value !== null ? (
                          <>
                            to <code>{entry.new_value || '—'}</code>
                          </>
                        ) : (
                          <span className="muted">cleared</span>
                        )}
                      </div>
                      <div className="muted timeline-meta">
                        {entry.changed_by_name ?? 'System'} · {formatDateTime(entry.created_at)}
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </aside>
      </div>
    </div>
  )
}

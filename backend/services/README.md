# Backend Services (Business Logic)

This folder is the business-logic layer of the backend. It contains **no SQL,
no ORM models, and no FastAPI imports** — data access lives in
`backend/repositories/`, HTTP handling lives in `backend/controllers/` and
`backend/routes/`.

## How controllers use it

1. Build one `RepositoryBundle` per request, with every repository sharing the
   same DB session/transaction.
2. Instantiate the service(s) needed for the endpoint:
   ```python
   ticket_service = TicketService(repos)
   ticket = ticket_service.create_ticket(current_user, title, description, category_id)
   ```
3. Commit the session if the call succeeds; roll back on any exception.
   **Services only `flush`/save through repositories; they never commit.**
4. Map domain exceptions to HTTP responses.

| Exception | HTTP status |
|---|---|
| `ValidationError` | 400 |
| `PermissionDenied` | 403 |
| `NotFoundError` | 404 |
| `InvalidTransition`, `ConflictError` | 409 |
| `ConfigurationError` | 500 |

`current_user` may be the `services.entities.User` dataclass or any object
with the same attributes (`id`, `role`, `is_active`, `full_name`). Inactive
accounts are rejected.

## Repository contracts (`contracts.py`)

Repositories implement the `Protocol` classes and are bundled in
`RepositoryBundle` (`users`, `categories`, `sla_policies`, `tickets`,
`comments`, `attachments`, `history`, `notifications`, `reports`). Key
requirements:

- `tickets.create` must populate DB-generated fields (`ticket_code`) and flush
  before returning.
- All list methods return plain entities/dataclasses, paginated via `Page`.
- `attachments.list_for_ticket(..., include_internal_comments=False)` must
  exclude files attached to internal comments.
- `history` is append-only (no update/delete methods).
- Report methods follow the date/aggregation rules documented in
  `contracts.py`.
- The in-memory implementations in `backend/tests/service_tests/fakes.py` are
  a working reference for every protocol method.

## Services

| Module | Class | Responsibilities |
|---|---|---|
| `tickets.py` | `TicketService` | Create ticket (default priority medium, SLA `due_at`, initial history, notifications), list/search/filter with RBAC visibility, assign/claim/reassign, update priority/category, status workflow, resolve/close/reopen, requester resolution confirmation, permission-aware available actions, satisfaction rating, auto-close of resolved tickets after 48h |
| `comments.py` | `CommentService` | Public comments and internal notes, first-response tracking, visibility filtering, notifications, optional attachments |
| `attachments.py` | `AttachmentService` | File metadata validation (allowed extension/MIME pairs, 10 MB max, safe file names), permission checks, internal-comment attachment hiding. Actual file storage is outside this layer |
| `notifications.py` | `NotificationService` | Create notifications, list (unread filter), mark one/all read, unread count |
| `history.py` | `HistoryService` | Append-only audit logging + paginated listing |
| `lifecycle.py` | pure functions | Single source of truth for status transitions and action ids: `ALLOWED_TRANSITIONS`, `TRANSITION_ACTIONS`, `available_transitions()`, `available_status_actions()`, `action_for_transition()`, `can_transition()`, `validate_transition()`, `is_terminal()`, `next_status_after_reopen()` |
| `sla.py` | `SlaService` | SLA policy lookup, `due_at` and first-response deadline calculation, breach checks, reopen-window helpers |
| `catalog.py` | `CategoryService`, `SlaPolicyService` | Admin category management and SLA policy upserts |
| `users.py` | `UserService` | Admin user listing, role changes, activation (with self-lockout guards). Login/passwords are out of scope |
| `reports.py` | `ReportService`, `admin_report_csv` | End-user dashboard, agent/admin metrics, admin reports and CSV serialization |

## Business rules implemented

- **Roles:** `end_user`, `agent`, `admin`. Admins inherit agent permissions.
- **Visibility:** end users see only their own tickets; agents see unassigned
  tickets and tickets assigned to themselves; admins see everything. Internal
  comments (and their attachments) are hidden from end users.
- **Assignment:** only active agents/admins can be assignees. Agents can only
  self-claim unassigned tickets or reassign their own tickets.
- **Status workflow:**
  `open → in_progress → {pending, resolved}`, `pending → {in_progress, resolved}`,
  `resolved → closed`, `resolved → in_progress/open` via `reopen_ticket()`
  within 48 hours of `resolved_at`. `closed` is terminal.
  Claiming/assigning an `open` ticket moves it to `in_progress`.
  The requester can close a `resolved` ticket with
  `confirm_resolution(actor, ticket_id)` (also guarded by
  `can_confirm_resolution(actor, ticket_id)`).
  Controllers can ask the service for allowed UI actions with
  `get_available_transitions(actor, ticket_id)`,
  `get_available_actions(actor, ticket_id, now=...)` (returns action ids such as
  `start`, `mark_pending`, `resume`, `resolve`, `close`, `reopen`,
  `confirm_resolution`), and `can_reopen_ticket(actor, ticket_id, now=...)`.
- **First response:** set only on the first public (non-internal) comment by
  an agent/admin.
- **SLA:** `due_at = created_at + resolution_minutes` for the ticket priority;
  recalculated from `created_at` when priority changes. `pending` does not
  pause the SLA clock. SLA policy updates do not retroactively change tickets.
- **Reopen:** only the requester (or support staff who can view the ticket) and
  only within 48h of `resolved_at`; clears `resolved_at`/`closed_at` and sets
  status to `in_progress` if assigned, otherwise `open`.
- **Auto-close:** `auto_close_resolved_tickets(system_actor_id)` closes tickets
  resolved for ≥48h. `system_actor_id` is required and must reference an
  existing user because `ticket_history.changed_by` is `NOT NULL` — pass a
  configured system/admin user id from the scheduled job.
- **Resolution confirmation:** only the ticket requester can call
  `confirm_resolution()` on a `resolved` ticket; it moves the ticket to
  `closed`, logs history, and notifies the assignee or support queue.
- **Rating:** requester only, closed tickets only, integer 1–5, once.
- **Comments/attachments:** blocked on closed tickets.
- **Notifications:** ticket created (requester + active support staff),
  assignment (assignee, not on self-claim), public comment (counterpart;
  support queue if unassigned), status change (requester and assignee),
  reopen, auto-close. Internal notes send no notifications.
- **History fields logged:** `status`, `assigned_agent_id`, `priority`,
  `category_id`, serialized as strings.

## Tests

Standard library only (no external test dependencies):

```bash
cd backend
python -m unittest discover -s tests -t . -p "test_*.py"
```

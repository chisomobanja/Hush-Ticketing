"""In-memory repository implementations used only by service unit tests."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta
from uuid import UUID

from services.constants import PRIORITIES
from services.contracts import (
    AgentResolutionRow,
    CategoryVolumeRow,
    Page,
    PriorityVolumeRow,
    TicketFilters,
    TimeMetrics,
)
from services.entities import (
    Category,
    Notification,
    SlaPolicy,
    Ticket,
    TicketAttachment,
    TicketComment,
    TicketHistory,
    User,
)


def _page(items: list, page: int, page_size: int) -> Page:
    total = len(items)
    start = (page - 1) * page_size
    return Page(
        items=items[start : start + page_size],
        total=total,
        page=page,
        page_size=page_size,
    )


class FakeUserRepository:
    def __init__(self) -> None:
        self.items: dict[UUID, User] = {}

    def add(self, user: User) -> User:
        self.items[user.id] = copy.deepcopy(user)
        return copy.deepcopy(user)

    def get_by_id(self, user_id: UUID) -> User | None:
        user = self.items.get(user_id)
        return copy.deepcopy(user) if user else None

    def list(
        self,
        *,
        role: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[User]:
        users = list(self.items.values())
        if role is not None:
            users = [u for u in users if u.role == role]
        if is_active is not None:
            users = [u for u in users if u.is_active == is_active]
        users.sort(key=lambda u: u.created_at, reverse=True)
        return _page([copy.deepcopy(u) for u in users], page, page_size)

    def list_support_staff(self) -> list[User]:
        return [
            copy.deepcopy(u)
            for u in self.items.values()
            if u.is_active and u.role in ("agent", "admin")
        ]

    def save(self, user: User) -> User:
        self.items[user.id] = copy.deepcopy(user)
        return copy.deepcopy(user)


class FakeCategoryRepository:
    def __init__(self) -> None:
        self.items: dict[int, Category] = {}
        self._next_id = 1

    def get_by_id(self, category_id: int) -> Category | None:
        category = self.items.get(category_id)
        return copy.deepcopy(category) if category else None

    def get_by_name(self, name: str) -> Category | None:
        needle = name.casefold()
        for category in self.items.values():
            if category.name.casefold() == needle:
                return copy.deepcopy(category)
        return None

    def list(self, *, active_only: bool = False) -> list[Category]:
        values = list(self.items.values())
        if active_only:
            values = [c for c in values if c.is_active]
        values.sort(key=lambda c: c.name.casefold())
        return [copy.deepcopy(c) for c in values]

    def create(self, category: Category) -> Category:
        stored = copy.deepcopy(category)
        if stored.id is None:
            stored.id = self._next_id
            self._next_id += 1
        self.items[stored.id] = stored
        return copy.deepcopy(stored)

    def save(self, category: Category) -> Category:
        self.items[category.id] = copy.deepcopy(category)
        return copy.deepcopy(category)


class FakeSlaPolicyRepository:
    def __init__(self) -> None:
        self.items: dict[str, SlaPolicy] = {}
        self._next_id = 1

    def get_by_priority(self, priority: str) -> SlaPolicy | None:
        policy = self.items.get(priority)
        return copy.deepcopy(policy) if policy else None

    def list(self) -> list[SlaPolicy]:
        return [copy.deepcopy(p) for p in self.items.values()]

    def create(self, policy: SlaPolicy) -> SlaPolicy:
        stored = copy.deepcopy(policy)
        if stored.id is None:
            stored.id = self._next_id
            self._next_id += 1
        self.items[stored.priority] = stored
        return copy.deepcopy(stored)

    def save(self, policy: SlaPolicy) -> SlaPolicy:
        self.items[policy.priority] = copy.deepcopy(policy)
        return copy.deepcopy(policy)


class FakeTicketRepository:
    def __init__(self) -> None:
        self.items: dict[UUID, Ticket] = {}
        self._next_ticket_number = 1001

    def get_by_id(self, ticket_id: UUID) -> Ticket | None:
        ticket = self.items.get(ticket_id)
        return copy.deepcopy(ticket) if ticket else None

    def create(self, ticket: Ticket) -> Ticket:
        stored = copy.deepcopy(ticket)
        if not stored.ticket_code:
            stored.ticket_code = f"TCK-{self._next_ticket_number}"
            self._next_ticket_number += 1
        self.items[stored.id] = stored
        return copy.deepcopy(stored)

    def save(self, ticket: Ticket) -> Ticket:
        self.items[ticket.id] = copy.deepcopy(ticket)
        return copy.deepcopy(ticket)

    @staticmethod
    def _matches(ticket: Ticket, filters: TicketFilters) -> bool:
        if filters.search is not None:
            needle = filters.search.casefold()
            haystack = " ".join(
                (ticket.ticket_code, ticket.title, ticket.description)
            ).casefold()
            if needle not in haystack:
                return False
        if filters.statuses is not None and ticket.status not in filters.statuses:
            return False
        if filters.priorities is not None and ticket.priority not in filters.priorities:
            return False
        if filters.category_id is not None and ticket.category_id != filters.category_id:
            return False
        if filters.requester_id is not None and ticket.requester_id != filters.requester_id:
            return False
        if (
            filters.assigned_agent_id is not None
            and ticket.assigned_agent_id != filters.assigned_agent_id
        ):
            return False
        if filters.unassigned is True and ticket.assigned_agent_id is not None:
            return False
        if filters.unassigned is False and ticket.assigned_agent_id is None:
            return False
        if filters.unassigned_or_agent_id is not None:
            if (
                ticket.assigned_agent_id is not None
                and ticket.assigned_agent_id != filters.unassigned_or_agent_id
            ):
                return False
        if filters.date_from is not None and ticket.created_at < filters.date_from:
            return False
        if filters.date_to is not None and ticket.created_at > filters.date_to:
            return False
        if filters.due_before is not None:
            if ticket.due_at is None or not (ticket.due_at < filters.due_before):
                return False
        return True

    def list(
        self,
        filters: TicketFilters,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[Ticket]:
        matched = [t for t in self.items.values() if self._matches(t, filters)]
        matched.sort(
            key=lambda t: (t.created_at, t.ticket_code), reverse=True
        )
        return _page([copy.deepcopy(t) for t in matched], page, page_size)

    def count(self, filters: TicketFilters) -> int:
        return sum(1 for t in self.items.values() if self._matches(t, filters))

    def list_resolved_before(self, cutoff: datetime) -> list[Ticket]:
        matched = [
            t
            for t in self.items.values()
            if t.status == "resolved"
            and t.resolved_at is not None
            and t.resolved_at <= cutoff
        ]
        matched.sort(key=lambda t: t.resolved_at)
        return [copy.deepcopy(t) for t in matched]


class FakeCommentRepository:
    def __init__(self) -> None:
        self.items: dict[UUID, TicketComment] = {}
        self.order: list[UUID] = []

    def get_by_id(self, comment_id: UUID) -> TicketComment | None:
        comment = self.items.get(comment_id)
        return copy.deepcopy(comment) if comment else None

    def create(self, comment: TicketComment) -> TicketComment:
        self.items[comment.id] = copy.deepcopy(comment)
        self.order.append(comment.id)
        return copy.deepcopy(comment)

    def list_by_ticket(
        self,
        ticket_id: UUID,
        *,
        include_internal: bool,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[TicketComment]:
        comments = [
            self.items[cid]
            for cid in self.order
            if self.items[cid].ticket_id == ticket_id
            and (include_internal or not self.items[cid].is_internal)
        ]
        comments.sort(key=lambda c: c.created_at)
        return _page([copy.deepcopy(c) for c in comments], page, page_size)


class FakeAttachmentRepository:
    def __init__(self) -> None:
        self.items: dict[UUID, TicketAttachment] = {}
        self.order: list[UUID] = []

    def get_by_id(self, attachment_id: UUID) -> TicketAttachment | None:
        attachment = self.items.get(attachment_id)
        return copy.deepcopy(attachment) if attachment else None

    def create(self, attachment: TicketAttachment) -> TicketAttachment:
        self.items[attachment.id] = copy.deepcopy(attachment)
        self.order.append(attachment.id)
        return copy.deepcopy(attachment)

    def list_for_ticket(
        self,
        ticket_id: UUID,
        *,
        include_internal_comments: bool,
    ) -> list[TicketAttachment]:
        result = []
        for aid in self.order:
            attachment = self.items[aid]
            if attachment.ticket_id != ticket_id:
                continue
            if attachment.comment_id is not None and not include_internal_comments:
                # The comment repo is attached by FakeRepositories below.
                comment = self._comments.items.get(attachment.comment_id)
                if comment is not None and comment.is_internal:
                    continue
            result.append(copy.deepcopy(attachment))
        result.sort(key=lambda a: a.created_at)
        return result


class FakeHistoryRepository:
    def __init__(self) -> None:
        self.entries: list[TicketHistory] = []

    def add(self, entry: TicketHistory) -> TicketHistory:
        self.entries.append(copy.deepcopy(entry))
        return copy.deepcopy(entry)

    def list_by_ticket(
        self,
        ticket_id: UUID,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[TicketHistory]:
        matched = [e for e in reversed(self.entries) if e.ticket_id == ticket_id]
        return _page([copy.deepcopy(e) for e in matched], page, page_size)


class FakeNotificationRepository:
    def __init__(self) -> None:
        self.items: dict[UUID, Notification] = {}
        self.order: list[UUID] = []

    def get_by_id(self, notification_id: UUID) -> Notification | None:
        notification = self.items.get(notification_id)
        return copy.deepcopy(notification) if notification else None

    def create(self, notification: Notification) -> Notification:
        self.items[notification.id] = copy.deepcopy(notification)
        self.order.append(notification.id)
        return copy.deepcopy(notification)

    def save(self, notification: Notification) -> Notification:
        self.items[notification.id] = copy.deepcopy(notification)
        return copy.deepcopy(notification)

    def list_for_user(
        self,
        user_id: UUID,
        *,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[Notification]:
        values = [
            self.items[nid]
            for nid in reversed(self.order)
            if self.items[nid].user_id == user_id
            and (not unread_only or not self.items[nid].is_read)
        ]
        return _page([copy.deepcopy(n) for n in values], page, page_size)

    def unread_count(self, user_id: UUID) -> int:
        return sum(
            1
            for n in self.items.values()
            if n.user_id == user_id and not n.is_read
        )

    def mark_all_read(self, user_id: UUID) -> int:
        changed = 0
        for notification in self.items.values():
            if notification.user_id == user_id and not notification.is_read:
                notification.is_read = True
                changed += 1
        return changed


class FakeReportRepository:
    def __init__(self, repos: "FakeRepositories") -> None:
        self.repos = repos

    def _tickets_in_range(
        self, date_from: datetime | None, date_to: datetime | None
    ) -> list[Ticket]:
        result = []
        for ticket in self.repos.tickets.items.values():
            if date_from is not None and ticket.created_at < date_from:
                continue
            if date_to is not None and ticket.created_at > date_to:
                continue
            result.append(ticket)
        return result

    def status_counts_for_requester(self, requester_id: UUID) -> dict[str, int]:
        counts: dict[str, int] = {}
        for ticket in self.repos.tickets.items.values():
            if ticket.requester_id == requester_id:
                counts[ticket.status] = counts.get(ticket.status, 0) + 1
        return counts

    def count_first_response_breached(
        self, now: datetime, statuses: tuple[str, ...]
    ) -> int:
        count = 0
        for ticket in self.repos.tickets.items.values():
            if ticket.status not in statuses or ticket.first_responded_at is not None:
                continue
            policy = self.repos.sla_policies.items.get(ticket.priority)
            if policy is None:
                continue
            deadline = ticket.created_at + timedelta(
                minutes=policy.first_response_minutes
            )
            if now > deadline:
                count += 1
        return count

    def volume_by_category(
        self, date_from: datetime | None, date_to: datetime | None
    ) -> list[CategoryVolumeRow]:
        counts: dict[int | None, int] = {}
        for ticket in self._tickets_in_range(date_from, date_to):
            counts[ticket.category_id] = counts.get(ticket.category_id, 0) + 1
        rows = []
        for category_id, count in counts.items():
            category = (
                self.repos.categories.items.get(category_id)
                if category_id is not None
                else None
            )
            rows.append(
                CategoryVolumeRow(
                    category_id=category_id,
                    category_name=category.name if category else None,
                    count=count,
                )
            )
        rows.sort(key=lambda r: ((r.category_name or "").casefold(), r.category_id or 0))
        return rows

    def volume_by_priority(
        self, date_from: datetime | None, date_to: datetime | None
    ) -> list[PriorityVolumeRow]:
        counts: dict[str, int] = {}
        for ticket in self._tickets_in_range(date_from, date_to):
            counts[ticket.priority] = counts.get(ticket.priority, 0) + 1
        rows = [
            PriorityVolumeRow(priority=p, count=counts[p])
            for p in PRIORITIES
            if p in counts
        ]
        return rows

    def average_times(
        self, date_from: datetime | None, date_to: datetime | None
    ) -> TimeMetrics:
        first: list[float] = []
        resolution: list[float] = []
        for ticket in self._tickets_in_range(date_from, date_to):
            if ticket.first_responded_at is not None:
                first.append(
                    (ticket.first_responded_at - ticket.created_at).total_seconds()
                    / 60
                )
            if ticket.resolved_at is not None:
                resolution.append(
                    (ticket.resolved_at - ticket.created_at).total_seconds() / 60
                )
        return TimeMetrics(
            average_first_response_minutes=(
                sum(first) / len(first) if first else None
            ),
            average_resolution_minutes=(
                sum(resolution) / len(resolution) if resolution else None
            ),
        )

    def resolved_per_agent(
        self, date_from: datetime | None, date_to: datetime | None
    ) -> list[AgentResolutionRow]:
        counts: dict[UUID, int] = {}
        for ticket in self.repos.tickets.items.values():
            if ticket.resolved_at is None or ticket.assigned_agent_id is None:
                continue
            if date_from is not None and ticket.resolved_at < date_from:
                continue
            if date_to is not None and ticket.resolved_at > date_to:
                continue
            agent_id = ticket.assigned_agent_id
            counts[agent_id] = counts.get(agent_id, 0) + 1
        rows = []
        for agent_id, count in counts.items():
            user = self.repos.users.items.get(agent_id)
            rows.append(
                AgentResolutionRow(
                    agent_id=agent_id,
                    agent_name=user.full_name if user else str(agent_id),
                    resolved_count=count,
                )
            )
        rows.sort(key=lambda r: (-r.resolved_count, r.agent_name.casefold()))
        return rows


class FakeRepositories:
    def __init__(self) -> None:
        self.users = FakeUserRepository()
        self.categories = FakeCategoryRepository()
        self.sla_policies = FakeSlaPolicyRepository()
        self.tickets = FakeTicketRepository()
        self.comments = FakeCommentRepository()
        self.attachments = FakeAttachmentRepository()
        self.attachments._comments = self.comments
        self.history = FakeHistoryRepository()
        self.notifications = FakeNotificationRepository()
        self.reports = FakeReportRepository(self)

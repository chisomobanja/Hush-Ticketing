import unittest
from datetime import timedelta

from services.attachments import AttachmentInput
from services.constants import (
    PRIORITY_CRITICAL,
    PRIORITY_HIGH,
    PRIORITY_LOW,
    PRIORITY_MEDIUM,
    STATUS_CLOSED,
    STATUS_IN_PROGRESS,
    STATUS_OPEN,
    STATUS_PENDING,
    STATUS_RESOLVED,
)
from services.contracts import TicketFilters
from services.errors import (
    ConfigurationError,
    ConflictError,
    InvalidTransition,
    PermissionDenied,
    ValidationError,
)
from services.tickets import TicketService

from .common import NOW, seed


class TicketServiceTests(unittest.TestCase):
    def setUp(self):
        self.repos, self.ctx = seed()
        self.service = TicketService(self.repos)

    def _create(self, actor=None, **overrides):
        values = dict(
            title="Laptop will not boot",
            description="No power after update",
            category_id=self.ctx.hardware.id,
            now=NOW,
        )
        values.update(overrides)
        return self.service.create_ticket(
            actor or self.ctx.requester, **values
        )

    def _claimed(self, actor=None):
        ticket = self._create(actor)
        return self.service.claim_ticket(self.ctx.agent, ticket.id, now=NOW)

    def _resolved(self):
        ticket = self._claimed()
        return self.service.resolve_ticket(
            self.ctx.agent, ticket.id, now=NOW + timedelta(hours=1)
        )

    def _closed(self):
        ticket = self._resolved()
        return self.service.close_ticket(
            self.ctx.agent, ticket.id, now=NOW + timedelta(hours=2)
        )

    # ---------------------------------------------------------------- create
    def test_create_ticket_defaults_sla_history_notifications(self):
        ticket = self._create()
        self.assertEqual(ticket.ticket_code, "TCK-1001")
        self.assertEqual(ticket.status, STATUS_OPEN)
        self.assertEqual(ticket.priority, PRIORITY_MEDIUM)
        self.assertEqual(ticket.requester_id, self.ctx.requester.id)
        self.assertEqual(ticket.category_id, self.ctx.hardware.id)
        self.assertEqual(ticket.due_at, NOW + timedelta(minutes=480))
        self.assertEqual(ticket.created_at, NOW)

        history = self.repos.history.list_by_ticket(ticket.id)
        self.assertEqual(history.total, 1)
        self.assertEqual(history.items[0].field_changed, "status")
        self.assertIsNone(history.items[0].old_value)
        self.assertEqual(history.items[0].new_value, STATUS_OPEN)
        self.assertEqual(history.items[0].changed_by, self.ctx.requester.id)

        requester_notifs = self.repos.notifications.list_for_user(
            self.ctx.requester.id
        ).items
        self.assertEqual(len(requester_notifs), 1)
        self.assertIn(ticket.ticket_code, requester_notifs[0].title)
        for staff in (self.ctx.admin, self.ctx.agent, self.ctx.agent2):
            self.assertEqual(
                self.repos.notifications.unread_count(staff.id), 1
            )
        self.assertEqual(
            self.repos.notifications.unread_count(self.ctx.inactive_agent.id), 0
        )

    def test_create_with_priority_and_attachment(self):
        attachment = AttachmentInput(
            file_name="screenshot.png",
            file_url="https://files.example/screenshot.png",
            mime_type="image/png",
            file_size_bytes=2048,
        )
        ticket = self._create(
            priority=PRIORITY_CRITICAL, attachments=[attachment]
        )
        self.assertEqual(ticket.priority, PRIORITY_CRITICAL)
        self.assertEqual(ticket.due_at, NOW + timedelta(minutes=120))
        files = self.repos.attachments.list_for_ticket(
            ticket.id, include_internal_comments=True
        )
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].file_name, "screenshot.png")
        self.assertIsNone(files[0].comment_id)

    def test_create_validation(self):
        with self.assertRaises(ValidationError):
            self._create(title="   ")
        with self.assertRaises(ValidationError):
            self._create(description="")
        with self.assertRaises(ValidationError):
            self._create(category_id=None)
        with self.assertRaises(ValidationError):
            self._create(category_id=self.ctx.inactive_category.id)
        with self.assertRaises(ValidationError):
            self._create(category_id=9999)
        with self.assertRaises(ValidationError):
            self._create(priority="urgent")
        self.assertEqual(len(self.repos.tickets.items), 0)

    def test_invalid_attachment_prevents_ticket_creation(self):
        bad = AttachmentInput("evil.exe", "https://x/y", "application/octet-stream", 10)
        with self.assertRaises(ValidationError):
            self._create(attachments=[bad])
        self.assertEqual(len(self.repos.tickets.items), 0)

    def test_missing_sla_policy_raises_configuration_error(self):
        del self.repos.sla_policies.items[PRIORITY_LOW]
        with self.assertRaises(ConfigurationError):
            self._create(priority=PRIORITY_LOW)
        self.assertEqual(len(self.repos.tickets.items), 0)

    # ------------------------------------------------------------------ list
    def test_list_visibility_and_filters(self):
        mine = self._create(priority=PRIORITY_HIGH)
        theirs = self._create(
            actor=self.ctx.requester2,
            title="Printer jam",
            description="Paper stuck",
            category_id=self.ctx.software.id,
            priority=PRIORITY_LOW,
        )
        # end users see only their own
        self.assertEqual(
            [t.id for t in self.service.list_tickets(self.ctx.requester).items],
            [mine.id],
        )
        # agents see unassigned + assigned to themselves
        self.assertEqual(self.service.list_tickets(self.ctx.agent).total, 2)
        self.service.claim_ticket(self.ctx.agent, mine.id, now=NOW)
        self.service.claim_ticket(self.ctx.agent2, theirs.id, now=NOW)
        self.assertEqual(
            [t.id for t in self.service.list_tickets(self.ctx.agent).items],
            [mine.id],
        )
        self.assertEqual(self.service.list_tickets(self.ctx.admin).total, 2)

        # admin filters/search
        self.assertEqual(
            self.service.list_tickets(
                self.ctx.admin, priority=PRIORITY_HIGH
            ).total,
            1,
        )
        self.assertEqual(
            self.service.list_tickets(
                self.ctx.admin, search="printer"
            ).total,
            1,
        )
        self.assertEqual(
            self.service.list_tickets(
                self.ctx.admin, search="tck-1001"
            ).total,
            1,
        )
        self.assertEqual(
            self.service.list_tickets(
                self.ctx.admin, status=STATUS_IN_PROGRESS
            ).total,
            2,
        )
        self.assertEqual(
            self.service.list_tickets(
                self.ctx.admin, category_id=self.ctx.software.id
            ).total,
            1,
        )
        page = self.service.list_tickets(
            self.ctx.admin, page=2, page_size=1
        )
        self.assertEqual(page.total, 2)
        self.assertEqual(len(page.items), 1)
        self.assertTrue(page.has_previous)
        self.assertFalse(page.has_next)

    def test_list_validation(self):
        with self.assertRaises(ValidationError):
            self.service.list_tickets(self.ctx.admin, status="bogus")
        with self.assertRaises(ValidationError):
            self.service.list_tickets(
                self.ctx.admin,
                date_from=NOW,
                date_to=NOW - timedelta(days=1),
            )
        with self.assertRaises(ValidationError):
            self.service.list_tickets(self.ctx.admin, page=0)
        with self.assertRaises(ValidationError):
            self.service.list_tickets(self.ctx.admin, page_size=101)

    def test_get_ticket_visibility(self):
        ticket = self._create()
        self.assertEqual(
            self.service.get_ticket(self.ctx.requester, ticket.id).id,
            ticket.id,
        )
        with self.assertRaises(PermissionDenied):
            self.service.get_ticket(self.ctx.requester2, ticket.id)
        self.service.claim_ticket(self.ctx.agent, ticket.id, now=NOW)
        self.assertEqual(
            self.service.get_ticket(self.ctx.agent, ticket.id).id,
            ticket.id,
        )
        with self.assertRaises(PermissionDenied):
            self.service.get_ticket(self.ctx.agent2, ticket.id)

    # -------------------------------------------------------------- assignment
    def test_claim_updates_status_logs_and_notifies(self):
        ticket = self._create()
        claimed = self.service.claim_ticket(
            self.ctx.agent, ticket.id, now=NOW + timedelta(minutes=5)
        )
        self.assertEqual(claimed.assigned_agent_id, self.ctx.agent.id)
        self.assertEqual(claimed.status, STATUS_IN_PROGRESS)
        fields = [
            e.field_changed
            for e in self.repos.history.list_by_ticket(ticket.id).items
        ]
        self.assertEqual(
            fields, ["status", "assigned_agent_id", "status"]
        )
        # self-assignment does not notify the agent; requester gets status update
        self.assertEqual(self.repos.notifications.unread_count(self.ctx.agent.id), 1)
        requester_notifs = self.repos.notifications.list_for_user(
            self.ctx.requester.id
        ).items
        self.assertEqual(len(requester_notifs), 2)
        self.assertIn(claimed.ticket_code, requester_notifs[0].title)

    def test_agent_cannot_assign_unassigned_to_other_agent(self):
        ticket = self._create()
        with self.assertRaises(PermissionDenied):
            self.service.assign_ticket(
                self.ctx.agent, ticket.id, self.ctx.agent2.id, now=NOW
            )
        self.assertEqual(
            self.repos.tickets.get_by_id(ticket.id).assigned_agent_id, None
        )

    def test_agent_can_reassign_own_ticket_and_loses_visibility(self):
        ticket = self._claimed()
        reassigned = self.service.assign_ticket(
            self.ctx.agent, ticket.id, self.ctx.agent2.id, now=NOW
        )
        self.assertEqual(reassigned.assigned_agent_id, self.ctx.agent2.id)
        self.assertEqual(reassigned.status, STATUS_IN_PROGRESS)
        self.assertEqual(
            self.repos.notifications.unread_count(self.ctx.agent2.id), 2
        )
        with self.assertRaises(PermissionDenied):
            self.service.get_ticket(self.ctx.agent, ticket.id)

    def test_admin_assignments_and_invalid_assignee(self):
        ticket = self._create()
        assigned = self.service.assign_ticket(
            self.ctx.admin, ticket.id, self.ctx.agent2.id, now=NOW
        )
        self.assertEqual(assigned.status, STATUS_IN_PROGRESS)
        with self.assertRaises(ValidationError):
            self.service.assign_ticket(
                self.ctx.admin, ticket.id, self.ctx.inactive_agent.id, now=NOW
            )
        with self.assertRaises(ValidationError):
            self.service.assign_ticket(
                self.ctx.admin, ticket.id, self.ctx.requester.id, now=NOW
            )
        with self.assertRaises(ValidationError):
            self.service.assign_ticket(
                self.ctx.admin, ticket.id, self.ctx.requester2.id, now=NOW
            )

    def test_assign_resolved_or_closed_is_blocked(self):
        ticket = self._resolved()
        with self.assertRaises(ConflictError):
            self.service.assign_ticket(
                self.ctx.admin, ticket.id, self.ctx.agent2.id, now=NOW
            )
        closed = self._closed()
        with self.assertRaises(ConflictError):
            self.service.assign_ticket(
                self.ctx.admin, closed.id, self.ctx.agent2.id, now=NOW
            )

    # ------------------------------------------------------------------ update
    def test_update_priority_recalculates_due_and_logs(self):
        ticket = self._create()
        updated = self.service.update_ticket(
            self.ctx.admin, ticket.id, priority=PRIORITY_HIGH, now=NOW
        )
        self.assertEqual(updated.priority, PRIORITY_HIGH)
        self.assertEqual(updated.due_at, NOW + timedelta(minutes=240))
        entry = self.repos.history.list_by_ticket(ticket.id).items[0]
        self.assertEqual(entry.field_changed, "priority")
        self.assertEqual(entry.old_value, PRIORITY_MEDIUM)
        self.assertEqual(entry.new_value, PRIORITY_HIGH)

    def test_update_category_and_noop(self):
        ticket = self._create()
        updated = self.service.update_ticket(
            self.ctx.agent, ticket.id, category_id=self.ctx.software.id
        )
        self.assertEqual(updated.category_id, self.ctx.software.id)
        fields = [
            e.field_changed
            for e in self.repos.history.list_by_ticket(ticket.id).items
        ]
        self.assertEqual(fields, ["category_id", "status"])
        same = self.service.update_ticket(
            self.ctx.agent, ticket.id, category_id=self.ctx.software.id
        )
        self.assertEqual(len(self.repos.history.list_by_ticket(ticket.id).items), 2)
        self.assertEqual(same.category_id, self.ctx.software.id)

    def test_update_validation_and_permissions(self):
        ticket = self._create()
        with self.assertRaises(ValidationError):
            self.service.update_ticket(self.ctx.admin, ticket.id)
        with self.assertRaises(ValidationError):
            self.service.update_ticket(
                self.ctx.admin, ticket.id, priority="urgent"
            )
        with self.assertRaises(ValidationError):
            self.service.update_ticket(
                self.ctx.admin,
                ticket.id,
                category_id=self.ctx.inactive_category.id,
            )
        with self.assertRaises(PermissionDenied):
            self.service.update_ticket(
                self.ctx.requester, ticket.id, priority=PRIORITY_HIGH
            )

    def test_resolved_and_closed_cannot_update_details(self):
        resolved = self._resolved()
        with self.assertRaises(ConflictError):
            self.service.update_ticket(
                self.ctx.admin, resolved.id, priority=PRIORITY_HIGH
            )
        closed = self._closed()
        with self.assertRaises(ConflictError):
            self.service.update_ticket(
                self.ctx.admin, closed.id, priority=PRIORITY_HIGH
            )

    # --------------------------------------------------------------- lifecycle
    def test_status_transitions_require_claim_and_allowed_paths(self):
        ticket = self._create()
        with self.assertRaises(InvalidTransition):
            self.service.resolve_ticket(self.ctx.agent, ticket.id, now=NOW)
        with self.assertRaises(InvalidTransition):
            self.service.update_status(
                self.ctx.agent, ticket.id, STATUS_IN_PROGRESS, now=NOW
            )
        self.service.claim_ticket(self.ctx.agent, ticket.id, now=NOW)
        pending = self.service.update_status(
            self.ctx.agent, ticket.id, STATUS_PENDING, now=NOW
        )
        self.assertEqual(pending.status, STATUS_PENDING)
        progress = self.service.update_status(
            self.ctx.agent, ticket.id, STATUS_IN_PROGRESS, now=NOW
        )
        self.assertEqual(progress.status, STATUS_IN_PROGRESS)
        resolved = self.service.resolve_ticket(
            self.ctx.agent, ticket.id, now=NOW + timedelta(minutes=30)
        )
        self.assertEqual(resolved.status, STATUS_RESOLVED)
        self.assertEqual(resolved.resolved_at, NOW + timedelta(minutes=30))
        closed = self.service.close_ticket(
            self.ctx.agent, ticket.id, now=NOW + timedelta(hours=1)
        )
        self.assertEqual(closed.status, STATUS_CLOSED)
        self.assertEqual(closed.closed_at, NOW + timedelta(hours=1))
        with self.assertRaises(InvalidTransition):
            self.service.update_status(
                self.ctx.agent, ticket.id, STATUS_OPEN, now=NOW
            )
        with self.assertRaises(PermissionDenied):
            self.service.update_status(
                self.ctx.requester, ticket.id, STATUS_OPEN, now=NOW
            )

    def test_reopen_within_window_and_expired(self):
        ticket = self._resolved()
        reopened = self.service.reopen_ticket(
            self.ctx.requester, ticket.id, now=NOW + timedelta(hours=47)
        )
        self.assertEqual(reopened.status, STATUS_IN_PROGRESS)
        self.assertIsNone(reopened.resolved_at)
        self.assertIsNone(reopened.closed_at)
        self.assertEqual(
            self.repos.history.list_by_ticket(ticket.id).items[0].field_changed,
            "status",
        )
        # resolve again, then try reopening just after the 48h window
        self.service.resolve_ticket(
            self.ctx.agent, ticket.id, now=NOW + timedelta(hours=47)
        )
        with self.assertRaises(ConflictError):
            self.service.reopen_ticket(
                self.ctx.requester,
                ticket.id,
                now=NOW + timedelta(hours=47) + timedelta(hours=48, seconds=1),
            )

    def test_reopen_unassigned_goes_to_open_and_permissions(self):
        ticket = self._resolved()
        # Simulate an unassigned resolved ticket directly in the fake repo.
        raw = self.repos.tickets.get_by_id(ticket.id)
        raw.assigned_agent_id = None
        self.repos.tickets.save(raw)
        reopened = self.service.reopen_ticket(
            self.ctx.requester, ticket.id, now=NOW + timedelta(hours=2)
        )
        self.assertEqual(reopened.status, STATUS_OPEN)
        with self.assertRaises(PermissionDenied):
            self.service.reopen_ticket(
                self.ctx.requester2, ticket.id, now=NOW + timedelta(hours=2)
            )
        closed = self._closed()
        with self.assertRaises(InvalidTransition):
            self.service.reopen_ticket(self.ctx.requester, closed.id, now=NOW)

    def test_auto_close_resolved_tickets(self):
        ticket = self._resolved()
        closed = self.service.auto_close_resolved_tickets(
            self.ctx.admin.id, now=NOW + timedelta(hours=1) + timedelta(hours=47)
        )
        self.assertEqual(closed, [])
        closed = self.service.auto_close_resolved_tickets(
            self.ctx.admin.id, now=NOW + timedelta(hours=1) + timedelta(hours=48)
        )
        self.assertEqual(len(closed), 1)
        stored = self.repos.tickets.get_by_id(ticket.id)
        self.assertEqual(stored.status, STATUS_CLOSED)
        self.assertEqual(
            stored.closed_at, NOW + timedelta(hours=49)
        )
        entry = self.repos.history.list_by_ticket(ticket.id).items[0]
        self.assertEqual(entry.changed_by, self.ctx.admin.id)
        self.assertEqual(entry.old_value, STATUS_RESOLVED)
        self.assertEqual(entry.new_value, STATUS_CLOSED)
        with self.assertRaises(InvalidTransition):
            self.service.reopen_ticket(
                self.ctx.requester, ticket.id, now=NOW + timedelta(hours=49)
            )

    # ------------------------------------------------------------------ rating
    def test_rating_rules(self):
        ticket = self._resolved()
        with self.assertRaises(ConflictError):
            self.service.rate_ticket(
                self.ctx.requester, ticket.id, 5, now=NOW
            )
        closed = self.service.close_ticket(
            self.ctx.agent, ticket.id, now=NOW + timedelta(hours=2)
        )
        with self.assertRaises(PermissionDenied):
            self.service.rate_ticket(
                self.ctx.agent, closed.id, 5, now=NOW
            )
        for bad in (0, 6, True, "5"):
            with self.assertRaises(ValidationError):
                self.service.rate_ticket(
                    self.ctx.requester, closed.id, bad, now=NOW
                )
        rated = self.service.rate_ticket(
            self.ctx.requester,
            closed.id,
            4,
            "  Quick fix  ",
            now=NOW + timedelta(hours=3),
        )
        self.assertEqual(rated.satisfaction_rating, 4)
        self.assertEqual(rated.satisfaction_feedback, "Quick fix")
        with self.assertRaises(ConflictError):
            self.service.rate_ticket(
                self.ctx.requester, closed.id, 5, now=NOW + timedelta(hours=4)
            )


if __name__ == "__main__":
    unittest.main()

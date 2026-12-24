import unittest
from datetime import timedelta

from services.constants import (
    STATUS_CLOSED,
    STATUS_IN_PROGRESS,
    STATUS_OPEN,
    STATUS_PENDING,
    STATUS_RESOLVED,
    STATUSES,
)
from services.errors import InvalidTransition, PermissionDenied
from services.lifecycle import (
    ALLOWED_TRANSITIONS,
    available_transitions,
    can_transition,
    is_terminal,
    next_status_after_reopen,
    validate_transition,
)
from services.tickets import TicketService

from .common import NOW, seed


class LifecycleRuleTests(unittest.TestCase):
    def test_transition_matrix(self):
        expected = {
            STATUS_OPEN: (STATUS_IN_PROGRESS,),
            STATUS_IN_PROGRESS: (STATUS_PENDING, STATUS_RESOLVED),
            STATUS_PENDING: (STATUS_IN_PROGRESS, STATUS_RESOLVED),
            STATUS_RESOLVED: (STATUS_CLOSED,),
            STATUS_CLOSED: (),
        }
        self.assertEqual(ALLOWED_TRANSITIONS, expected)
        for status in STATUSES:
            self.assertEqual(available_transitions(status), expected[status])
            for target in STATUSES:
                self.assertEqual(
                    can_transition(status, target),
                    target in expected[status],
                    f"{status} -> {target}",
                )
                if status == target:
                    with self.assertRaises(InvalidTransition):
                        validate_transition(status, target)
                elif target in expected[status]:
                    validate_transition(status, target)
                else:
                    with self.assertRaises(InvalidTransition):
                        validate_transition(status, target)

        self.assertEqual(available_transitions("unknown"), ())
        with self.assertRaises(InvalidTransition):
            validate_transition("unknown", STATUS_OPEN)
        with self.assertRaises(InvalidTransition):
            validate_transition(STATUS_OPEN, "unknown")

    def test_terminal_and_reopen_target(self):
        self.assertTrue(is_terminal(STATUS_CLOSED))
        for status in STATUSES:
            if status != STATUS_CLOSED:
                self.assertFalse(is_terminal(status))
        self.assertEqual(next_status_after_reopen(True), STATUS_IN_PROGRESS)
        self.assertEqual(next_status_after_reopen(False), STATUS_OPEN)


class TicketLifecycleServiceTests(unittest.TestCase):
    def setUp(self):
        self.repos, self.ctx = seed()
        self.service = TicketService(self.repos)

    def _create(self):
        return self.service.create_ticket(
            self.ctx.requester,
            "Printer jam",
            "Paper stuck in tray",
            self.ctx.hardware.id,
            now=NOW,
        )

    def _claimed(self):
        ticket = self._create()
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

    def test_available_transitions_for_each_status(self):
        ticket = self._create()
        self.assertEqual(
            self.service.get_available_transitions(
                self.ctx.agent, ticket.id, now=NOW
            ),
            [],
        )
        self.assertEqual(
            self.service.get_available_transitions(
                self.ctx.requester, ticket.id, now=NOW
            ),
            [],
        )

        # An assigned open ticket can be started by support.
        raw = self.repos.tickets.get_by_id(ticket.id)
        raw.assigned_agent_id = self.ctx.agent.id
        self.repos.tickets.save(raw)
        self.assertEqual(
            self.service.get_available_transitions(
                self.ctx.agent, ticket.id, now=NOW
            ),
            [STATUS_IN_PROGRESS],
        )
        self.assertEqual(
            self.service.get_available_transitions(
                self.ctx.admin, ticket.id, now=NOW
            ),
            [STATUS_IN_PROGRESS],
        )
        with self.assertRaises(PermissionDenied):
            self.service.get_available_transitions(
                self.ctx.agent2, ticket.id, now=NOW
            )

        claimed = self._claimed()
        self.assertEqual(
            self.service.get_available_transitions(
                self.ctx.agent, claimed.id, now=NOW
            ),
            [STATUS_PENDING, STATUS_RESOLVED],
        )
        pending = self.service.update_status(
            self.ctx.agent, claimed.id, STATUS_PENDING, now=NOW
        )
        self.assertEqual(
            self.service.get_available_transitions(
                self.ctx.agent, pending.id, now=NOW
            ),
            [STATUS_IN_PROGRESS, STATUS_RESOLVED],
        )
        resolved = self._resolved()
        self.assertEqual(
            self.service.get_available_transitions(
                self.ctx.agent, resolved.id, now=NOW
            ),
            [STATUS_CLOSED],
        )
        closed = self._closed()
        self.assertEqual(
            self.service.get_available_transitions(
                self.ctx.agent, closed.id, now=NOW
            ),
            [],
        )
        with self.assertRaises(PermissionDenied):
            self.service.get_available_transitions(
                self.ctx.inactive_agent, closed.id, now=NOW
            )

    def test_can_reopen_ticket_checks_status_window_and_visibility(self):
        ticket = self._resolved()
        resolved_at = NOW + timedelta(hours=1)
        deadline = resolved_at + timedelta(hours=48)

        self.assertTrue(
            self.service.can_reopen_ticket(
                self.ctx.requester, ticket.id, now=resolved_at
            )
        )
        self.assertTrue(
            self.service.can_reopen_ticket(
                self.ctx.requester, ticket.id, now=deadline
            )
        )
        self.assertFalse(
            self.service.can_reopen_ticket(
                self.ctx.requester,
                ticket.id,
                now=deadline + timedelta(seconds=1),
            )
        )
        self.assertTrue(
            self.service.can_reopen_ticket(
                self.ctx.agent, ticket.id, now=resolved_at
            )
        )
        self.assertTrue(
            self.service.can_reopen_ticket(
                self.ctx.admin, ticket.id, now=resolved_at
            )
        )
        with self.assertRaises(PermissionDenied):
            self.service.can_reopen_ticket(
                self.ctx.agent2, ticket.id, now=resolved_at
            )
        with self.assertRaises(PermissionDenied):
            self.service.can_reopen_ticket(
                self.ctx.requester2, ticket.id, now=resolved_at
            )
        with self.assertRaises(PermissionDenied):
            self.service.can_reopen_ticket(
                self.ctx.inactive_agent, ticket.id, now=resolved_at
            )

        # Unassigned resolved tickets are visible to any active agent.
        raw = self.repos.tickets.get_by_id(ticket.id)
        raw.assigned_agent_id = None
        self.repos.tickets.save(raw)
        self.assertTrue(
            self.service.can_reopen_ticket(
                self.ctx.agent2, ticket.id, now=resolved_at
            )
        )

        self.assertFalse(
            self.service.can_reopen_ticket(
                self.ctx.requester, self._claimed().id, now=NOW
            )
        )
        self.assertFalse(
            self.service.can_reopen_ticket(
                self.ctx.requester, self._closed().id, now=NOW
            )
        )

    def test_invalid_update_status_paths_are_rejected(self):
        open_ticket = self._create()
        for target in (STATUS_PENDING, STATUS_RESOLVED, STATUS_CLOSED):
            with self.assertRaises(InvalidTransition):
                self.service.update_status(
                    self.ctx.agent, open_ticket.id, target, now=NOW
                )
        with self.assertRaises(InvalidTransition):
            self.service.update_status(
                self.ctx.agent,
                open_ticket.id,
                STATUS_IN_PROGRESS,
                now=NOW,
            )

        in_progress = self._claimed()
        for target in (STATUS_OPEN, STATUS_CLOSED):
            with self.assertRaises(InvalidTransition):
                self.service.update_status(
                    self.ctx.agent, in_progress.id, target, now=NOW
                )

        pending = self.service.update_status(
            self.ctx.agent, in_progress.id, STATUS_PENDING, now=NOW
        )
        for target in (STATUS_OPEN, STATUS_CLOSED):
            with self.assertRaises(InvalidTransition):
                self.service.update_status(
                    self.ctx.agent, pending.id, target, now=NOW
                )

        resolved = self.service.resolve_ticket(
            self.ctx.agent, pending.id, now=NOW
        )
        with self.assertRaises(InvalidTransition):
            self.service.update_status(
                self.ctx.agent, resolved.id, STATUS_PENDING, now=NOW
            )
        with self.assertRaises(InvalidTransition):
            self.service.update_status(
                self.ctx.agent, resolved.id, STATUS_IN_PROGRESS, now=NOW
            )
        with self.assertRaises(InvalidTransition):
            self.service.update_status(
                self.ctx.agent, resolved.id, STATUS_OPEN, now=NOW
            )

        closed = self.service.close_ticket(
            self.ctx.agent, resolved.id, now=NOW
        )
        for target in (STATUS_OPEN, STATUS_IN_PROGRESS, STATUS_PENDING, STATUS_RESOLVED):
            with self.assertRaises(InvalidTransition):
                self.service.update_status(
                    self.ctx.admin, closed.id, target, now=NOW
                )
        with self.assertRaises(PermissionDenied):
            self.service.update_status(
                self.ctx.requester, open_ticket.id, STATUS_PENDING, now=NOW
            )
        with self.assertRaises(PermissionDenied):
            self.service.update_status(
                self.ctx.inactive_agent,
                open_ticket.id,
                STATUS_PENDING,
                now=NOW,
            )

    def test_same_status_is_idempotent_and_not_logged(self):
        ticket = self._claimed()
        history_before = self.repos.history.list_by_ticket(ticket.id).total
        unchanged = self.service.update_status(
            self.ctx.agent, ticket.id, STATUS_IN_PROGRESS, now=NOW
        )
        self.assertEqual(unchanged.status, STATUS_IN_PROGRESS)
        self.assertEqual(
            self.repos.history.list_by_ticket(ticket.id).total,
            history_before,
        )


if __name__ == "__main__":
    unittest.main()

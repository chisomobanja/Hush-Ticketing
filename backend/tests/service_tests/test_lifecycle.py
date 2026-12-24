import unittest
from datetime import timedelta
from uuid import uuid4

from services.constants import (
    STATUS_CLOSED,
    STATUS_IN_PROGRESS,
    STATUS_OPEN,
    STATUS_PENDING,
    STATUS_RESOLVED,
    STATUSES,
)
from services.errors import (
    InvalidTransition,
    PermissionDenied,
    ValidationError,
)
from services.lifecycle import (
    ACTION_CLOSE,
    ACTION_CONFIRM_RESOLUTION,
    ACTION_MARK_PENDING,
    ACTION_REOPEN,
    ACTION_RESOLVE,
    ACTION_RESUME,
    ACTION_START,
    ALLOWED_TRANSITIONS,
    TRANSITION_ACTIONS,
    action_for_transition,
    available_status_actions,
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

    def test_status_action_metadata(self):
        expected_pairs = {
            (status, target)
            for status in STATUSES
            for target in ALLOWED_TRANSITIONS[status]
        }
        self.assertEqual(set(TRANSITION_ACTIONS), expected_pairs)
        self.assertEqual(
            action_for_transition(STATUS_OPEN, STATUS_IN_PROGRESS),
            ACTION_START,
        )
        self.assertEqual(
            action_for_transition(STATUS_IN_PROGRESS, STATUS_PENDING),
            ACTION_MARK_PENDING,
        )
        self.assertEqual(
            action_for_transition(STATUS_IN_PROGRESS, STATUS_RESOLVED),
            ACTION_RESOLVE,
        )
        self.assertEqual(
            action_for_transition(STATUS_PENDING, STATUS_IN_PROGRESS),
            ACTION_RESUME,
        )
        self.assertEqual(
            action_for_transition(STATUS_PENDING, STATUS_RESOLVED),
            ACTION_RESOLVE,
        )
        self.assertEqual(
            action_for_transition(STATUS_RESOLVED, STATUS_CLOSED),
            ACTION_CLOSE,
        )
        self.assertIsNone(
            action_for_transition(STATUS_OPEN, STATUS_CLOSED)
        )
        self.assertIsNone(action_for_transition("unknown", STATUS_OPEN))

        self.assertEqual(
            available_status_actions(STATUS_OPEN, has_assignee=True),
            (ACTION_START,),
        )
        self.assertEqual(
            available_status_actions(STATUS_OPEN, has_assignee=False),
            (),
        )
        self.assertEqual(
            available_status_actions(STATUS_IN_PROGRESS),
            (ACTION_MARK_PENDING, ACTION_RESOLVE),
        )
        self.assertEqual(
            available_status_actions(STATUS_PENDING),
            (ACTION_RESUME, ACTION_RESOLVE),
        )
        self.assertEqual(
            available_status_actions(STATUS_RESOLVED),
            (ACTION_CLOSE,),
        )
        self.assertEqual(available_status_actions(STATUS_CLOSED), ())
        self.assertEqual(available_status_actions("unknown"), ())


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

    def test_requester_confirms_resolution_closes_and_logs(self):
        ticket = self._resolved()
        resolved_at = NOW + timedelta(hours=1)
        notifs_before = len(
            self.repos.notifications.list_for_user(
                self.ctx.agent.id
            ).items
        )
        closed = self.service.confirm_resolution(
            self.ctx.requester,
            ticket.id,
            now=NOW + timedelta(hours=2),
        )
        self.assertEqual(closed.status, STATUS_CLOSED)
        self.assertEqual(closed.closed_at, NOW + timedelta(hours=2))
        self.assertEqual(closed.resolved_at, resolved_at)
        self.assertEqual(closed.updated_at, NOW + timedelta(hours=2))

        entry = self.repos.history.list_by_ticket(ticket.id).items[0]
        self.assertEqual(entry.field_changed, "status")
        self.assertEqual(entry.old_value, STATUS_RESOLVED)
        self.assertEqual(entry.new_value, STATUS_CLOSED)
        self.assertEqual(entry.changed_by, self.ctx.requester.id)
        self.assertEqual(entry.created_at, NOW + timedelta(hours=2))

        agent_notifs = self.repos.notifications.list_for_user(
            self.ctx.agent.id
        ).items
        self.assertEqual(len(agent_notifs), notifs_before + 1)
        self.assertIn("confirmed resolved", agent_notifs[0].title)

        # Already closed tickets are not auto-closed or confirmed again.
        self.assertEqual(
            self.service.auto_close_resolved_tickets(
                self.ctx.admin.id,
                now=NOW + timedelta(hours=10),
            ),
            [],
        )
        with self.assertRaises(InvalidTransition):
            self.service.confirm_resolution(
                self.ctx.requester,
                ticket.id,
                now=NOW + timedelta(hours=3),
            )

    def test_confirm_resolution_permissions_and_state(self):
        ticket = self._resolved()
        for actor in (self.ctx.agent, self.ctx.admin, self.ctx.requester2):
            with self.assertRaises(PermissionDenied):
                self.service.confirm_resolution(
                    actor, ticket.id, now=NOW + timedelta(hours=2)
                )

        open_ticket = self._create()
        with self.assertRaises(InvalidTransition):
            self.service.confirm_resolution(
                self.ctx.requester, open_ticket.id, now=NOW
            )
        in_progress = self._claimed()
        with self.assertRaises(InvalidTransition):
            self.service.confirm_resolution(
                self.ctx.requester, in_progress.id, now=NOW
            )
        closed = self.service.close_ticket(
            self.ctx.agent, ticket.id, now=NOW + timedelta(hours=2)
        )
        with self.assertRaises(InvalidTransition):
            self.service.confirm_resolution(
                self.ctx.requester, closed.id, now=NOW + timedelta(hours=3)
            )

        self.ctx.requester.is_active = False
        try:
            with self.assertRaises(PermissionDenied):
                self.service.confirm_resolution(
                    self.ctx.requester,
                    self._resolved().id,
                    now=NOW + timedelta(hours=2),
                )
        finally:
            self.ctx.requester.is_active = True

    def test_can_confirm_resolution(self):
        ticket = self._resolved()
        self.assertTrue(
            self.service.can_confirm_resolution(
                self.ctx.requester, ticket.id
            )
        )
        self.assertFalse(
            self.service.can_confirm_resolution(self.ctx.agent, ticket.id)
        )
        self.assertFalse(
            self.service.can_confirm_resolution(self.ctx.admin, ticket.id)
        )
        with self.assertRaises(PermissionDenied):
            self.service.can_confirm_resolution(
                self.ctx.requester2, ticket.id
            )

        self.assertFalse(
            self.service.can_confirm_resolution(
                self.ctx.requester, self._claimed().id
            )
        )
        closed = self.service.close_ticket(
            self.ctx.agent, ticket.id, now=NOW + timedelta(hours=2)
        )
        self.assertFalse(
            self.service.can_confirm_resolution(
                self.ctx.requester, closed.id
            )
        )

        self.ctx.requester.is_active = False
        try:
            with self.assertRaises(PermissionDenied):
                self.service.can_confirm_resolution(
                    self.ctx.requester, self._resolved().id
                )
        finally:
            self.ctx.requester.is_active = True

    def test_confirmation_notifies_support_queue_when_unassigned(self):
        ticket = self._resolved()
        raw = self.repos.tickets.get_by_id(ticket.id)
        raw.assigned_agent_id = None
        self.repos.tickets.save(raw)

        counts_before = {
            user.id: self.repos.notifications.unread_count(user.id)
            for user in (
                self.ctx.admin,
                self.ctx.agent,
                self.ctx.agent2,
                self.ctx.inactive_agent,
                self.ctx.requester,
            )
        }
        self.service.confirm_resolution(
            self.ctx.requester,
            ticket.id,
            now=NOW + timedelta(hours=2),
        )
        for user in (self.ctx.admin, self.ctx.agent, self.ctx.agent2):
            self.assertEqual(
                self.repos.notifications.unread_count(user.id),
                counts_before[user.id] + 1,
            )
            latest = self.repos.notifications.list_for_user(user.id).items[0]
            self.assertIn("confirmed resolved", latest.title)
        self.assertEqual(
            self.repos.notifications.unread_count(self.ctx.inactive_agent.id),
            counts_before[self.ctx.inactive_agent.id],
        )
        self.assertEqual(
            self.repos.notifications.unread_count(self.ctx.requester.id),
            counts_before[self.ctx.requester.id],
        )

    def test_get_available_actions_by_status_and_role(self):
        ticket = self._create()
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.agent, ticket.id, now=NOW
            ),
            [],
        )
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.requester, ticket.id, now=NOW
            ),
            [],
        )

        raw = self.repos.tickets.get_by_id(ticket.id)
        raw.assigned_agent_id = self.ctx.agent.id
        self.repos.tickets.save(raw)
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.agent, ticket.id, now=NOW
            ),
            [ACTION_START],
        )
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.admin, ticket.id, now=NOW
            ),
            [ACTION_START],
        )
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.requester, ticket.id, now=NOW
            ),
            [],
        )

        claimed = self._claimed()
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.agent, claimed.id, now=NOW
            ),
            [ACTION_MARK_PENDING, ACTION_RESOLVE],
        )
        pending = self.service.update_status(
            self.ctx.agent, claimed.id, STATUS_PENDING, now=NOW
        )
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.agent, pending.id, now=NOW
            ),
            [ACTION_RESUME, ACTION_RESOLVE],
        )

        resolved = self._resolved()
        resolved_at = NOW + timedelta(hours=1)
        within = resolved_at + timedelta(hours=1)
        outside = resolved_at + timedelta(hours=48, seconds=1)
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.agent, resolved.id, now=within
            ),
            [ACTION_CLOSE, ACTION_REOPEN],
        )
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.admin, resolved.id, now=within
            ),
            [ACTION_CLOSE, ACTION_REOPEN],
        )
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.agent, resolved.id, now=outside
            ),
            [ACTION_CLOSE],
        )
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.requester, resolved.id, now=within
            ),
            [ACTION_CONFIRM_RESOLUTION, ACTION_REOPEN],
        )
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.requester, resolved.id, now=outside
            ),
            [ACTION_CONFIRM_RESOLUTION],
        )
        with self.assertRaises(PermissionDenied):
            self.service.get_available_actions(
                self.ctx.agent2, resolved.id, now=within
            )
        with self.assertRaises(PermissionDenied):
            self.service.get_available_actions(
                self.ctx.inactive_agent, resolved.id, now=within
            )

        closed = self.service.close_ticket(
            self.ctx.agent, resolved.id, now=NOW + timedelta(hours=2)
        )
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.agent, closed.id, now=within
            ),
            [],
        )
        self.assertEqual(
            self.service.get_available_actions(
                self.ctx.requester, closed.id, now=within
            ),
            [],
        )

    def test_auto_close_requires_existing_system_actor(self):
        ticket = self._resolved()
        later = NOW + timedelta(hours=1) + timedelta(hours=48)
        for bad_actor in (None, uuid4()):
            with self.assertRaises(ValidationError):
                self.service.auto_close_resolved_tickets(
                    bad_actor, now=later
                )
        stored = self.repos.tickets.get_by_id(ticket.id)
        self.assertEqual(stored.status, STATUS_RESOLVED)


if __name__ == "__main__":
    unittest.main()

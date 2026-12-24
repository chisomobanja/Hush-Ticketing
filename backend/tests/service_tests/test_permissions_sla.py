import unittest
from dataclasses import replace
from datetime import timedelta

from services.constants import (
    PRIORITY_HIGH,
    PRIORITY_MEDIUM,
    STATUS_CLOSED,
    STATUS_IN_PROGRESS,
    STATUS_OPEN,
    STATUS_RESOLVED,
)
from services.entities import SlaPolicy, Ticket
from services.errors import ConfigurationError, PermissionDenied
from services.permissions import (
    can_view_ticket,
    require_admin,
    require_support,
    require_view_ticket,
)
from services.sla import (
    SlaService,
    compute_due_at,
    compute_first_response_deadline,
    is_first_response_breached,
    is_resolution_breached,
    is_within_reopen_window,
    reopen_deadline,
)

from .common import NOW, seed


class PermissionTests(unittest.TestCase):
    def setUp(self):
        self.repos, self.ctx = seed()
        self.ticket = Ticket(
            title="Broken laptop",
            description="Does not boot",
            requester_id=self.ctx.requester.id,
            assigned_agent_id=None,
        )

    def test_end_user_sees_own_ticket_only(self):
        self.assertTrue(can_view_ticket(self.ctx.requester, self.ticket))
        self.assertFalse(can_view_ticket(self.ctx.requester2, self.ticket))

    def test_agent_sees_unassigned_and_own_assigned_only(self):
        self.assertTrue(can_view_ticket(self.ctx.agent, self.ticket))
        assigned = replace(self.ticket, assigned_agent_id=self.ctx.agent.id)
        self.assertTrue(can_view_ticket(self.ctx.agent, assigned))
        self.assertFalse(can_view_ticket(self.ctx.agent2, assigned))

    def test_admin_sees_all(self):
        assigned = replace(self.ticket, assigned_agent_id=self.ctx.agent.id)
        self.assertTrue(can_view_ticket(self.ctx.admin, assigned))

    def test_inactive_actor_is_denied(self):
        with self.assertRaises(PermissionDenied):
            require_view_ticket(
                replace(self.ctx.admin, is_active=False), self.ticket
            )

    def test_role_guards(self):
        with self.assertRaises(PermissionDenied):
            require_admin(self.ctx.agent)
        with self.assertRaises(PermissionDenied):
            require_support(self.ctx.requester)
        require_support(self.ctx.agent)
        require_support(self.ctx.admin)


class SlaTests(unittest.TestCase):
    def setUp(self):
        self.repos, self.ctx = seed()
        self.service = SlaService(self.repos)
        self.created = NOW - timedelta(hours=3)
        self.ticket = Ticket(
            title="VPN down",
            description="Cannot connect",
            requester_id=self.ctx.requester.id,
            priority=PRIORITY_MEDIUM,
            created_at=self.created,
            updated_at=self.created,
        )

    def test_due_at_uses_resolution_minutes(self):
        policy = SlaPolicy(
            priority=PRIORITY_MEDIUM,
            first_response_minutes=120,
            resolution_minutes=480,
        )
        self.assertEqual(
            compute_due_at(self.created, policy),
            self.created + timedelta(minutes=480),
        )
        self.assertEqual(
            self.service.due_at_for(self.created, PRIORITY_MEDIUM),
            self.created + timedelta(minutes=480),
        )

    def test_first_response_deadline_and_breach(self):
        policy = SlaPolicy(
            priority=PRIORITY_HIGH,
            first_response_minutes=60,
            resolution_minutes=240,
        )
        deadline = compute_first_response_deadline(self.created, policy)
        self.assertEqual(deadline, self.created + timedelta(minutes=60))
        self.assertFalse(
            is_first_response_breached(
                self.ticket, policy, deadline - timedelta(seconds=1)
            )
        )
        self.assertTrue(
            is_first_response_breached(
                self.ticket, policy, deadline + timedelta(seconds=1)
            )
        )
        responded = replace(self.ticket, first_responded_at=NOW)
        self.assertFalse(
            is_first_response_breached(responded, policy, deadline + timedelta(days=2))
        )

    def test_resolution_breach_ignores_resolved_and_closed(self):
        due = self.created + timedelta(minutes=30)
        ticket = replace(self.ticket, due_at=due)
        self.assertFalse(is_resolution_breached(ticket, due))
        self.assertTrue(
            is_resolution_breached(ticket, due + timedelta(seconds=1))
        )
        for status in (STATUS_RESOLVED, STATUS_CLOSED):
            self.assertFalse(
                is_resolution_breached(
                    replace(ticket, status=status),
                    due + timedelta(days=1),
                )
            )

    def test_reopen_window(self):
        resolved = replace(
            self.ticket,
            status=STATUS_RESOLVED,
            resolved_at=NOW - timedelta(hours=47),
        )
        self.assertEqual(
            reopen_deadline(resolved), resolved.resolved_at + timedelta(hours=48)
        )
        self.assertTrue(is_within_reopen_window(resolved, NOW))
        self.assertTrue(
            is_within_reopen_window(resolved, NOW + timedelta(hours=1))
        )
        self.assertFalse(
            is_within_reopen_window(
                resolved, NOW + timedelta(hours=1, seconds=1)
            )
        )
        self.assertFalse(
            is_within_reopen_window(
                replace(resolved, resolved_at=None), NOW
            )
        )

    def test_missing_policy_raises_configuration_error(self):
        with self.assertRaises(ConfigurationError):
            self.service.due_at_for(self.created, "unknown")
        # Remove policy for low priority in fake repo.
        del self.repos.sla_policies.items["low"]
        with self.assertRaises(ConfigurationError):
            self.service.due_at_for(self.created, "low")


if __name__ == "__main__":
    unittest.main()

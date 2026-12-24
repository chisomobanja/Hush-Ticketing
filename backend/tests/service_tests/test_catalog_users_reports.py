import unittest
from datetime import timedelta
from uuid import uuid4

from services.catalog import CategoryService, SlaPolicyService
from services.comments import CommentService
from services.constants import (
    PRIORITY_CRITICAL,
    PRIORITY_HIGH,
    PRIORITY_LOW,
    PRIORITY_MEDIUM,
    ROLE_AGENT,
    ROLE_END_USER,
    STATUS_PENDING,
    STATUS_RESOLVED,
)
from services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from services.reports import ReportService, admin_report_csv
from services.tickets import TicketService
from services.users import UserService

from .common import NOW, seed


class CatalogAndUserTests(unittest.TestCase):
    def setUp(self):
        self.repos, self.ctx = seed()
        self.categories = CategoryService(self.repos)
        self.policies = SlaPolicyService(self.repos)
        self.users = UserService(self.repos)

    # ------------------------------------------------------------- categories
    def test_category_create_update_and_duplicate(self):
        created = self.categories.create_category(
            self.ctx.admin,
            "  Network  ",
            " Connectivity issues ",
            now=NOW,
        )
        self.assertEqual(created.name, "Network")
        self.assertEqual(created.description, "Connectivity issues")
        self.assertIsNotNone(created.id)
        with self.assertRaises(ConflictError):
            self.categories.create_category(self.ctx.admin, "network")
        with self.assertRaises(PermissionDenied):
            self.categories.create_category(self.ctx.agent, "Access")
        with self.assertRaises(ValidationError):
            self.categories.create_category(self.ctx.admin, "   ")
        with self.assertRaises(ValidationError):
            self.categories.create_category(self.ctx.admin, "x" * 81)

        updated = self.categories.update_category(
            self.ctx.admin,
            created.id,
            name="Networking",
            description="",
            is_active=False,
        )
        self.assertEqual(updated.name, "Networking")
        self.assertIsNone(updated.description)
        self.assertFalse(updated.is_active)
        with self.assertRaises(ConflictError):
            self.categories.update_category(
                self.ctx.admin, created.id, name="Hardware"
            )
        with self.assertRaises(NotFoundError):
            self.categories.update_category(self.ctx.admin, 999, name="Nope")
        with self.assertRaises(ValidationError):
            self.categories.update_category(self.ctx.admin, created.id)
        with self.assertRaises(ValidationError):
            self.categories.update_category(
                self.ctx.admin, created.id, is_active="yes"
            )

    def test_category_listing_active_filter_by_role(self):
        # seeded: Hardware, Software (active), Retired (inactive)
        self.assertEqual(len(self.categories.list_categories(self.ctx.admin)), 3)
        self.assertEqual(
            len(self.categories.list_categories(self.ctx.admin, active_only=True)), 2
        )
        # end users only ever see active categories
        end_user_view = self.categories.list_categories(self.ctx.requester)
        self.assertEqual({c.name for c in end_user_view}, {"Hardware", "Software"})

    # ------------------------------------------------------------ SLA policies
    def test_sla_policy_upsert_and_list(self):
        policies = self.policies.list_policies(self.ctx.agent)
        self.assertEqual(len(policies), 4)
        with self.assertRaises(PermissionDenied):
            self.policies.list_policies(self.ctx.requester)

        updated = self.policies.upsert_policy(
            self.ctx.admin, PRIORITY_HIGH, 45, 200, now=NOW
        )
        self.assertEqual(updated.first_response_minutes, 45)
        self.assertEqual(updated.resolution_minutes, 200)
        self.assertEqual(updated.updated_at, NOW)
        created = self.policies.upsert_policy(
            self.ctx.admin, "critical", 15, 90, now=NOW
        )
        self.assertEqual(created.priority, "critical")
        self.assertEqual(created.first_response_minutes, 15)
        self.assertEqual(
            len(self.repos.sla_policies.items), 4
        )
        with self.assertRaises(PermissionDenied):
            self.policies.upsert_policy(self.ctx.agent, "low", 1, 2)
        for priority, first, resolution in (
            ("urgent", 10, 10),
            ("low", 0, 10),
            ("low", 10, -5),
            ("low", True, 10),
            ("low", 10, "20"),
        ):
            with self.assertRaises(ValidationError):
                self.policies.upsert_policy(
                    self.ctx.admin, priority, first, resolution
                )

    # ------------------------------------------------------------------ users
    def test_user_listing_get_and_role_updates(self):
        page = self.users.list_users(self.ctx.admin, role=ROLE_AGENT)
        self.assertEqual(page.total, 3)
        active_agents = self.users.list_users(
            self.ctx.admin, role=ROLE_AGENT, is_active=True
        )
        self.assertEqual(active_agents.total, 2)
        with self.assertRaises(PermissionDenied):
            self.users.list_users(self.ctx.agent)
        with self.assertRaises(ValidationError):
            self.users.list_users(self.ctx.admin, role="boss")
        with self.assertRaises(ValidationError):
            self.users.list_users(self.ctx.admin, is_active="yes")

        # self lookup allowed; others only admin
        self.assertEqual(
            self.users.get_user(self.ctx.requester, self.ctx.requester.id).id,
            self.ctx.requester.id,
        )
        with self.assertRaises(PermissionDenied):
            self.users.get_user(self.ctx.requester, self.ctx.requester2.id)
        self.assertEqual(
            self.users.get_user(self.ctx.admin, self.ctx.requester2.id).id,
            self.ctx.requester2.id,
        )
        with self.assertRaises(NotFoundError):
            self.users.get_user(self.ctx.admin, uuid4())

        promoted = self.users.update_role(
            self.ctx.admin, self.ctx.requester.id, "agent", now=NOW
        )
        self.assertEqual(promoted.role, ROLE_AGENT)
        self.assertEqual(promoted.updated_at, NOW)
        same = self.users.update_role(
            self.ctx.admin, self.ctx.requester.id, "agent", now=NOW + timedelta(hours=1)
        )
        self.assertEqual(same.updated_at, NOW)
        with self.assertRaises(ConflictError):
            self.users.update_role(self.ctx.admin, self.ctx.admin.id, "agent")
        with self.assertRaises(PermissionDenied):
            self.users.update_role(self.ctx.agent, self.ctx.requester.id, "admin")
        with self.assertRaises(ValidationError):
            self.users.update_role(self.ctx.admin, self.ctx.requester.id, "boss")
        with self.assertRaises(NotFoundError):
            self.users.update_role(self.ctx.admin, uuid4(), "agent")

    def test_user_activation_guards(self):
        deactivated = self.users.set_active(
            self.ctx.admin, self.ctx.requester.id, False, now=NOW
        )
        self.assertFalse(deactivated.is_active)
        reactivated = self.users.set_active(
            self.ctx.admin, self.ctx.requester.id, True, now=NOW + timedelta(hours=1)
        )
        self.assertTrue(reactivated.is_active)
        with self.assertRaises(ConflictError):
            self.users.set_active(self.ctx.admin, self.ctx.admin.id, False)
        with self.assertRaises(PermissionDenied):
            self.users.set_active(self.ctx.agent, self.ctx.requester.id, False)
        with self.assertRaises(ValidationError):
            self.users.set_active(self.ctx.admin, self.ctx.requester.id, "no")
        with self.assertRaises(NotFoundError):
            self.users.set_active(self.ctx.admin, uuid4(), False)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.repos, self.ctx = seed()
        self.tickets = TicketService(self.repos)
        self.comments = CommentService(self.repos)
        self.reports = ReportService(self.repos)

        # T1: critical, unassigned, open, overdue + first response breached
        self.t1 = self.tickets.create_ticket(
            self.ctx.requester,
            "Server down",
            "Production outage",
            self.ctx.hardware.id,
            priority=PRIORITY_CRITICAL,
            now=NOW - timedelta(hours=3),
        )
        # T2: medium, claimed, first responded within SLA, in progress
        self.t2 = self.tickets.create_ticket(
            self.ctx.requester,
            "Software install",
            "Need IDE",
            self.ctx.software.id,
            priority=PRIORITY_MEDIUM,
            now=NOW - timedelta(hours=1),
        )
        self.tickets.claim_ticket(
            self.ctx.agent, self.t2.id, now=NOW - timedelta(hours=1)
        )
        self.comments.add_comment(
            self.ctx.agent,
            self.t2.id,
            "Installing now",
            now=NOW - timedelta(minutes=30),
        )
        # T3: high, assigned agent2, resolved
        self.t3 = self.tickets.create_ticket(
            self.ctx.requester2,
            "VPN issue",
            "Cannot connect",
            self.ctx.hardware.id,
            priority=PRIORITY_HIGH,
            now=NOW - timedelta(hours=2),
        )
        self.tickets.claim_ticket(
            self.ctx.agent2, self.t3.id, now=NOW - timedelta(hours=2)
        )
        self.tickets.resolve_ticket(
            self.ctx.agent2, self.t3.id, now=NOW - timedelta(hours=1)
        )
        # T4: low, assigned agent2, resolved then closed
        self.t4 = self.tickets.create_ticket(
            self.ctx.requester2,
            "Mouse replacement",
            "Left click broken",
            self.ctx.software.id,
            priority=PRIORITY_LOW,
            now=NOW - timedelta(hours=5),
        )
        self.tickets.claim_ticket(
            self.ctx.agent2, self.t4.id, now=NOW - timedelta(hours=5)
        )
        self.tickets.resolve_ticket(
            self.ctx.agent2, self.t4.id, now=NOW - timedelta(hours=4)
        )
        self.tickets.close_ticket(
            self.ctx.agent2, self.t4.id, now=NOW - timedelta(hours=3)
        )
        # T5: medium, assigned agent2, pending (first response deadline == NOW)
        self.t5 = self.tickets.create_ticket(
            self.ctx.requester2,
            "Account locked",
            "Need unlock",
            self.ctx.hardware.id,
            priority=PRIORITY_MEDIUM,
            now=NOW - timedelta(hours=2),
        )
        self.tickets.claim_ticket(
            self.ctx.agent2, self.t5.id, now=NOW - timedelta(hours=2)
        )
        self.tickets.update_status(
            self.ctx.agent2,
            self.t5.id,
            STATUS_PENDING,
            now=NOW - timedelta(hours=1),
        )

    def test_end_user_dashboard(self):
        dash = self.reports.end_user_dashboard(self.ctx.requester)
        self.assertEqual(
            (dash.open, dash.in_progress, dash.pending, dash.resolved, dash.closed),
            (1, 1, 0, 0, 0),
        )
        self.assertEqual(dash.total, 2)
        dash2 = self.reports.end_user_dashboard(self.ctx.requester2)
        self.assertEqual(
            (dash2.open, dash2.in_progress, dash2.pending, dash2.resolved, dash2.closed),
            (0, 0, 1, 1, 1),
        )
        self.assertEqual(dash2.total, 3)

    def test_agent_dashboard_metrics(self):
        dash = self.reports.agent_dashboard(self.ctx.agent, now=NOW)
        self.assertEqual(dash.total_open, 3)
        self.assertEqual(dash.unassigned, 1)
        self.assertEqual(dash.high_priority, 1)
        self.assertEqual(dash.overdue, 1)
        self.assertEqual(dash.first_response_breached, 1)
        with self.assertRaises(PermissionDenied):
            self.reports.agent_dashboard(self.ctx.requester, now=NOW)

    def test_admin_report_and_csv(self):
        report = self.reports.admin_report(
            self.ctx.admin,
            date_from=NOW - timedelta(hours=6),
            date_to=NOW + timedelta(hours=1),
            now=NOW,
        )
        by_category = {
            r.category_name: r.count for r in report.volume_by_category
        }
        self.assertEqual(by_category, {"Hardware": 3, "Software": 2})
        by_priority = {r.priority: r.count for r in report.volume_by_priority}
        self.assertEqual(
            by_priority,
            {"critical": 1, "high": 1, "medium": 2, "low": 1},
        )
        self.assertEqual(report.average_first_response_minutes, 30.0)
        self.assertEqual(report.average_resolution_minutes, 60.0)
        self.assertEqual(len(report.resolved_per_agent), 1)
        self.assertEqual(report.resolved_per_agent[0].agent_name, "Gina Agent")
        self.assertEqual(report.resolved_per_agent[0].resolved_count, 2)
        self.assertEqual(report.generated_at, NOW)

        csv_text = admin_report_csv(report)
        lines = csv_text.strip().splitlines()
        self.assertEqual(lines[0], "section,label,value")
        self.assertIn("volume_by_category,Hardware,3", lines)
        self.assertIn("volume_by_priority,medium,2", lines)
        self.assertIn("average_time_minutes,first_response,30.00", lines)
        self.assertIn("average_time_minutes,resolution,60.00", lines)
        self.assertIn("resolved_per_agent,Gina Agent,2", lines)

    def test_admin_report_permissions_and_validation(self):
        with self.assertRaises(PermissionDenied):
            self.reports.admin_report(self.ctx.agent)
        with self.assertRaises(PermissionDenied):
            self.reports.admin_report(self.ctx.requester)
        with self.assertRaises(ValidationError):
            self.reports.admin_report(
                self.ctx.admin,
                date_from=NOW,
                date_to=NOW - timedelta(hours=1),
            )
        # Narrower range includes only T2 (created NOW-1h) in volume/avg,
        # while resolved_per_agent uses resolved_at (T3 resolved NOW-1h).
        report = self.reports.admin_report(
            self.ctx.admin,
            date_from=NOW - timedelta(minutes=90),
            date_to=NOW,
            now=NOW,
        )
        self.assertEqual(
            [(r.category_name, r.count) for r in report.volume_by_category],
            [("Software", 1)],
        )
        self.assertEqual(
            [(r.priority, r.count) for r in report.volume_by_priority],
            [("medium", 1)],
        )
        self.assertEqual(report.average_first_response_minutes, 30.0)
        self.assertIsNone(report.average_resolution_minutes)
        self.assertEqual(
            [(r.agent_name, r.resolved_count) for r in report.resolved_per_agent],
            [("Gina Agent", 1)],
        )


if __name__ == "__main__":
    unittest.main()

"""Tests for lifecycle repositories, controller helpers and HTTP wiring."""

from __future__ import annotations

import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

import controllers.ticket_controller as ticket_controller
from controllers.ticket_controller import (
    TicketController,
    actor_from_current_user,
    serialize_history,
    serialize_page,
    serialize_ticket,
    service_error_to_http,
)
from repositories.ticket_lifecycle_repositories import (
    SqlCategoryRepository,
    SqlHistoryRepository,
    SqlNotificationRepository,
    SqlSlaPolicyRepository,
    SqlTicketRepository,
    SqlUserRepository,
    TicketLifecycleRepositories,
    build_ticket_filter_clause,
    history_from_row,
    notification_from_row,
    ticket_from_row,
    user_from_row,
)
from services.constants import (
    PRIORITY_CRITICAL,
    STATUS_CLOSED,
    STATUS_IN_PROGRESS,
    STATUS_OPEN,
    STATUS_PENDING,
    STATUS_RESOLVED,
)
from services.contracts import Page, TicketFilters
from services.entities import Notification, Ticket, TicketHistory, User
from services.errors import (
    ConfigurationError,
    ConflictError,
    InvalidTransition,
    NotFoundError,
    PermissionDenied,
    ServiceError,
    ValidationError,
)
from services.lifecycle import (
    ACTION_CONFIRM_RESOLUTION,
    ACTION_MARK_PENDING,
    ACTION_REOPEN,
    ACTION_RESOLVE,
)
from services.tickets import TicketService

from .common import NOW, seed

try:
    from routes.ticket_routes import router as ticket_router
except Exception:  # pragma: no cover - depends on optional runtime deps
    ticket_router = None


class FakeSession:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def auth_user(user: User) -> dict:
    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "department": user.department,
    }


class StubHttpError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def _stub_raise_http(err: ServiceError) -> None:
    status_code, detail = service_error_to_http(err)
    raise StubHttpError(status_code, detail)


class ControllerHelperTests(unittest.TestCase):
    def test_service_error_to_http_mapping(self):
        expected = [
            (ValidationError("bad"), 400),
            (PermissionDenied("no"), 403),
            (NotFoundError("missing"), 404),
            (ConflictError("conflict"), 409),
            (InvalidTransition("invalid"), 409),
            (ConfigurationError("config"), 500),
            (ServiceError("unknown"), 500),
        ]
        for err, code in expected:
            with self.subTest(err=type(err).__name__):
                status_code, detail = service_error_to_http(err)
                self.assertEqual(status_code, code)
                self.assertEqual(detail, str(err))

    def test_actor_from_current_user(self):
        user = User(
            full_name="Rita Requester",
            email="rita@example.com",
            role="end_user",
            department="Finance",
        )
        actor = actor_from_current_user(auth_user(user))
        self.assertIsInstance(actor, User)
        self.assertEqual(actor.id, user.id)
        self.assertEqual(actor.full_name, user.full_name)
        self.assertEqual(actor.email, user.email)
        self.assertEqual(actor.role, user.role)
        self.assertEqual(actor.department, "Finance")
        self.assertTrue(actor.is_active)

        self.assertIs(actor_from_current_user(user), user)

        with self.assertRaises(ValidationError):
            actor_from_current_user({"id": "not-a-uuid", "role": "agent"})
        with self.assertRaises(ValidationError):
            actor_from_current_user({"role": "agent"})

    def test_serialize_ticket_and_history(self):
        ticket_id = uuid4()
        requester_id = uuid4()
        agent_id = uuid4()
        created = NOW
        resolved = NOW + timedelta(hours=1)
        ticket = Ticket(
            id=ticket_id,
            ticket_code="TCK-1001",
            title="Printer jam",
            description="Paper stuck",
            requester_id=requester_id,
            assigned_agent_id=agent_id,
            status=STATUS_RESOLVED,
            priority="high",
            category_id=2,
            resolved_at=resolved,
            due_at=created + timedelta(hours=8),
            created_at=created,
            updated_at=resolved,
        )
        payload = serialize_ticket(ticket)
        self.assertEqual(payload["id"], str(ticket_id))
        self.assertEqual(payload["requester_id"], str(requester_id))
        self.assertEqual(payload["assigned_agent_id"], str(agent_id))
        self.assertEqual(payload["status"], STATUS_RESOLVED)
        self.assertEqual(payload["resolved_at"], resolved.isoformat())
        self.assertIsNone(payload["closed_at"])
        self.assertIsNone(payload["first_responded_at"])
        self.assertEqual(payload["created_at"], created.isoformat())

        ticket.assigned_agent_id = None
        self.assertIsNone(serialize_ticket(ticket)["assigned_agent_id"])

        entry = TicketHistory(
            ticket_id=ticket_id,
            changed_by=agent_id,
            field_changed="status",
            old_value=STATUS_IN_PROGRESS,
            new_value=STATUS_RESOLVED,
            created_at=resolved,
        )
        history_payload = serialize_history(entry)
        self.assertEqual(history_payload["id"], str(entry.id))
        self.assertEqual(history_payload["ticket_id"], str(ticket_id))
        self.assertEqual(history_payload["changed_by"], str(agent_id))
        self.assertEqual(history_payload["old_value"], STATUS_IN_PROGRESS)
        self.assertEqual(history_payload["new_value"], STATUS_RESOLVED)
        self.assertEqual(history_payload["created_at"], resolved.isoformat())

    def test_serialize_page(self):
        ticket = Ticket(
            title="A",
            description="B",
            requester_id=uuid4(),
            ticket_code="TCK-1001",
        )
        page = Page(
            items=[ticket], total=3, page=1, page_size=1
        )
        payload = serialize_page(page, serialize_ticket)
        self.assertEqual(len(payload["items"]), 1)
        self.assertEqual(payload["total"], 3)
        self.assertEqual(payload["total_pages"], 3)
        self.assertTrue(payload["has_next"])
        self.assertFalse(payload["has_previous"])


class RepositoryHelperTests(unittest.TestCase):
    def test_build_ticket_filter_clause_empty(self):
        query = build_ticket_filter_clause(TicketFilters())
        self.assertEqual(query.where, "")
        self.assertEqual(query.params, {})
        self.assertEqual(query.expanding, ())

    def test_build_ticket_filter_clause_all_filters(self):
        requester_id = uuid4()
        agent_id = uuid4()
        viewer_id = uuid4()
        date_from = NOW - timedelta(days=2)
        date_to = NOW + timedelta(days=2)
        due_before = NOW + timedelta(days=1)
        query = build_ticket_filter_clause(
            TicketFilters(
                search="printer jam",
                statuses=(STATUS_OPEN, STATUS_PENDING),
                priorities=("high", "critical"),
                category_id=2,
                requester_id=requester_id,
                assigned_agent_id=agent_id,
                unassigned=False,
                unassigned_or_agent_id=viewer_id,
                date_from=date_from,
                date_to=date_to,
                due_before=due_before,
            )
        )
        self.assertTrue(query.where.startswith(" WHERE "))
        for fragment in (
            "POSITION(LOWER(CAST(:search AS text))",
            "status::text IN :statuses",
            "priority::text IN :priorities",
            "category_id = :category_id",
            "requester_id = CAST(:requester_id AS uuid)",
            "assigned_agent_id = CAST(:assigned_agent_id AS uuid)",
            "assigned_agent_id IS NOT NULL",
            "assigned_agent_id IS NULL OR",
            "created_at >= :date_from",
            "created_at <= :date_to",
            "due_at IS NOT NULL AND due_at < :due_before",
        ):
            self.assertIn(fragment, query.where)
        self.assertEqual(query.expanding, ("statuses", "priorities"))
        self.assertEqual(query.params["statuses"], [STATUS_OPEN, STATUS_PENDING])
        self.assertEqual(query.params["priorities"], ["high", "critical"])
        self.assertEqual(query.params["requester_id"], str(requester_id))
        self.assertEqual(query.params["assigned_agent_id"], str(agent_id))
        self.assertEqual(
            query.params["unassigned_or_agent_id"], str(viewer_id)
        )
        self.assertEqual(query.params["date_from"], date_from)
        self.assertEqual(query.params["due_before"], due_before)

    def test_build_ticket_filter_clause_unassigned_and_empty_sets(self):
        query = build_ticket_filter_clause(
            TicketFilters(unassigned=True, statuses=(), priorities=())
        )
        self.assertIn("assigned_agent_id IS NULL", query.where)
        self.assertIn("FALSE", query.where)
        self.assertNotIn("statuses", query.expanding)
        self.assertNotIn("statuses", query.params)
        self.assertNotIn("priorities", query.params)

    def test_row_mappers_normalize_ids(self):
        user_id = uuid4()
        user = user_from_row(
            {
                "id": str(user_id),
                "full_name": "Ada Admin",
                "email": "ada@example.com",
                "password_hash": "hash",
                "role": "admin",
                "department": "IT",
                "is_active": True,
                "created_at": NOW,
                "updated_at": NOW,
            }
        )
        self.assertIsInstance(user.id, UUID)
        self.assertEqual(user.id, user_id)
        self.assertEqual(user.role, "admin")

        ticket_id = uuid4()
        requester_id = uuid4()
        agent_id = uuid4()
        row = {
            "id": str(ticket_id),
            "ticket_code": "TCK-1001",
            "title": "VPN issue",
            "description": "Cannot connect",
            "status": STATUS_PENDING,
            "priority": "high",
            "category_id": 3,
            "requester_id": str(requester_id),
            "assigned_agent_id": str(agent_id),
            "first_responded_at": None,
            "resolved_at": None,
            "closed_at": None,
            "due_at": NOW + timedelta(hours=4),
            "satisfaction_rating": None,
            "satisfaction_feedback": None,
            "created_at": NOW,
            "updated_at": NOW,
        }
        ticket = ticket_from_row(row)
        self.assertIsInstance(ticket.id, UUID)
        self.assertIsInstance(ticket.requester_id, UUID)
        self.assertIsInstance(ticket.assigned_agent_id, UUID)
        self.assertEqual(ticket.assigned_agent_id, agent_id)

        row["assigned_agent_id"] = None
        self.assertIsNone(ticket_from_row(row).assigned_agent_id)

        changed_by = uuid4()
        history = history_from_row(
            {
                "id": str(uuid4()),
                "ticket_id": str(ticket_id),
                "changed_by": str(changed_by),
                "field_changed": "status",
                "old_value": "open",
                "new_value": "in_progress",
                "created_at": NOW,
            }
        )
        self.assertIsInstance(history.changed_by, UUID)

        notification = notification_from_row(
            {
                "id": str(uuid4()),
                "user_id": str(user_id),
                "ticket_id": None,
                "title": "Hello",
                "message": "World",
                "is_read": False,
                "created_at": NOW,
            }
        )
        self.assertIsInstance(notification.user_id, UUID)
        self.assertIsNone(notification.ticket_id)

    def test_lifecycle_bundle_constructs_all_repositories(self):
        bundle = TicketLifecycleRepositories(object())
        self.assertIsInstance(bundle.users, SqlUserRepository)
        self.assertIsInstance(bundle.categories, SqlCategoryRepository)
        self.assertIsInstance(bundle.sla_policies, SqlSlaPolicyRepository)
        self.assertIsInstance(bundle.tickets, SqlTicketRepository)
        self.assertIsInstance(bundle.history, SqlHistoryRepository)
        self.assertIsInstance(bundle.notifications, SqlNotificationRepository)


class ControllerLifecycleFlowTests(unittest.TestCase):
    def setUp(self):
        self.repos, self.ctx = seed()
        self.db = FakeSession()
        self.service = TicketService(self.repos)
        self.patcher = patch.object(
            ticket_controller, "build_service", return_value=self.service
        )
        self.patcher.start()
        self.repos_patcher = patch.object(
            ticket_controller, "build_repositories", return_value=self.repos
        )
        self.repos_patcher.start()

    def tearDown(self):
        self.repos_patcher.stop()
        self.patcher.stop()

    def _create(self, priority="medium"):
        return TicketController.create_ticket(
            self.db,
            auth_user(self.ctx.requester),
            {
                "title": "Printer jam",
                "description": "Paper stuck in tray",
                "category_id": self.ctx.hardware.id,
                "priority": priority,
            },
        )

    def test_full_lifecycle_flow_through_controller(self):
        created = self._create(priority="HIGH")
        ticket_id = created["id"]
        self.assertTrue(created["ticket_code"].startswith("TCK-"))
        self.assertEqual(created["status"], STATUS_OPEN)
        self.assertEqual(created["priority"], "high")
        self.assertEqual(self.db.commits, 1)
        self.assertEqual(self.db.rollbacks, 0)

        actions = TicketController.get_ticket_actions(
            self.db, auth_user(self.ctx.requester), ticket_id
        )
        self.assertEqual(actions["actions"], [])
        self.assertEqual(self.db.commits, 1)

        with patch.object(
            ticket_controller, "_raise_http", side_effect=_stub_raise_http
        ):
            with self.assertRaises(StubHttpError) as err:
                TicketController.update_status(
                    self.db,
                    auth_user(self.ctx.requester),
                    ticket_id,
                    STATUS_CLOSED,
                )
        self.assertEqual(err.exception.status_code, 403)
        self.assertEqual(self.db.rollbacks, 1)
        self.assertEqual(self.db.commits, 1)

        claimed = TicketController.claim_ticket(
            self.db, auth_user(self.ctx.agent), ticket_id
        )
        self.assertEqual(claimed["status"], STATUS_IN_PROGRESS)
        self.assertEqual(claimed["assigned_agent_id"], str(self.ctx.agent.id))

        actions = TicketController.get_ticket_actions(
            self.db, auth_user(self.ctx.agent), ticket_id
        )
        self.assertIn(ACTION_MARK_PENDING, actions["actions"])
        self.assertIn(ACTION_RESOLVE, actions["actions"])

        pending = TicketController.update_status(
            self.db, auth_user(self.ctx.agent), ticket_id, STATUS_PENDING
        )
        self.assertEqual(pending["status"], STATUS_PENDING)

        resumed = TicketController.update_status(
            self.db, auth_user(self.ctx.agent), ticket_id, STATUS_IN_PROGRESS
        )
        self.assertEqual(resumed["status"], STATUS_IN_PROGRESS)

        resolved = TicketController.resolve_ticket(
            self.db, auth_user(self.ctx.agent), ticket_id
        )
        self.assertEqual(resolved["status"], STATUS_RESOLVED)
        self.assertIsNotNone(resolved["resolved_at"])

        actions = TicketController.get_ticket_actions(
            self.db, auth_user(self.ctx.requester), ticket_id
        )
        self.assertIn(ACTION_CONFIRM_RESOLUTION, actions["actions"])
        self.assertIn(ACTION_REOPEN, actions["actions"])

        closed = TicketController.confirm_resolution(
            self.db, auth_user(self.ctx.requester), ticket_id
        )
        self.assertEqual(closed["status"], STATUS_CLOSED)
        self.assertIsNotNone(closed["closed_at"])
        self.assertEqual(self.db.rollbacks, 1)
        self.assertEqual(self.db.commits, 6)

        history = TicketController.get_ticket_history(
            self.db, auth_user(self.ctx.requester), ticket_id
        )
        self.assertGreaterEqual(history["total"], 5)
        self.assertEqual(history["items"][0]["field_changed"], "status")
        self.assertEqual(history["items"][0]["old_value"], STATUS_RESOLVED)
        self.assertEqual(history["items"][0]["new_value"], STATUS_CLOSED)
        self.assertEqual(self.db.commits, 6)

        fetched = TicketController.get_ticket(
            self.db, auth_user(self.ctx.requester), ticket_id
        )
        self.assertEqual(fetched["status"], STATUS_CLOSED)

    def test_assign_update_priority_and_reopen(self):
        created = self._create()
        ticket_id = created["id"]

        assigned = TicketController.assign_ticket(
            self.db,
            auth_user(self.ctx.admin),
            ticket_id,
            self.ctx.agent2.id,
        )
        self.assertEqual(assigned["status"], STATUS_IN_PROGRESS)
        self.assertEqual(
            assigned["assigned_agent_id"], str(self.ctx.agent2.id)
        )

        updated = TicketController.update_ticket(
            self.db,
            auth_user(self.ctx.admin),
            ticket_id,
            {
                "priority": PRIORITY_CRITICAL,
                "category_id": self.ctx.software.id,
            },
        )
        self.assertEqual(updated["priority"], PRIORITY_CRITICAL)
        self.assertEqual(updated["category_id"], self.ctx.software.id)
        self.assertIsNotNone(updated["due_at"])

        resolved = TicketController.resolve_ticket(
            self.db, auth_user(self.ctx.agent2), ticket_id
        )
        self.assertEqual(resolved["status"], STATUS_RESOLVED)

        reopened = TicketController.reopen_ticket(
            self.db, auth_user(self.ctx.requester), ticket_id
        )
        self.assertEqual(reopened["status"], STATUS_IN_PROGRESS)
        self.assertIsNone(reopened["resolved_at"])
        self.assertIsNone(reopened["closed_at"])

        history = TicketController.get_ticket_history(
            self.db, auth_user(self.ctx.admin), ticket_id
        )
        fields = [item["field_changed"] for item in history["items"]]
        self.assertIn("priority", fields)
        self.assertIn("category_id", fields)

    def test_list_tickets_rbac_and_pagination(self):
        self._create()
        TicketController.create_ticket(
            self.db,
            auth_user(self.ctx.requester2),
            {
                "title": "VPN outage",
                "description": "Cannot reach VPN",
                "category_id": self.ctx.software.id,
            },
        )

        own = TicketController.list_tickets(
            self.db, auth_user(self.ctx.requester)
        )
        self.assertEqual(own["total"], 1)
        self.assertEqual(own["items"][0]["title"], "Printer jam")

        agent_view = TicketController.list_tickets(
            self.db,
            auth_user(self.ctx.agent),
            page=1,
            page_size=1,
        )
        self.assertEqual(agent_view["total"], 2)
        self.assertEqual(agent_view["total_pages"], 2)
        self.assertTrue(agent_view["has_next"])

        admin_view = TicketController.list_tickets(
            self.db,
            auth_user(self.ctx.admin),
            status=STATUS_OPEN,
            priority="medium",
        )
        self.assertEqual(admin_view["total"], 2)

        filtered = TicketController.list_tickets(
            self.db,
            auth_user(self.ctx.admin),
            search="vpn",
        )
        self.assertEqual(filtered["total"], 1)
        self.assertEqual(filtered["items"][0]["title"], "VPN outage")

    def test_controller_error_mapping_and_rollback(self):
        created = self._create()
        ticket_id = created["id"]
        self.db.commits = 0
        self.db.rollbacks = 0

        with patch.object(
            ticket_controller, "_raise_http", side_effect=_stub_raise_http
        ):
            with self.assertRaises(StubHttpError) as err:
                TicketController.get_ticket(
                    self.db, auth_user(self.ctx.requester2), ticket_id
                )
            self.assertEqual(err.exception.status_code, 403)
            self.assertEqual(self.db.rollbacks, 1)

            with self.assertRaises(StubHttpError) as err:
                TicketController.update_status(
                    self.db,
                    auth_user(self.ctx.agent),
                    ticket_id,
                    STATUS_CLOSED,
                )
            self.assertEqual(err.exception.status_code, 409)
            self.assertEqual(self.db.rollbacks, 2)

            with self.assertRaises(StubHttpError) as err:
                TicketController.create_ticket(
                    self.db,
                    auth_user(self.ctx.requester),
                    {
                        "title": "   ",
                        "description": "description",
                        "category_id": self.ctx.hardware.id,
                    },
                )
            self.assertEqual(err.exception.status_code, 400)
            self.assertEqual(self.db.rollbacks, 3)

            with self.assertRaises(StubHttpError) as err:
                TicketController.get_ticket(
                    self.db, auth_user(self.ctx.requester), uuid4()
                )
            self.assertEqual(err.exception.status_code, 404)
            self.assertEqual(self.db.rollbacks, 4)

        self.assertEqual(self.db.commits, 0)


@unittest.skipUnless(
    ticket_router is not None,
    "FastAPI runtime dependencies are not installed in this environment",
)
class TicketRouteRegistrationTests(unittest.TestCase):
    def test_lifecycle_routes_are_registered(self):
        registered = {
            (method, route.path)
            for route in ticket_router.routes
            for method in getattr(route, "methods", set())
        }
        expected = {
            ("POST", "/api/tickets"),
            ("GET", "/api/tickets"),
            ("GET", "/api/tickets/{ticket_id}"),
            ("GET", "/api/tickets/{ticket_id}/actions"),
            ("GET", "/api/tickets/{ticket_id}/history"),
            ("PATCH", "/api/tickets/{ticket_id}"),
            ("POST", "/api/tickets/{ticket_id}/claim"),
            ("POST", "/api/tickets/{ticket_id}/assign"),
            ("PATCH", "/api/tickets/{ticket_id}/status"),
            ("POST", "/api/tickets/{ticket_id}/resolve"),
            ("POST", "/api/tickets/{ticket_id}/close"),
            ("POST", "/api/tickets/{ticket_id}/confirm-resolution"),
            ("POST", "/api/tickets/{ticket_id}/reopen"),
        }
        self.assertTrue(
            expected.issubset(registered),
            f"Missing routes: {expected - registered}",
        )

"""Tests for the MVP controllers: comments, attachments, notifications,
catalog, admin users, reports, ratings and auto-close."""

from __future__ import annotations

import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi import HTTPException

import controllers.attachment_controller as attachment_controller
import controllers.catalog_controller as catalog_controller
import controllers.comment_controller as comment_controller
import controllers.notification_controller as notification_controller
import controllers.report_controller as report_controller
import controllers.ticket_controller as ticket_controller
import controllers.user_controller as user_controller
from controllers.attachment_controller import (
    AttachmentController,
    resolve_mime_type,
)
from controllers.catalog_controller import CatalogController
from controllers.comment_controller import CommentController
from controllers.notification_controller import NotificationController
from controllers.report_controller import ReportController
from controllers.ticket_controller import TicketController
from controllers.user_controller import UserController
from services.notifications import NotificationService
from services.tickets import TicketService

from .common import NOW, seed


class FakeSession:
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def auth_user(user) -> dict:
    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "department": user.department,
    }


class ControllerTestBase(unittest.TestCase):
    def setUp(self):
        self.repos, self.ctx = seed()
        self.db = FakeSession()
        self.tmpdir = tempfile.TemporaryDirectory()
        self.uploads_patcher = patch.object(
            attachment_controller,
            "UPLOADS_DIR",
            Path(self.tmpdir.name) / "uploads",
        )
        self.uploads_patcher.start()

        self.service_patcher = patch.object(
            ticket_controller,
            "build_service",
            return_value=TicketService(self.repos),
        )
        self.repos_patcher = patch.object(
            ticket_controller,
            "build_repositories",
            return_value=self.repos,
        )
        self.service_patcher.start()
        self.repos_patcher.start()

        self.module_patchers = []
        for module in (
            comment_controller,
            attachment_controller,
            notification_controller,
            catalog_controller,
            user_controller,
            report_controller,
        ):
            patcher = patch.object(
                module,
                "TicketLifecycleRepositories",
                return_value=self.repos,
            )
            patcher.start()
            self.module_patchers.append(patcher)

    def tearDown(self):
        for patcher in self.module_patchers:
            patcher.stop()
        self.repos_patcher.stop()
        self.service_patcher.stop()
        self.uploads_patcher.stop()
        self.tmpdir.cleanup()

    def auth(self, user) -> dict:
        return auth_user(user)

    def create_ticket(self, *, requester=None, priority="medium") -> dict:
        return TicketController.create_ticket(
            self.db,
            self.auth(requester or self.ctx.requester),
            {
                "title": "Printer jam",
                "description": "Paper stuck in tray",
                "category_id": self.ctx.hardware.id,
                "priority": priority,
            },
        )


class ResolveMimeTypeTests(unittest.TestCase):
    def test_infers_mime_from_extension_for_generic_upload_types(self):
        self.assertEqual(
            resolve_mime_type("photo.png", "application/octet-stream"),
            "image/png",
        )
        self.assertEqual(resolve_mime_type("notes.txt", ""), "text/plain")
        self.assertEqual(
            resolve_mime_type("server.log", "application/octet-stream"),
            "application/octet-stream",
        )
        self.assertEqual(resolve_mime_type("server.log", ""), "text/plain")
        self.assertEqual(
            resolve_mime_type("photo.jpg", "image/jpeg"), "image/jpeg"
        )

    def test_preserves_mismatched_or_unknown_types_for_validation(self):
        self.assertEqual(
            resolve_mime_type("photo.png", "text/plain"), "text/plain"
        )
        self.assertEqual(resolve_mime_type("script.exe", ""), "")
        self.assertEqual(
            resolve_mime_type("archive.zip", "application/zip"),
            "application/zip",
        )


class AttachmentControllerTests(ControllerTestBase):
    def test_upload_stores_file_and_metadata(self):
        ticket = self.create_ticket()
        payload = AttachmentController.upload_attachment(
            self.db,
            self.auth(self.ctx.requester),
            ticket["id"],
            file_name="screenshot.png",
            mime_type="application/octet-stream",
            data=b"\x89PNG fake bytes",
        )
        self.assertEqual(payload["file_name"], "screenshot.png")
        self.assertEqual(payload["mime_type"], "image/png")
        self.assertEqual(payload["file_size_bytes"], 15)
        self.assertTrue(payload["file_url"].startswith("/uploads/"))
        stored = Path(self.tmpdir.name) / "uploads" / payload["file_url"].split("/")[-1]
        self.assertTrue(stored.is_file())
        self.assertEqual(stored.read_bytes(), b"\x89PNG fake bytes")

        listing = AttachmentController.list_attachments(
            self.db, self.auth(self.ctx.requester), ticket["id"]
        )
        self.assertEqual(len(listing["items"]), 1)
        self.assertEqual(listing["items"][0]["id"], payload["id"])
        self.assertEqual(self.db.commits, 2)

    def test_upload_rejects_disallowed_or_mismatched_types_without_files(self):
        ticket = self.create_ticket()
        with self.assertRaises(HTTPException) as err:
            AttachmentController.upload_attachment(
                self.db,
                self.auth(self.ctx.requester),
                ticket["id"],
                file_name="virus.exe",
                mime_type="application/octet-stream",
                data=b"MZ...",
            )
        self.assertEqual(err.exception.status_code, 400)

        with self.assertRaises(HTTPException) as err:
            AttachmentController.upload_attachment(
                self.db,
                self.auth(self.ctx.requester),
                ticket["id"],
                file_name="photo.png",
                mime_type="text/plain",
                data=b"not an image",
            )
        self.assertEqual(err.exception.status_code, 400)

        with self.assertRaises(HTTPException) as err:
            AttachmentController.upload_attachment(
                self.db,
                self.auth(self.ctx.requester2),
                ticket["id"],
                file_name="notes.txt",
                mime_type="text/plain",
                data=b"hello",
            )
        self.assertEqual(err.exception.status_code, 403)

        uploads_dir = Path(self.tmpdir.name) / "uploads"
        if uploads_dir.exists():
            self.assertEqual(list(uploads_dir.iterdir()), [])
        self.assertEqual(self.db.rollbacks, 3)


class CommentAndHistoryControllerTests(ControllerTestBase):
    def test_comment_visibility_author_names_and_attachments(self):
        ticket = self.create_ticket()
        ticket_id = ticket["id"]
        TicketController.claim_ticket(
            self.db, self.auth(self.ctx.agent), ticket_id
        )

        internal = CommentController.add_comment(
            self.db,
            self.auth(self.ctx.agent),
            ticket_id,
            {"body": "Internal: waiting on part", "is_internal": True},
        )
        self.assertEqual(internal["author_name"], "Gabe Agent")
        self.assertTrue(internal["is_internal"])
        self.assertEqual(internal["attachments"], [])

        public = CommentController.add_comment(
            self.db,
            self.auth(self.ctx.agent),
            ticket_id,
            {"body": "We are looking into it", "is_internal": False},
        )
        self.assertFalse(public["is_internal"])

        requester_comment = CommentController.add_comment(
            self.db,
            self.auth(self.ctx.requester),
            ticket_id,
            {"body": "Thanks", "is_internal": False},
        )
        self.assertEqual(requester_comment["author_name"], "Rita Requester")

        attachment = AttachmentController.upload_attachment(
            self.db,
            self.auth(self.ctx.agent),
            ticket_id,
            file_name="notes.txt",
            mime_type="text/plain",
            data=b"secret",
            comment_id=internal["id"],
        )
        self.assertEqual(attachment["comment_id"], internal["id"])

        requester_view = CommentController.list_comments(
            self.db, self.auth(self.ctx.requester), ticket_id
        )
        self.assertEqual(requester_view["total"], 2)
        self.assertEqual(
            [c["body"] for c in requester_view["items"]],
            ["We are looking into it", "Thanks"],
        )
        self.assertEqual(
            [c["author_name"] for c in requester_view["items"]],
            ["Gabe Agent", "Rita Requester"],
        )
        self.assertTrue(
            all(c["attachments"] == [] for c in requester_view["items"])
        )

        staff_view = CommentController.list_comments(
            self.db, self.auth(self.ctx.agent), ticket_id
        )
        self.assertEqual(staff_view["total"], 3)
        internal_payload = next(
            c for c in staff_view["items"] if c["is_internal"]
        )
        self.assertEqual(internal_payload["author_name"], "Gabe Agent")
        self.assertEqual(len(internal_payload["attachments"]), 1)
        self.assertEqual(
            internal_payload["attachments"][0]["file_name"], "notes.txt"
        )

        requester_attachments = AttachmentController.list_attachments(
            self.db, self.auth(self.ctx.requester), ticket_id
        )
        self.assertEqual(requester_attachments["items"], [])

    def test_history_includes_actor_names(self):
        ticket = self.create_ticket()
        ticket_id = ticket["id"]
        TicketController.claim_ticket(
            self.db, self.auth(self.ctx.agent), ticket_id
        )
        history = TicketController.get_ticket_history(
            self.db, self.auth(self.ctx.requester), ticket_id
        )
        self.assertGreaterEqual(history["total"], 2)
        names = {item["changed_by_name"] for item in history["items"]}
        self.assertEqual(names, {"Rita Requester", "Gabe Agent"})


class NotificationControllerTests(ControllerTestBase):
    def setUp(self):
        super().setUp()
        self.service = NotificationService(self.repos)
        self.note = self.service.create(
            self.ctx.requester.id, "Ticket update", "Your ticket changed."
        )
        self.service.create(
            self.ctx.requester.id, "Second update", "Another change."
        )
        self.service.create(
            self.ctx.agent.id, "Agent update", "A ticket needs attention."
        )

    def test_list_unread_count_and_mark_read_ownership(self):
        requester = self.auth(self.ctx.requester)
        count = NotificationController.unread_count(self.db, requester)
        self.assertEqual(count["unread_count"], 2)

        listing = NotificationController.list_notifications(
            self.db, requester, page=1, page_size=10
        )
        self.assertEqual(listing["total"], 2)
        self.assertEqual(listing["items"][0]["title"], "Second update")
        self.assertFalse(listing["items"][0]["is_read"])

        with self.assertRaises(HTTPException) as err:
            NotificationController.mark_read(
                self.db, self.auth(self.ctx.requester2), self.note.id
            )
        self.assertEqual(err.exception.status_code, 403)

        read = NotificationController.mark_read(
            self.db, requester, self.note.id
        )
        self.assertTrue(read["is_read"])
        unread = NotificationController.list_notifications(
            self.db, requester, unread_only=True
        )
        self.assertEqual(unread["total"], 1)

        result = NotificationController.mark_all_read(self.db, requester)
        self.assertEqual(result["updated"], 1)
        self.assertEqual(
            NotificationController.unread_count(self.db, requester)[
                "unread_count"
            ],
            0,
        )
        agent_count = NotificationController.unread_count(
            self.db, self.auth(self.ctx.agent)
        )
        self.assertEqual(agent_count["unread_count"], 1)


class CatalogControllerTests(ControllerTestBase):
    def test_categories_listing_create_and_update_permissions(self):
        requester = self.auth(self.ctx.requester)
        all_categories = CatalogController.list_categories(
            self.db, self.auth(self.ctx.admin)
        )
        self.assertEqual(len(all_categories["items"]), 3)
        requester_categories = CatalogController.list_categories(
            self.db, requester
        )
        self.assertEqual(
            [c["name"] for c in requester_categories["items"]],
            ["Hardware", "Software"],
        )
        active = CatalogController.list_categories(
            self.db, requester, active_only=True
        )
        self.assertEqual(
            [c["name"] for c in active["items"]], ["Hardware", "Software"]
        )

        with self.assertRaises(HTTPException) as err:
            CatalogController.create_category(
                self.db, self.auth(self.ctx.agent), {"name": "Network"}
            )
        self.assertEqual(err.exception.status_code, 403)

        created = CatalogController.create_category(
            self.db,
            self.auth(self.ctx.admin),
            {"name": "Network", "description": "Wi-Fi and VPN"},
        )
        self.assertEqual(created["name"], "Network")
        self.assertTrue(created["is_active"])
        self.assertIsNotNone(created["id"])

        updated = CatalogController.update_category(
            self.db,
            self.auth(self.ctx.admin),
            created["id"],
            {"description": "Updated", "is_active": False},
        )
        self.assertEqual(updated["description"], "Updated")
        self.assertFalse(updated["is_active"])
        active_after = CatalogController.list_categories(
            self.db, requester, active_only=True
        )
        self.assertNotIn(
            created["id"], [c["id"] for c in active_after["items"]]
        )

        with self.assertRaises(HTTPException) as err:
            CatalogController.create_category(
                self.db,
                self.auth(self.ctx.admin),
                {"name": "hardware"},
            )
        self.assertEqual(err.exception.status_code, 409)

    def test_sla_policy_listing_and_upsert(self):
        admin = self.auth(self.ctx.admin)
        policies = CatalogController.list_sla_policies(self.db, admin)
        self.assertEqual(len(policies["items"]), 4)
        low = next(p for p in policies["items"] if p["priority"] == "low")

        with self.assertRaises(HTTPException) as err:
            CatalogController.upsert_sla_policy(
                self.db,
                self.auth(self.ctx.agent),
                "low",
                {
                    "first_response_minutes": 10,
                    "resolution_minutes": 20,
                },
            )
        self.assertEqual(err.exception.status_code, 403)

        updated = CatalogController.upsert_sla_policy(
            self.db,
            admin,
            "low",
            {
                "first_response_minutes": low["first_response_minutes"] + 5,
                "resolution_minutes": low["resolution_minutes"] + 10,
            },
        )
        self.assertEqual(
            updated["first_response_minutes"],
            low["first_response_minutes"] + 5,
        )
        self.assertEqual(
            updated["resolution_minutes"], low["resolution_minutes"] + 10
        )

        with self.assertRaises(HTTPException) as err:
            CatalogController.upsert_sla_policy(
                self.db,
                admin,
                "low",
                {"first_response_minutes": 0, "resolution_minutes": 10},
            )
        self.assertEqual(err.exception.status_code, 400)


class UserControllerTests(ControllerTestBase):
    def test_list_get_and_update_users(self):
        with self.assertRaises(HTTPException) as err:
            UserController.list_users(
                self.db, self.auth(self.ctx.agent)
            )
        self.assertEqual(err.exception.status_code, 403)

        admin = self.auth(self.ctx.admin)
        agents = UserController.list_users(self.db, admin, role="agent")
        self.assertEqual(agents["total"], 3)
        active_agents = UserController.list_users(
            self.db, admin, role="agent", is_active=True
        )
        self.assertEqual(active_agents["total"], 2)

        own = UserController.get_user(
            self.db, self.auth(self.ctx.requester), self.ctx.requester.id
        )
        self.assertEqual(own["email"], self.ctx.requester.email)
        with self.assertRaises(HTTPException) as err:
            UserController.get_user(
                self.db, self.auth(self.ctx.requester), self.ctx.agent.id
            )
        self.assertEqual(err.exception.status_code, 403)
        with self.assertRaises(HTTPException) as err:
            UserController.get_user(self.db, admin, uuid4())
        self.assertEqual(err.exception.status_code, 404)

        with self.assertRaises(HTTPException) as err:
            UserController.update_user(
                self.db, admin, self.ctx.admin.id, {"role": "agent"}
            )
        self.assertEqual(err.exception.status_code, 409)
        with self.assertRaises(HTTPException) as err:
            UserController.update_user(
                self.db, admin, self.ctx.admin.id, {"is_active": False}
            )
        self.assertEqual(err.exception.status_code, 409)

        promoted = UserController.update_user(
            self.db, admin, self.ctx.requester.id, {"role": "agent"}
        )
        self.assertEqual(promoted["role"], "agent")
        deactivated = UserController.update_user(
            self.db, admin, self.ctx.requester2.id, {"is_active": False}
        )
        self.assertFalse(deactivated["is_active"])
        self.assertEqual(
            UserController.list_users(
                self.db, admin, role="end_user", is_active=True
            )["total"],
            0,
        )

    def test_create_user_requires_admin_and_serializes_result(self):
        with self.assertRaises(HTTPException) as err:
            UserController.create_user(
                self.db,
                self.auth(self.ctx.agent),
                {
                    "full_name": "New Person",
                    "email": "new@example.com",
                    "password": "Password1!",
                    "role": "agent",
                },
            )
        self.assertEqual(err.exception.status_code, 403)

        new_id = uuid4()
        fake_user = {
            "id": new_id,
            "full_name": "New Person",
            "email": "new@example.com",
            "role": "agent",
            "department": "IT",
            "is_active": True,
            "created_at": NOW,
            "updated_at": NOW,
        }
        with patch.object(
            user_controller.AuthService, "register_user", return_value=fake_user
        ) as register_mock:
            created = UserController.create_user(
                self.db,
                self.auth(self.ctx.admin),
                {
                    "full_name": "New Person",
                    "email": "new@example.com",
                    "password": "Password1!",
                    "department": "IT",
                    "role": "agent",
                },
            )
        register_mock.assert_called_once()
        self.assertEqual(created["id"], str(new_id))
        self.assertEqual(created["role"], "agent")
        self.assertEqual(created["department"], "IT")


class ReportControllerTests(ControllerTestBase):
    def test_dashboards_report_and_csv(self):
        with self.assertRaises(HTTPException) as err:
            ReportController.agent_dashboard(
                self.db, self.auth(self.ctx.requester)
            )
        self.assertEqual(err.exception.status_code, 403)

        ticket = self.create_ticket(priority="high")
        ticket_id = ticket["id"]

        requester_dash = ReportController.end_user_dashboard(
            self.db, self.auth(self.ctx.requester)
        )
        self.assertEqual(requester_dash["open"], 1)
        self.assertEqual(requester_dash["total"], 1)

        agent_dash = ReportController.agent_dashboard(
            self.db, self.auth(self.ctx.agent)
        )
        self.assertEqual(agent_dash["total_open"], 1)
        self.assertEqual(agent_dash["unassigned"], 1)
        self.assertEqual(agent_dash["high_priority"], 1)
        TicketController.claim_ticket(
            self.db, self.auth(self.ctx.agent), ticket_id
        )
        CommentController.add_comment(
            self.db,
            self.auth(self.ctx.agent),
            ticket_id,
            {"body": "Working on it"},
        )
        TicketController.resolve_ticket(
            self.db, self.auth(self.ctx.agent), ticket_id
        )

        requester_dash = ReportController.end_user_dashboard(
            self.db, self.auth(self.ctx.requester)
        )
        self.assertEqual(requester_dash["resolved"], 1)
        self.assertEqual(requester_dash["open"], 0)
        self.assertEqual(requester_dash["total"], 1)
        resolved_dash = ReportController.agent_dashboard(
            self.db, self.auth(self.ctx.agent)
        )
        self.assertEqual(resolved_dash["total_open"], 0)

        admin = self.auth(self.ctx.admin)
        with self.assertRaises(HTTPException) as err:
            ReportController.admin_report(
                self.db, self.auth(self.ctx.agent)
            )
        self.assertEqual(err.exception.status_code, 403)

        report = ReportController.admin_report(self.db, admin)
        self.assertEqual(len(report["volume_by_category"]), 1)
        self.assertEqual(
            report["volume_by_category"][0]["category_name"], "Hardware"
        )
        self.assertEqual(report["volume_by_category"][0]["count"], 1)
        priorities = {
            row["priority"]: row["count"]
            for row in report["volume_by_priority"]
        }
        self.assertEqual(priorities, {"high": 1})
        self.assertIsNotNone(report["average_first_response_minutes"])
        self.assertIsNotNone(report["average_resolution_minutes"])
        self.assertEqual(len(report["resolved_per_agent"]), 1)
        self.assertEqual(
            report["resolved_per_agent"][0]["agent_name"], "Gabe Agent"
        )
        self.assertEqual(report["resolved_per_agent"][0]["resolved_count"], 1)

        with self.assertRaises(HTTPException) as err:
            ReportController.admin_report(
                self.db, admin, date_from=NOW + timedelta(days=2), date_to=NOW
            )
        self.assertEqual(err.exception.status_code, 400)

        csv_text = ReportController.export_admin_report(self.db, admin)
        self.assertIn("volume_by_category,Hardware,1", csv_text)
        self.assertIn("resolved_per_agent,Gabe Agent,1", csv_text)
        with self.assertRaises(HTTPException) as err:
            ReportController.export_admin_report(
                self.db, self.auth(self.ctx.agent)
            )
        self.assertEqual(err.exception.status_code, 403)


class RatingAndAutoCloseControllerTests(ControllerTestBase):
    def test_rating_rules_and_duplicate_guard(self):
        ticket = self.create_ticket()
        ticket_id = ticket["id"]
        requester = self.auth(self.ctx.requester)
        agent = self.auth(self.ctx.agent)

        with self.assertRaises(HTTPException) as err:
            TicketController.rate_ticket(
                self.db, requester, ticket_id, {"rating": 5}
            )
        self.assertEqual(err.exception.status_code, 409)

        TicketController.claim_ticket(self.db, agent, ticket_id)
        TicketController.resolve_ticket(self.db, agent, ticket_id)

        with self.assertRaises(HTTPException) as err:
            TicketController.rate_ticket(
                self.db, agent, ticket_id, {"rating": 5}
            )
        self.assertEqual(err.exception.status_code, 403)

        TicketController.confirm_resolution(self.db, requester, ticket_id)

        with self.assertRaises(HTTPException) as err:
            TicketController.rate_ticket(
                self.db, requester, ticket_id, {"rating": 6}
            )
        self.assertEqual(err.exception.status_code, 400)

        rated = TicketController.rate_ticket(
            self.db,
            requester,
            ticket_id,
            {"rating": 5, "feedback": "  Fast and friendly  "},
        )
        self.assertEqual(rated["satisfaction_rating"], 5)
        self.assertEqual(rated["satisfaction_feedback"], "Fast and friendly")

        with self.assertRaises(HTTPException) as err:
            TicketController.rate_ticket(
                self.db, requester, ticket_id, {"rating": 4}
            )
        self.assertEqual(err.exception.status_code, 409)

    def test_auto_close_is_admin_only_and_closes_stale_resolved_tickets(self):
        ticket = self.create_ticket()
        ticket_id = ticket["id"]
        TicketController.claim_ticket(
            self.db, self.auth(self.ctx.agent), ticket_id
        )
        TicketController.resolve_ticket(
            self.db, self.auth(self.ctx.agent), ticket_id
        )
        stored = self.repos.tickets.items[UUID(ticket_id)]
        stored.resolved_at = stored.resolved_at - timedelta(hours=49)

        with self.assertRaises(HTTPException) as err:
            TicketController.auto_close_tickets(
                self.db, self.auth(self.ctx.agent)
            )
        self.assertEqual(err.exception.status_code, 403)

        result = TicketController.auto_close_tickets(
            self.db, self.auth(self.ctx.admin)
        )
        self.assertEqual(result["closed_count"], 1)
        closed = result["tickets"][0]
        self.assertEqual(closed["id"], ticket_id)
        self.assertEqual(closed["status"], "closed")
        self.assertIsNotNone(closed["closed_at"])
        self.assertEqual(closed["requester_name"], "Rita Requester")

        fetched = TicketController.get_ticket(
            self.db, self.auth(self.ctx.requester), ticket_id
        )
        self.assertEqual(fetched["status"], "closed")

        unread = NotificationController.unread_count(
            self.db, self.auth(self.ctx.requester)
        )
        self.assertGreaterEqual(unread["unread_count"], 1)

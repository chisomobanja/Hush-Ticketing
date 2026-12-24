import unittest
from datetime import timedelta
from uuid import uuid4

from services.attachments import (
    AttachmentInput,
    AttachmentService,
    validate_attachment_input,
)
from services.comments import CommentService
from services.constants import (
    MAX_ATTACHMENT_BYTES,
    STATUS_CLOSED,
    STATUS_OPEN,
)
from services.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from services.history import HistoryService
from services.notifications import NotificationService
from services.tickets import TicketService

from .common import NOW, seed


class CommunicationTests(unittest.TestCase):
    def setUp(self):
        self.repos, self.ctx = seed()
        self.tickets = TicketService(self.repos)
        self.comments = CommentService(self.repos)
        self.attachments = AttachmentService(self.repos)
        self.notifications = NotificationService(self.repos)
        self.history = HistoryService(self.repos)
        self.ticket = self.tickets.create_ticket(
            self.ctx.requester,
            "Email client crashes",
            "Crashes on startup",
            self.ctx.software.id,
            now=NOW,
        )

    def _meta(self, **overrides):
        values = dict(
            file_name="log.txt",
            file_url="https://files.example/log.txt",
            mime_type="text/plain",
            file_size_bytes=128,
        )
        values.update(overrides)
        return AttachmentInput(**values)

    # --------------------------------------------------------------- comments
    def test_public_agent_comment_sets_first_response_and_notifies(self):
        comment = self.comments.add_comment(
            self.ctx.agent,
            self.ticket.id,
            "  Please try restarting.  ",
            now=NOW + timedelta(minutes=10),
        )
        self.assertEqual(comment.body, "Please try restarting.")
        self.assertFalse(comment.is_internal)
        stored = self.repos.tickets.get_by_id(self.ticket.id)
        self.assertEqual(stored.first_responded_at, NOW + timedelta(minutes=10))
        # a second response does not overwrite first_responded_at
        self.comments.add_comment(
            self.ctx.agent,
            self.ticket.id,
            "Any update?",
            now=NOW + timedelta(minutes=20),
        )
        stored = self.repos.tickets.get_by_id(self.ticket.id)
        self.assertEqual(stored.first_responded_at, NOW + timedelta(minutes=10))
        requester_notifs = self.repos.notifications.list_for_user(
            self.ctx.requester.id
        ).items
        self.assertEqual(len(requester_notifs), 3)
        self.assertIn("New reply", requester_notifs[0].title)
        self.assertIn(self.ticket.ticket_code, requester_notifs[0].title)

    def test_internal_note_rules_visibility_and_no_notifications(self):
        before = self.repos.notifications.unread_count(self.ctx.requester.id)
        note = self.comments.add_comment(
            self.ctx.agent,
            self.ticket.id,
            "Check VPN logs first",
            is_internal=True,
            now=NOW + timedelta(minutes=5),
        )
        self.assertTrue(note.is_internal)
        self.assertIsNone(
            self.repos.tickets.get_by_id(self.ticket.id).first_responded_at
        )
        self.assertEqual(
            self.repos.notifications.unread_count(self.ctx.requester.id), before
        )
        public = self.comments.add_comment(
            self.ctx.requester,
            self.ticket.id,
            "Here is a screenshot",
            now=NOW + timedelta(minutes=6),
        )
        end_user_view = self.comments.list_comments(
            self.ctx.requester, self.ticket.id
        )
        self.assertEqual([c.id for c in end_user_view.items], [public.id])
        staff_view = self.comments.list_comments(self.ctx.agent, self.ticket.id)
        self.assertEqual(
            [c.id for c in staff_view.items], [note.id, public.id]
        )
        with self.assertRaises(PermissionDenied):
            self.comments.add_comment(
                self.ctx.requester,
                self.ticket.id,
                "pretend internal",
                is_internal=True,
                now=NOW,
            )

    def test_requester_comment_notifies_assignee_or_support_queue(self):
        # Unassigned: active support staff (excluding inactive) are notified.
        self.comments.add_comment(
            self.ctx.requester, self.ticket.id, "Any news?", now=NOW + timedelta(minutes=1)
        )
        for staff in (self.ctx.admin, self.ctx.agent, self.ctx.agent2):
            # 1 creation alert + 1 new comment
            self.assertEqual(
                self.repos.notifications.unread_count(staff.id), 2
            )
        self.assertEqual(
            self.repos.notifications.unread_count(self.ctx.inactive_agent.id), 0
        )
        self.tickets.claim_ticket(self.ctx.agent, self.ticket.id, now=NOW)
        self.comments.add_comment(
            self.ctx.requester, self.ticket.id, "Still broken", now=NOW + timedelta(minutes=2)
        )
        self.assertEqual(
            self.repos.notifications.unread_count(self.ctx.agent.id), 3
        )
        self.assertEqual(
            self.repos.notifications.unread_count(self.ctx.admin.id), 2
        )

    def test_comment_validation_permissions_and_closed_block(self):
        with self.assertRaises(ValidationError):
            self.comments.add_comment(
                self.ctx.requester, self.ticket.id, "   "
            )
        with self.assertRaises(PermissionDenied):
            self.comments.add_comment(
                self.ctx.requester2, self.ticket.id, "Not my ticket"
            )
        self.tickets.claim_ticket(self.ctx.agent, self.ticket.id, now=NOW)
        self.tickets.resolve_ticket(self.ctx.agent, self.ticket.id, now=NOW)
        self.tickets.close_ticket(self.ctx.agent, self.ticket.id, now=NOW)
        with self.assertRaises(ConflictError):
            self.comments.add_comment(
                self.ctx.requester, self.ticket.id, "Too late"
            )

    def test_comment_with_attachment_and_internal_attachment_visibility(self):
        public = self.comments.add_comment(
            self.ctx.requester,
            self.ticket.id,
            "Screenshot attached",
            attachments=[self._meta(file_name="screen.png", mime_type="image/png")],
            now=NOW + timedelta(minutes=1),
        )
        internal = self.comments.add_comment(
            self.ctx.agent,
            self.ticket.id,
            "Internal notes",
            is_internal=True,
            attachments=[self._meta(file_name="debug.log", mime_type="text/x-log")],
            now=NOW + timedelta(minutes=2),
        )
        end_user_files = self.attachments.list_attachments(
            self.ctx.requester, self.ticket.id
        )
        self.assertEqual(len(end_user_files), 1)
        self.assertEqual(end_user_files[0].comment_id, public.id)
        staff_files = self.attachments.list_attachments(
            self.ctx.agent, self.ticket.id
        )
        self.assertEqual(len(staff_files), 2)
        self.assertEqual(
            {f.comment_id for f in staff_files}, {public.id, internal.id}
        )

    # ------------------------------------------------------------ attachments
    def test_attachment_validation(self):
        good = validate_attachment_input(self._meta())
        self.assertEqual(good.mime_type, "text/plain")
        validate_attachment_input(
            self._meta(file_name="report.PDF", mime_type="APPLICATION/PDF")
        )
        validate_attachment_input(self._meta(file_name="app.log", mime_type="application/octet-stream"))
        bad_inputs = [
            self._meta(file_name="evil.exe", mime_type="application/octet-stream"),
            self._meta(file_name="page.svg", mime_type="image/svg+xml"),
            self._meta(file_name="screen.png", mime_type="image/jpeg"),
            self._meta(file_name="../secret.txt"),
            self._meta(file_name="folder/file.txt"),
            self._meta(file_url="  "),
            self._meta(file_size_bytes=0),
            self._meta(file_size_bytes=-1),
            self._meta(file_size_bytes=MAX_ATTACHMENT_BYTES + 1),
            self._meta(file_size_bytes="128"),
            self._meta(file_name="x" * 256 + ".txt"),
        ]
        for item in bad_inputs:
            with self.subTest(item=item):
                with self.assertRaises(ValidationError):
                    validate_attachment_input(item)

    def test_attachment_permissions_and_closed_block(self):
        meta = self._meta()
        added = self.attachments.add_attachment(
            self.ctx.requester, self.ticket.id, meta, now=NOW
        )
        self.assertEqual(added.uploaded_by, self.ctx.requester.id)
        with self.assertRaises(PermissionDenied):
            self.attachments.add_attachment(
                self.ctx.requester2, self.ticket.id, meta, now=NOW
            )
        with self.assertRaises(NotFoundError):
            self.attachments.add_attachment(
                self.ctx.requester, uuid4(), meta, now=NOW
            )
        with self.assertRaises(NotFoundError):
            self.attachments.add_attachment(
                self.ctx.requester,
                self.ticket.id,
                meta,
                comment_id=uuid4(),
                now=NOW,
            )
        # internal comment attachment is not visible/attach-able for end user
        note = self.comments.add_comment(
            self.ctx.agent,
            self.ticket.id,
            "private",
            is_internal=True,
            now=NOW,
        )
        with self.assertRaises(PermissionDenied):
            self.attachments.add_attachment(
                self.ctx.requester,
                self.ticket.id,
                meta,
                comment_id=note.id,
                now=NOW,
            )
        self.tickets.claim_ticket(self.ctx.agent, self.ticket.id, now=NOW)
        self.tickets.resolve_ticket(self.ctx.agent, self.ticket.id, now=NOW)
        self.tickets.close_ticket(self.ctx.agent, self.ticket.id, now=NOW)
        with self.assertRaises(ConflictError):
            self.attachments.add_attachment(
                self.ctx.requester, self.ticket.id, meta, now=NOW
            )

    def test_attachment_for_comment_on_other_ticket_rejected(self):
        other = self.tickets.create_ticket(
            self.ctx.requester,
            "Other",
            "Other ticket",
            self.ctx.hardware.id,
            now=NOW,
        )
        other_comment = self.comments.add_comment(
            self.ctx.agent, other.id, "on other", now=NOW
        )
        with self.assertRaises(ValidationError):
            self.attachments.add_attachment(
                self.ctx.agent,
                self.ticket.id,
                self._meta(),
                comment_id=other_comment.id,
                now=NOW,
            )

    # ---------------------------------------------------------- notifications
    def test_notification_read_flow_and_ownership(self):
        other = self.tickets.create_ticket(
            self.ctx.requester2,
            "Other",
            "Other ticket",
            self.ctx.hardware.id,
            now=NOW,
        )
        mine = self.repos.notifications.list_for_user(self.ctx.requester.id).items
        self.assertEqual(len(mine), 1)
        self.assertEqual(self.notifications.unread_count(self.ctx.requester), 1)
        read = self.notifications.mark_read(self.ctx.requester, mine[0].id)
        self.assertTrue(read.is_read)
        self.assertEqual(self.notifications.unread_count(self.ctx.requester), 0)
        again = self.notifications.mark_read(self.ctx.requester, mine[0].id)
        self.assertTrue(again.is_read)
        # another user's notification cannot be touched
        other_notifs = self.repos.notifications.list_for_user(
            self.ctx.requester2.id
        ).items
        self.assertGreaterEqual(len(other_notifs), 1)
        with self.assertRaises(PermissionDenied):
            self.notifications.mark_read(
                self.ctx.requester, other_notifs[0].id
            )
        with self.assertRaises(NotFoundError):
            self.notifications.mark_read(self.ctx.requester, uuid4())

        # create extra notifications for mark_all_read
        self.comments.add_comment(
            self.ctx.agent, self.ticket.id, "reply 1", now=NOW
        )
        self.comments.add_comment(
            self.ctx.agent, self.ticket.id, "reply 2", now=NOW
        )
        self.assertEqual(self.notifications.unread_count(self.ctx.requester), 2)
        self.assertEqual(self.notifications.mark_all_read(self.ctx.requester), 2)
        self.assertEqual(self.notifications.unread_count(self.ctx.requester), 0)
        unread_page = self.notifications.list_for_user(
            self.ctx.requester, unread_only=True
        )
        self.assertEqual(unread_page.total, 0)

    # ---------------------------------------------------------------- history
    def test_history_listing_permissions_pagination_and_serialization(self):
        self.tickets.claim_ticket(self.ctx.agent, self.ticket.id, now=NOW)
        page = self.history.list_for_ticket(
            self.ctx.requester, self.ticket.id, page=1, page_size=1
        )
        self.assertEqual(page.total, 3)
        self.assertEqual(len(page.items), 1)
        self.assertEqual(page.items[0].field_changed, "status")
        self.assertTrue(page.has_next)
        self.assertEqual(
            page.items[0].new_value, "in_progress"
        )
        assigned_entry = self.repos.history.list_by_ticket(
            self.ticket.id
        ).items[1]
        self.assertEqual(assigned_entry.field_changed, "assigned_agent_id")
        self.assertEqual(assigned_entry.new_value, str(self.ctx.agent.id))
        with self.assertRaises(PermissionDenied):
            self.history.list_for_ticket(self.ctx.requester2, self.ticket.id)
        with self.assertRaises(NotFoundError):
            self.history.list_for_ticket(self.ctx.requester, uuid4())


if __name__ == "__main__":
    unittest.main()

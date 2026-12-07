"""Tests for the read-only Cloudinary media verification command."""

from io import BytesIO, StringIO
from unittest.mock import Mock

from django.core.management.base import CommandError
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from accounts.management.commands.verify_cloudinary_media import Command


class CloudinaryMediaVerificationTests(SimpleTestCase):
    def make_storage(self, content, stored_size=None):
        storage = Mock()
        storage.open.return_value = BytesIO(content)
        storage.size.return_value = (
            len(content) if stored_size is None else stored_size
        )
        return storage

    def test_verifies_complete_authenticated_pdf_download(self):
        content = b"%PDF-1.7\nreceipt contents\n%%EOF"
        storage = self.make_storage(content)

        downloaded_size = Command._verify_asset(
            storage,
            "contribution_evidence/2026/12/receipt.pdf",
        )

        self.assertEqual(downloaded_size, len(content))
        storage.open.assert_called_once_with(
            "contribution_evidence/2026/12/receipt.pdf",
            "rb",
        )
        storage.size.assert_called_once_with(
            "contribution_evidence/2026/12/receipt.pdf"
        )

    def test_verifies_jpeg_and_png_signatures(self):
        jpeg = self.make_storage(b"\xff\xd8\xffjpeg-data")
        png = self.make_storage(b"\x89PNG\r\n\x1a\npng-data")

        self.assertGreater(
            Command._verify_asset(jpeg, "profile_pictures/member.jpg"),
            0,
        )
        self.assertGreater(
            Command._verify_asset(png, "contribution_evidence/receipt.png"),
            0,
        )

    def test_rejects_empty_download(self):
        storage = self.make_storage(b"")

        with self.assertRaisesMessage(ValueError, "downloaded object is empty"):
            Command._verify_asset(storage, "payout_evidence/receipt.pdf")

        storage.size.assert_not_called()

    def test_rejects_content_with_wrong_file_signature(self):
        storage = self.make_storage(b"not-a-pdf")

        with self.assertRaisesMessage(ValueError, "does not match"):
            Command._verify_asset(storage, "contribution_evidence/receipt.pdf")

    def test_rejects_download_size_mismatch(self):
        content = b"%PDF-1.4\nreceipt"
        storage = self.make_storage(content, stored_size=len(content) + 1)

        with self.assertRaisesMessage(ValueError, "does not match Cloudinary"):
            Command._verify_asset(storage, "contribution_evidence/receipt.pdf")

    @override_settings(CLOUDINARY_STORAGE_ACTIVE=False)
    def test_command_refuses_to_run_when_cloudinary_is_inactive(self):
        with self.assertRaises(CommandError):
            call_command("verify_cloudinary_media", stdout=StringIO())

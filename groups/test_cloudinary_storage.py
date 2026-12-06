"""Unit tests for authenticated Cloudinary evidence storage."""

import time
from io import BytesIO
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.test import SimpleTestCase, override_settings

from groups.storage import PrivateEvidenceStorage


class CloudinaryEvidenceStorageTests(SimpleTestCase):
    @override_settings(CLOUDINARY_STORAGE_ACTIVE=True)
    @patch("cloudinary.uploader.upload")
    def test_pdf_upload_uses_authenticated_raw_delivery(self, upload):
        upload.return_value = {"public_id": "contribution_evidence/2026/12/example.pdf"}
        storage = PrivateEvidenceStorage()

        stored_name = storage.save(
            "contribution_evidence/2026/12/receipt.pdf",
            ContentFile(b"%PDF-1.4 test %%EOF"),
        )

        self.assertTrue(stored_name.endswith(".pdf"))
        self.assertEqual(upload.call_args.kwargs["resource_type"], "raw")
        self.assertEqual(upload.call_args.kwargs["type"], "authenticated")
        self.assertTrue(upload.call_args.kwargs["public_id"].endswith(".pdf"))

    @override_settings(CLOUDINARY_STORAGE_ACTIVE=True)
    @patch("groups.storage.urlopen", return_value=BytesIO(b"%PDF-1.4 private %%EOF"))
    @patch(
        "cloudinary.utils.private_download_url",
        return_value="https://signed.example/evidence",
    )
    def test_pdf_read_uses_short_lived_authenticated_download(self, signed_url, open_url):
        storage = PrivateEvidenceStorage()
        evidence = storage._open("payout_evidence/2026/12/receipt.pdf", "rb")

        self.assertEqual(evidence.read(), b"%PDF-1.4 private %%EOF")
        signed_url.assert_called_once()
        self.assertIsNone(signed_url.call_args.args[1])
        self.assertEqual(signed_url.call_args.kwargs["resource_type"], "raw")
        self.assertEqual(signed_url.call_args.kwargs["type"], "authenticated")
        self.assertGreater(signed_url.call_args.kwargs["expires_at"], int(time.time()))
        open_url.assert_called_once()

    @override_settings(CLOUDINARY_STORAGE_ACTIVE=True)
    def test_private_evidence_never_exposes_a_url(self):
        with self.assertRaises(ValueError):
            PrivateEvidenceStorage().url("contribution_evidence/2026/12/receipt.pdf")

    @override_settings(CLOUDINARY_STORAGE_ACTIVE=True)
    @patch.object(PrivateEvidenceStorage, "_cloudinary_api")
    def test_exists_and_size_use_explicit_api_module(self, api_factory):
        api = api_factory.return_value
        api.resource.return_value = {"bytes": 654}
        storage = PrivateEvidenceStorage()

        name = "contribution_evidence/2026/12/receipt.pdf"
        self.assertTrue(storage.exists(name))
        self.assertEqual(storage.size(name), 654)

        self.assertEqual(api.resource.call_count, 2)
        api.resource.assert_called_with(
            "contribution_evidence/2026/12/receipt.pdf",
            resource_type="raw",
            type="authenticated",
        )

    @override_settings(CLOUDINARY_STORAGE_ACTIVE=True)
    @patch.object(PrivateEvidenceStorage, "_cloudinary_uploader")
    def test_delete_uses_explicit_uploader_module(self, uploader_factory):
        storage = PrivateEvidenceStorage()

        storage.delete("contribution_evidence/2026/12/receipt.jpg")

        uploader_factory.return_value.destroy.assert_called_once_with(
            "contribution_evidence/2026/12/receipt",
            resource_type="image",
            type="authenticated",
            invalidate=True,
        )

    def test_cloudinary_sdk_submodules_are_explicitly_importable(self):
        from cloudinary import api, uploader, utils

        self.assertIs(PrivateEvidenceStorage._cloudinary_api(), api)
        self.assertIs(PrivateEvidenceStorage._cloudinary_uploader(), uploader)
        self.assertIs(PrivateEvidenceStorage._cloudinary_utils(), utils)

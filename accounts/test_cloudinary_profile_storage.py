"""Regression tests for public Cloudinary profile-image storage."""

from io import BytesIO
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.test import SimpleTestCase, override_settings

from accounts.storage import CloudinaryPublicMediaStorage


class CloudinaryPublicMediaStorageTests(SimpleTestCase):
    @override_settings(CLOUDINARY_STORAGE_ACTIVE=True)
    @patch.object(CloudinaryPublicMediaStorage, "_cloudinary_uploader")
    def test_upload_uses_explicit_uploader_module(self, uploader_factory):
        uploader = uploader_factory.return_value
        uploader.upload.return_value = {"format": "jpg"}
        storage = CloudinaryPublicMediaStorage()

        saved_name = storage.save(
            "profile_pictures/member.jpg",
            ContentFile(b"\xff\xd8\xffprofile"),
        )

        self.assertTrue(saved_name.startswith("profile_pictures/"))
        self.assertTrue(saved_name.endswith(".jpg"))
        uploader.upload.assert_called_once()
        self.assertEqual(
            uploader.upload.call_args.kwargs["resource_type"],
            "image",
        )
        self.assertEqual(uploader.upload.call_args.kwargs["type"], "upload")

    @override_settings(CLOUDINARY_STORAGE_ACTIVE=True)
    @patch("accounts.storage.urlopen", return_value=BytesIO(b"\xff\xd8\xffprofile"))
    @patch.object(CloudinaryPublicMediaStorage, "_cloudinary_utils")
    def test_open_uses_explicit_utils_module(self, utils_factory, open_url):
        utils = utils_factory.return_value
        utils.cloudinary_url.return_value = ("https://cdn.example/member.jpg", {})
        storage = CloudinaryPublicMediaStorage()

        with storage.open("profile_pictures/member.jpg", "rb") as image:
            self.assertEqual(image.read(), b"\xff\xd8\xffprofile")

        utils.cloudinary_url.assert_called_once()
        open_url.assert_called_once_with(
            "https://cdn.example/member.jpg",
            timeout=20,
        )

    @override_settings(CLOUDINARY_STORAGE_ACTIVE=True)
    @patch.object(CloudinaryPublicMediaStorage, "_cloudinary_api")
    def test_exists_and_size_use_explicit_api_module(self, api_factory):
        api = api_factory.return_value
        api.resource.return_value = {"bytes": 321}
        storage = CloudinaryPublicMediaStorage()

        self.assertTrue(storage.exists("profile_pictures/member.jpg"))
        self.assertEqual(storage.size("profile_pictures/member.jpg"), 321)

        self.assertEqual(api.resource.call_count, 2)
        api.resource.assert_called_with(
            "profile_pictures/member",
            resource_type="image",
            type="upload",
        )

    @override_settings(CLOUDINARY_STORAGE_ACTIVE=True)
    @patch.object(CloudinaryPublicMediaStorage, "_cloudinary_uploader")
    def test_delete_uses_explicit_uploader_module(self, uploader_factory):
        storage = CloudinaryPublicMediaStorage()

        storage.delete("profile_pictures/member.jpg")

        uploader_factory.return_value.destroy.assert_called_once_with(
            "profile_pictures/member",
            resource_type="image",
            type="upload",
            invalidate=True,
        )

    def test_cloudinary_sdk_submodules_are_explicitly_importable(self):
        from cloudinary import api, uploader, utils

        self.assertIs(CloudinaryPublicMediaStorage._cloudinary_api(), api)
        self.assertIs(CloudinaryPublicMediaStorage._cloudinary_uploader(), uploader)
        self.assertIs(CloudinaryPublicMediaStorage._cloudinary_utils(), utils)

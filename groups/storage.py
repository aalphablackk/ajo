"""Private evidence storage with local development and authenticated Cloudinary modes."""

import time
from pathlib import PurePosixPath
from urllib.request import Request, urlopen
from uuid import uuid4

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


MAX_PRIVATE_EVIDENCE_BYTES = 5 * 1024 * 1024


def cloudinary_asset_details(name):
    """Return (public_id, format, resource_type) for an evidence file name."""
    path = PurePosixPath(str(name).replace("\\", "/"))
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        # Cloudinary raw public IDs include the file extension.
        return path.as_posix(), None, "raw"
    if suffix in {".jpg", ".jpeg", ".png"}:
        return path.with_suffix("").as_posix(), suffix.lstrip("."), "image"
    raise ValueError("Unsupported private evidence file type.")


@deconstructible
class PrivateEvidenceStorage(FileSystemStorage):
    """Keep evidence private locally and authenticated when Cloudinary is enabled."""

    def __init__(self):
        super().__init__(location=settings.PRIVATE_MEDIA_ROOT)

    def _cloudinary_enabled(self):
        return bool(settings.CLOUDINARY_STORAGE_ACTIVE)

    @staticmethod
    def _cloudinary_api():
        from cloudinary import api
        return api

    @staticmethod
    def _cloudinary_uploader():
        from cloudinary import uploader
        return uploader

    @staticmethod
    def _cloudinary_utils():
        from cloudinary import utils
        return utils

    def get_available_name(self, name, max_length=None):
        if not self._cloudinary_enabled():
            return super().get_available_name(name, max_length=max_length)

        path = PurePosixPath(str(name).replace("\\", "/"))
        suffix = path.suffix.lower()
        replacement = f"{uuid4().hex}{suffix}"
        result = (path.parent / replacement).as_posix() if str(path.parent) != "." else replacement
        if max_length and len(result) > max_length:
            raise ValueError("The generated Cloudinary evidence name exceeds max_length.")
        return result

    def _save(self, name, content):
        if not self._cloudinary_enabled():
            return super()._save(name, content)

        public_id, _format, resource_type = cloudinary_asset_details(name)

        if hasattr(content, "seek"):
            content.seek(0)

        self._cloudinary_uploader().upload(
            content,
            public_id=public_id,
            resource_type=resource_type,
            type="authenticated",
            overwrite=False,
            use_filename=False,
            unique_filename=False,
        )
        return name

    def _open(self, name, mode="rb"):
        if not self._cloudinary_enabled():
            return super()._open(name, mode)

        if mode != "rb":
            raise ValueError("Authenticated evidence storage is read-only.")

        public_id, file_format, resource_type = cloudinary_asset_details(name)
        signed_url = self._cloudinary_utils().private_download_url(
            public_id,
            file_format,
            resource_type=resource_type,
            type="authenticated",
            expires_at=int(time.time()) + 90,
        )

        request = Request(
            signed_url,
            headers={"User-Agent": "AjoCircle-private-evidence/1.0"},
        )
        with urlopen(request, timeout=20) as response:
            content = response.read(MAX_PRIVATE_EVIDENCE_BYTES + 1)

        if len(content) > MAX_PRIVATE_EVIDENCE_BYTES:
            raise OSError("Stored evidence exceeds the 5 MB retrieval limit.")
        if not content:
            raise FileNotFoundError(name)
        return ContentFile(content, name=name)

    def exists(self, name):
        if not self._cloudinary_enabled():
            return super().exists(name)

        from cloudinary.exceptions import NotFound

        public_id, _format, resource_type = cloudinary_asset_details(name)
        try:
            self._cloudinary_api().resource(
                public_id,
                resource_type=resource_type,
                type="authenticated",
            )
        except NotFound:
            return False
        return True

    def delete(self, name):
        if not self._cloudinary_enabled():
            return super().delete(name)

        public_id, _format, resource_type = cloudinary_asset_details(name)
        self._cloudinary_uploader().destroy(
            public_id,
            resource_type=resource_type,
            type="authenticated",
            invalidate=True,
        )

    def size(self, name):
        if not self._cloudinary_enabled():
            return super().size(name)

        public_id, _format, resource_type = cloudinary_asset_details(name)
        result = self._cloudinary_api().resource(
            public_id,
            resource_type=resource_type,
            type="authenticated",
        )
        return int(result.get("bytes", 0))

    def url(self, name):
        raise ValueError("Contribution and payout evidence do not have public URLs.")


private_evidence_storage = PrivateEvidenceStorage()

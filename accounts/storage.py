"""Cloudinary storage for intentionally public profile images."""

from pathlib import PurePosixPath
from urllib.request import urlopen
from uuid import uuid4

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage


class CloudinaryPublicMediaStorage(Storage):
    """Store profile images as public Cloudinary image/upload assets."""

    def _active(self):
        return settings.CLOUDINARY_STORAGE_ACTIVE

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
        if not self._active():
            from django.core.files.storage import FileSystemStorage
            return FileSystemStorage().get_available_name(name, max_length=max_length)

        path = PurePosixPath(str(name).replace("\\", "/"))
        suffix = path.suffix.lower()
        replacement = f"{uuid4().hex}{suffix}"
        result = (path.parent / replacement).as_posix() if str(path.parent) != "." else replacement
        if max_length and len(result) > max_length:
            raise ValueError("The generated Cloudinary media name exceeds max_length.")
        return result

    def _save(self, name, content):
        if not self._active():
            from django.core.files.storage import FileSystemStorage
            return FileSystemStorage().save(name, content)

        path = PurePosixPath(name)
        suffix = path.suffix.lower()
        public_id = path.with_suffix("").as_posix() if suffix else path.as_posix()

        if hasattr(content, "seek"):
            content.seek(0)

        result = self._cloudinary_uploader().upload(
            content,
            public_id=public_id,
            resource_type="image",
            type="upload",
            overwrite=False,
            use_filename=False,
            unique_filename=False,
        )

        stored_format = str(result.get("format") or suffix.lstrip(".")).lower()
        return f"{public_id}.{stored_format}" if stored_format else public_id

    def _open(self, name, mode="rb"):
        if not self._active():
            from django.core.files.storage import FileSystemStorage
            return FileSystemStorage().open(name, mode)

        if mode not in ("rb", "r"):
            raise ValueError("Cloudinary profile images are read-only.")

        path = PurePosixPath(name)
        suffix = path.suffix.lower()
        public_id = path.with_suffix("").as_posix() if suffix else path.as_posix()
        url = self._cloudinary_utils().cloudinary_url(
            public_id,
            format=suffix.lstrip(".") or None,
            resource_type="image",
            type="upload",
            secure=True,
            force_version=False,
        )[0]

        with urlopen(url, timeout=20) as response:
            data = response.read(10 * 1024 * 1024 + 1)
        if len(data) > 10 * 1024 * 1024:
            raise OSError("The profile image exceeds the storage read limit.")
        return ContentFile(data, name=name)

    def url(self, name):
        if not self._active():
            from django.core.files.storage import FileSystemStorage
            return FileSystemStorage().url(name)

        path = PurePosixPath(name)
        suffix = path.suffix.lower()
        public_id = path.with_suffix("").as_posix() if suffix else path.as_posix()
        return self._cloudinary_utils().cloudinary_url(
            public_id,
            format=suffix.lstrip(".") or None,
            resource_type="image",
            type="upload",
            secure=True,
            force_version=False,
        )[0]

    def exists(self, name):
        if not self._active():
            from django.core.files.storage import FileSystemStorage
            return FileSystemStorage().exists(name)

        path = PurePosixPath(name)
        suffix = path.suffix.lower()
        public_id = path.with_suffix("").as_posix() if suffix else path.as_posix()
        from cloudinary.exceptions import NotFound

        try:
            self._cloudinary_api().resource(
                public_id, resource_type="image", type="upload"
            )
        except NotFound:
            return False
        return True

    def delete(self, name):
        if not self._active():
            from django.core.files.storage import FileSystemStorage
            return FileSystemStorage().delete(name)

        path = PurePosixPath(name)
        suffix = path.suffix.lower()
        public_id = path.with_suffix("").as_posix() if suffix else path.as_posix()
        self._cloudinary_uploader().destroy(
            public_id,
            resource_type="image",
            type="upload",
            invalidate=True,
        )

    def size(self, name):
        if not self._active():
            from django.core.files.storage import FileSystemStorage
            return FileSystemStorage().size(name)

        path = PurePosixPath(name)
        suffix = path.suffix.lower()
        public_id = path.with_suffix("").as_posix() if suffix else path.as_posix()
        result = self._cloudinary_api().resource(
            public_id,
            resource_type="image",
            type="upload",
        )
        return int(result.get("bytes", 0))

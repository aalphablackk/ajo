
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateEvidenceStorage(FileSystemStorage):

    def __init__(self):
        super().__init__(
            location=settings.PRIVATE_MEDIA_ROOT,
        )

    def url(self, name):
        raise ValueError(
            "Contribution evidence does not have a public URL."
        )


private_evidence_storage = PrivateEvidenceStorage()

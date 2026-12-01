
import os

from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError


MAX_EVIDENCE_SIZE = 5 * 1024 * 1024

ALLOWED_EVIDENCE_TYPES = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
}


def validate_contribution_evidence(uploaded_file):
    """
    Validate evidence using its size, extension and actual file content.

    Accepted formats: JPEG, PNG and PDF.
    Maximum size: 5 MB.
    """

    if not uploaded_file:
        return

    if uploaded_file.size > MAX_EVIDENCE_SIZE:
        raise ValidationError("Evidence must not exceed 5 MB.")

    extension = os.path.splitext(uploaded_file.name)[1].lower()

    if extension not in {".jpg", ".jpeg", ".png", ".pdf"}:
        raise ValidationError(
            "Only JPG, PNG and PDF files are accepted."
        )

    try:
        uploaded_file.seek(0)

        if extension == ".pdf":
            header = uploaded_file.read(5)

            uploaded_file.seek(max(uploaded_file.size - 2048, 0))
            trailer = uploaded_file.read()

            if header != b"%PDF-" or b"%%EOF" not in trailer:
                raise ValidationError(
                    "The uploaded file is not a valid PDF."
                )

        else:
            expected_format = ALLOWED_EVIDENCE_TYPES[extension]

            try:
                image = Image.open(uploaded_file)

                if image.format != expected_format:
                    raise ValidationError(
                        "The file content does not match its extension."
                    )

                if image.width * image.height > 40_000_000:
                    raise ValidationError(
                        "The uploaded image dimensions are too large."
                    )

                image.verify()

            except (
                UnidentifiedImageError,
                OSError,
                ValueError,
                SyntaxError,
                Image.DecompressionBombError,
            ):
                raise ValidationError(
                    "The uploaded image is invalid or corrupted."
                )

    finally:
        uploaded_file.seek(0)

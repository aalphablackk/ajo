"""Read-only end-to-end verification of Cloudinary-backed media."""

import re
from pathlib import PurePosixPath

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from groups.models import ContributionSubmission, Payout


class Command(BaseCommand):
    help = (
        "Read every referenced profile image and contribution/payout evidence "
        "from Cloudinary, then compare downloaded and stored byte sizes."
    )

    @staticmethod
    def _expected_signature(name):
        suffix = PurePosixPath(str(name)).suffix.lower()
        signatures = {
            ".pdf": (b"%PDF-",),
            ".jpg": (b"\xff\xd8\xff",),
            ".jpeg": (b"\xff\xd8\xff",),
            ".png": (b"\x89PNG\r\n\x1a\n",),
            ".gif": (b"GIF87a", b"GIF89a"),
            ".bmp": (b"BM",),
        }
        if suffix == ".webp":
            return "webp"
        return signatures.get(suffix)

    @classmethod
    def _validate_signature(cls, name, prefix):
        expected = cls._expected_signature(name)
        if expected == "webp":
            valid = (
                len(prefix) >= 12
                and prefix[:4] == b"RIFF"
                and prefix[8:12] == b"WEBP"
            )
        elif expected:
            valid = any(prefix.startswith(signature) for signature in expected)
        else:
            # Unknown profile-image extensions are still checked for successful,
            # non-empty retrieval and matching remote byte size.
            return

        if not valid:
            raise ValueError(
                f"Downloaded content does not match the {PurePosixPath(name).suffix} file signature."
            )

    @classmethod
    def _verify_asset(cls, storage, name):
        """Download the complete object and compare it with Cloudinary metadata."""
        downloaded_bytes = 0
        prefix = b""

        with storage.open(name, "rb") as source:
            prefix = source.read(16)
            downloaded_bytes += len(prefix)

            if not prefix:
                raise ValueError("The downloaded object is empty.")

            while True:
                chunk = source.read(64 * 1024)
                if not chunk:
                    break
                downloaded_bytes += len(chunk)

        cls._validate_signature(name, prefix)

        stored_bytes = int(storage.size(name))
        if stored_bytes != downloaded_bytes:
            raise ValueError(
                "Downloaded byte count does not match Cloudinary's stored byte count "
                f"({downloaded_bytes} downloaded, {stored_bytes} stored)."
            )

        return downloaded_bytes

    @staticmethod
    def _safe_error(exc):
        # Signed delivery URLs must never be copied into terminal logs.
        message = re.sub(r"https?://\S+", "[URL redacted]", str(exc))
        return f"{type(exc).__name__}: {message[:240]}"

    def _collect_assets(self):
        User = get_user_model()
        sources = (
            (
                "PROFILE",
                User.objects.filter(profile_picture__isnull=False).exclude(
                    profile_picture=""
                ),
                "profile_picture",
            ),
            (
                "CONTRIBUTION",
                ContributionSubmission.objects.filter(
                    evidence__isnull=False
                ).exclude(evidence=""),
                "evidence",
            ),
            (
                "PAYOUT",
                Payout.objects.filter(evidence__isnull=False).exclude(
                    evidence=""
                ),
                "evidence",
            ),
        )

        assets = {}
        for category, records, field_name in sources:
            for record in records.iterator():
                field_file = getattr(record, field_name)
                key = (field_file.storage.__class__, field_file.name)
                asset = assets.setdefault(
                    key,
                    {
                        "storage": field_file.storage,
                        "name": field_file.name,
                        "references": [],
                    },
                )
                asset["references"].append(f"{category} #{record.pk}")

        return list(assets.values())

    def handle(self, *args, **options):
        if not settings.CLOUDINARY_STORAGE_ACTIVE:
            raise CommandError(
                "Cloudinary is not active. Set CLOUDINARY_ENABLED=True and "
                "provide the Cloudinary credentials before running this check."
            )

        assets = self._collect_assets()
        reference_count = sum(len(asset["references"]) for asset in assets)
        self.stdout.write(
            f"Found {len(assets)} distinct Cloudinary assets across "
            f"{reference_count} database references."
        )

        if not assets:
            self.stdout.write(self.style.SUCCESS("No referenced media assets to verify."))
            return

        verified = 0
        failed = 0

        for asset in assets:
            name = asset["name"]
            references = ", ".join(asset["references"])
            try:
                byte_count = self._verify_asset(asset["storage"], name)
            except Exception as exc:
                failed += 1
                self.stderr.write(
                    self.style.ERROR(
                        f"FAIL: {name} [{references}] — {self._safe_error(exc)}"
                    )
                )
                continue

            verified += 1
            self.stdout.write(
                self.style.SUCCESS(
                    f"PASS: {name} [{references}] — {byte_count} bytes retrieved"
                )
            )

        self.stdout.write(
            f"\nVerification summary: {verified} passed, {failed} failed, "
            f"{len(assets)} distinct assets checked."
        )

        if failed:
            raise CommandError(
                f"Cloudinary retrieval verification failed for {failed} asset(s)."
            )

        self.stdout.write(
            self.style.SUCCESS(
                "ALL REFERENCED CLOUDINARY MEDIA WAS RETRIEVED AND SIZE-VERIFIED."
            )
        )

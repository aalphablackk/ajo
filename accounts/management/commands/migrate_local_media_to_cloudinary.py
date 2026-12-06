"""Migrate existing local profile images and private receipts to Cloudinary."""

from pathlib import Path, PurePosixPath

import cloudinary
from cloudinary import api, uploader
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from groups.models import ContributionSubmission, Payout


class Command(BaseCommand):
    help = (
        "Upload existing local AjoCircle profile images and private evidence "
        "to matching Cloudinary IDs without changing database file names."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--execute",
            action="store_true",
            help="Perform uploads. Without this flag, only validate and preview the migration.",
        )

    def _source_path(self, root, stored_name):
        root_path = Path(root).expanduser().resolve()
        relative = PurePosixPath(str(stored_name).replace("\\", "/"))
        if relative.is_absolute() or ".." in relative.parts:
            raise CommandError(f"Unsafe stored media path: {stored_name!r}")

        candidate = root_path.joinpath(*relative.parts).resolve()
        try:
            candidate.relative_to(root_path)
        except ValueError as exc:
            raise CommandError(
                f"Stored media path escapes its storage root: {stored_name!r}"
            ) from exc
        return candidate, relative

    def _asset(self, *, root, name, delivery_type, resource_type):
        source_path, relative = self._source_path(root, name)
        if not source_path.is_file():
            return {"missing": True, "name": str(name), "source": source_path}

        public_id = (
            relative.as_posix()
            if resource_type == "raw"
            else relative.with_suffix("").as_posix()
        )
        return {
            "missing": False,
            "name": str(name),
            "source": source_path,
            "public_id": public_id,
            "resource_type": resource_type,
            "delivery_type": delivery_type,
        }

    def _collect_assets(self):
        assets = {}
        User = get_user_model()
        references = (
            (
                settings.MEDIA_ROOT,
                User.objects.filter(profile_picture__isnull=False).exclude(profile_picture="").values_list(
                    "profile_picture", flat=True
                ),
                "upload",
                "image",
            ),
            (
                settings.PRIVATE_MEDIA_ROOT,
                ContributionSubmission.objects.filter(evidence__isnull=False).exclude(evidence="").values_list(
                    "evidence", flat=True
                ),
                "authenticated",
                "image",
            ),
            (
                settings.PRIVATE_MEDIA_ROOT,
                Payout.objects.filter(evidence__isnull=False).exclude(evidence="").values_list(
                    "evidence", flat=True
                ),
                "authenticated",
                "image",
            ),
        )

        for root, names, delivery_type, default_resource_type in references:
            for name in names.iterator():
                suffix = PurePosixPath(
                    str(name).replace("\\", "/")
                ).suffix.lower()
                resource_type = (
                    "raw"
                    if delivery_type == "authenticated" and suffix == ".pdf"
                    else default_resource_type
                )
                asset = self._asset(
                    root=root,
                    name=name,
                    delivery_type=delivery_type,
                    resource_type=resource_type,
                )
                if asset["missing"]:
                    assets[("missing", str(root), str(name))] = asset
                    continue

                key = (
                    asset["resource_type"],
                    asset["delivery_type"],
                    asset["public_id"],
                )
                assets.setdefault(key, asset)

        return list(assets.values())

    def _existing_asset(self, asset):
        try:
            result = api.resource(
                asset["public_id"],
                resource_type=asset["resource_type"],
                type=asset["delivery_type"],
            )
        except cloudinary.exceptions.NotFound:
            return None

        cloud_size = int(result.get("bytes", -1))
        source_size = asset["source"].stat().st_size
        if cloud_size != source_size:
            raise CommandError(
                f"Cloudinary already contains {asset['public_id']} but its size "
                f"({cloud_size}) does not match the local file ({source_size}). "
                "Resolve the conflict manually; the existing asset was not overwritten."
            )
        return result

    def handle(self, *args, **options):
        if not settings.CLOUDINARY_STORAGE_ACTIVE:
            raise CommandError(
                "Enable Cloudinary locally with CLOUDINARY_ENABLED=True and provide all three Cloudinary credentials."
            )

        assets = self._collect_assets()
        missing = [asset for asset in assets if asset["missing"]]
        if missing:
            examples = ", ".join(asset["name"] for asset in missing[:5])
            raise CommandError(
                f"{len(missing)} referenced local files are missing. Examples: {examples}. "
                "Restore these files before migrating media."
            )

        self.stdout.write(f"Found {len(assets)} distinct referenced local media assets.")
        for asset in assets:
            self.stdout.write(
                f"  {asset['delivery_type']} / {asset['resource_type']}: "
                f"{asset['name']} -> {asset['public_id']}"
            )

        if not options["execute"]:
            self.stdout.write(
                self.style.WARNING(
                    "DRY RUN ONLY. No Cloudinary uploads were performed. "
                    "Repeat with --execute after reviewing the inventory."
                )
            )
            return

        uploaded = 0
        skipped = 0
        for asset in assets:
            if self._existing_asset(asset) is not None:
                skipped += 1
                self.stdout.write(f"Already present and size-matched; skipped: {asset['public_id']}")
                continue

            try:
                uploader.upload(
                    str(asset["source"]),
                    public_id=asset["public_id"],
                    resource_type=asset["resource_type"],
                    type=asset["delivery_type"],
                    overwrite=False,
                    use_filename=False,
                    unique_filename=False,
                )
                verification = api.resource(
                    asset["public_id"],
                    resource_type=asset["resource_type"],
                    type=asset["delivery_type"],
                )
                if int(verification.get("bytes", -1)) != asset["source"].stat().st_size:
                    raise CommandError(
                        f"Cloudinary verification failed for {asset['public_id']}: byte size mismatch."
                    )
            except Exception as exc:
                raise CommandError(
                    f"Cloudinary upload/verification failed for {asset['name']} after "
                    f"{uploaded} successful uploads and {skipped} skips: {exc}"
                ) from exc

            uploaded += 1
            self.stdout.write(self.style.SUCCESS(f"Uploaded and verified: {asset['public_id']}"))

        self.stdout.write(
            self.style.SUCCESS(
                f"Media migration complete: {uploaded} uploaded, {skipped} already present. "
                "Database file names were not changed."
            )
        )

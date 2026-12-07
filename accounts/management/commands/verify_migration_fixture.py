"""Verify that a Django data fixture matches the currently connected database."""

from collections import defaultdict
from pathlib import Path

from django.core import serializers
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Compare every object in a Django JSON fixture with the connected database. "
        "This command is read-only."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "fixture",
            help="Path to the JSON fixture used for the data import.",
        )
        parser.add_argument(
            "--max-errors",
            type=int,
            default=100,
            help="Maximum mismatches to print before stopping (default: 100).",
        )
        parser.add_argument(
            "--ignore-field",
            action="append",
            default=[],
            metavar="APP_LABEL.MODEL.FIELD",
            help=(
                "Explicitly skip a non-primary concrete field during comparison. "
                "May be repeated; for example accounts.User.last_login."
            ),
        )

    @staticmethod
    def _related_pk(value):
        return getattr(value, "pk", value)

    @classmethod
    def _field_mismatches(cls, expected, actual, ignored_fields=None):
        mismatches = []
        ignored_fields = ignored_fields or set()
        for field in expected._meta.concrete_fields:
            if field.name in ignored_fields:
                continue

            expected_value = getattr(expected, field.attname)
            actual_value = getattr(actual, field.attname)

            # Django's JSON fixture serializer writes DateTimeField values to
            # millisecond precision. Normalize database values to that same
            # precision so sub-millisecond storage differences do not create
            # false mismatches after a dumpdata/loaddata round trip.
            if field.get_internal_type() == "DateTimeField":
                if expected_value is not None:
                    expected_value = expected_value.replace(
                        microsecond=(expected_value.microsecond // 1000) * 1000
                    )
                if actual_value is not None:
                    actual_value = actual_value.replace(
                        microsecond=(actual_value.microsecond // 1000) * 1000
                    )

            if expected_value != actual_value:
                mismatches.append(field.name)
        return mismatches

    @staticmethod
    def _resolve_ignored_fields(selectors, models):
        models_by_label = {
            model._meta.label.lower(): model for model in models
        }
        resolved = {}

        for selector in selectors:
            if "." not in selector:
                raise CommandError(
                    "--ignore-field must use APP_LABEL.MODEL.FIELD, "
                    f"received {selector!r}."
                )

            model_label, field_name = selector.rsplit(".", 1)
            model = models_by_label.get(model_label.lower())
            if model is None:
                raise CommandError(
                    "--ignore-field refers to a model not present in the fixture: "
                    f"{model_label}."
                )

            try:
                field = model._meta.get_field(field_name)
            except Exception as exc:
                raise CommandError(
                    f"Unknown field in --ignore-field: {selector}."
                ) from exc

            if field not in model._meta.concrete_fields or field.primary_key:
                raise CommandError(
                    "--ignore-field accepts only non-primary concrete fields: "
                    f"{selector}."
                )

            resolved.setdefault(model, set()).add(field.name)

        return resolved

    @classmethod
    def _m2m_mismatches(cls, expected_m2m, actual):
        mismatches = []
        for field_name, expected_values in (expected_m2m or {}).items():
            field = actual._meta.get_field(field_name)
            expected_pks = {
                cls._related_pk(value)
                for value in (expected_values or [])
            }
            actual_pks = set(
                getattr(actual, field_name).values_list("pk", flat=True)
            )
            if expected_pks != actual_pks:
                mismatches.append(field_name)
        return mismatches

    def handle(self, *args, **options):
        fixture_path = Path(options["fixture"]).expanduser()
        max_errors = options["max_errors"]

        if max_errors < 1:
            raise CommandError("--max-errors must be at least 1.")
        if not fixture_path.is_file():
            raise CommandError(f"Fixture file does not exist: {fixture_path}")

        expected_by_model = defaultdict(dict)
        deserialized_count = 0

        try:
            with fixture_path.open("r", encoding="utf-8") as stream:
                for item in serializers.deserialize(
                    "json",
                    stream,
                    ignorenonexistent=False,
                ):
                    expected = item.object
                    model = type(expected)
                    if expected.pk is None:
                        raise CommandError(
                            f"Fixture object has no primary key: {model._meta.label}"
                        )

                    model_objects = expected_by_model[model]
                    if expected.pk in model_objects:
                        raise CommandError(
                            "Duplicate primary key in fixture: "
                            f"{model._meta.label} pk={expected.pk}"
                        )

                    model_objects[expected.pk] = {
                        "object": expected,
                        "m2m_data": item.m2m_data or {},
                    }
                    deserialized_count += 1
        except CommandError:
            raise
        except Exception as exc:
            raise CommandError(
                f"Could not deserialize fixture {fixture_path}: {exc}"
            ) from exc

        if not deserialized_count:
            raise CommandError("The fixture contains no application objects.")

        ignored_fields_by_model = self._resolve_ignored_fields(
            options["ignore_field"],
            expected_by_model,
        )
        ignored_descriptions = [
            f"{model._meta.label}.{field_name}"
            for model, field_names in ignored_fields_by_model.items()
            for field_name in sorted(field_names)
        ]

        self.stdout.write(
            f"Fixture: {fixture_path}\n"
            f"Objects parsed: {deserialized_count}\n"
            f"Models represented: {len(expected_by_model)}"
        )
        if ignored_descriptions:
            self.stdout.write(
                "Explicitly ignored fields (not compared): "
                + ", ".join(sorted(ignored_descriptions))
            )

        errors = 0
        checked = 0
        for model in sorted(expected_by_model, key=lambda value: value._meta.label):
            expected_objects = expected_by_model[model]
            expected_pks = set(expected_objects)
            manager = model._base_manager

            try:
                actual_pks = set(
                    manager.order_by().values_list("pk", flat=True)
                )
            except Exception as exc:
                raise CommandError(
                    f"Could not query {model._meta.label} in the target database: {exc}"
                ) from exc

            missing = expected_pks - actual_pks
            unexpected = actual_pks - expected_pks

            for pk in sorted(missing, key=str):
                errors += 1
                self.stderr.write(
                    self.style.ERROR(
                        f"MISSING: {model._meta.label} pk={pk} is in the fixture "
                        "but not in the connected database."
                    )
                )
                if errors >= max_errors:
                    break

            if errors < max_errors:
                for pk in sorted(unexpected, key=str):
                    errors += 1
                    self.stderr.write(
                        self.style.ERROR(
                            f"UNEXPECTED: {model._meta.label} pk={pk} exists in "
                            "the connected database but not in the fixture."
                        )
                    )
                    if errors >= max_errors:
                        break

            if errors >= max_errors:
                self.stderr.write(
                    self.style.WARNING(
                        f"Stopped reporting after {max_errors} mismatches."
                    )
                )
                break

            common_pks = expected_pks & actual_pks
            for pk in sorted(common_pks, key=str):
                expected_entry = expected_objects[pk]
                try:
                    actual = manager.get(pk=pk)
                    field_mismatches = self._field_mismatches(
                        expected_entry["object"],
                        actual,
                        ignored_fields_by_model.get(model, set()),
                    )
                    m2m_mismatches = self._m2m_mismatches(
                        expected_entry["m2m_data"], actual
                    )
                except Exception as exc:
                    errors += 1
                    self.stderr.write(
                        self.style.ERROR(
                            f"ERROR: {model._meta.label} pk={pk}: "
                            f"{type(exc).__name__}: {str(exc)[:240]}"
                        )
                    )
                    if errors >= max_errors:
                        break
                    continue

                checked += 1
                if field_mismatches or m2m_mismatches:
                    errors += 1
                    details = []
                    if field_mismatches:
                        details.append(
                            "fields=" + ",".join(field_mismatches)
                        )
                    if m2m_mismatches:
                        details.append(
                            "many_to_many=" + ",".join(m2m_mismatches)
                        )
                    self.stderr.write(
                        self.style.ERROR(
                            f"MISMATCH: {model._meta.label} pk={pk}: "
                            + "; ".join(details)
                        )
                    )
                    if errors >= max_errors:
                        break

            if errors >= max_errors:
                self.stderr.write(
                    self.style.WARNING(
                        f"Stopped reporting after {max_errors} mismatches."
                    )
                )
                break

            self.stdout.write(
                f"Checked {model._meta.label}: "
                f"{len(expected_pks)} fixture objects, "
                f"{len(actual_pks)} database objects."
            )

        self.stdout.write(
            f"\nReconciliation summary: {checked} objects compared, "
            f"{errors} mismatches, {len(expected_by_model)} models."
        )

        if errors:
            raise CommandError(
                "Fixture reconciliation failed. Do not cut over to PostgreSQL."
            )

        success_message = "FIXTURE AND CONNECTED DATABASE MATCH FOR ALL CHECKED OBJECTS."
        if ignored_descriptions:
            success_message += " Explicitly ignored fields were omitted from comparison."
        self.stdout.write(self.style.SUCCESS(success_message))

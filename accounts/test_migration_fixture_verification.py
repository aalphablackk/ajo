"""Tests for read-only data-fixture reconciliation."""

import json
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from io import StringIO

from django.contrib.auth.models import Group
from django.core import serializers
from django.core.management import call_command, CommandError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User


class MigrationFixtureVerificationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="fixture-audit@example.com",
            full_name="Fixture Audit User",
            password="test-only-password",
        )
        # Force a sub-millisecond timestamp so the fixture round-trip test
        # covers Django JSON's millisecond DateTimeField serialization.
        self.user.date_joined = self.user.date_joined.replace(microsecond=123456)
        self.user.save(update_fields=["date_joined"])
        self.user.refresh_from_db()

    def write_fixture(self, objects):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "fixture.json"
        path.write_text(
            serializers.serialize("json", objects, indent=2),
            encoding="utf-8",
        )
        # Parse it immediately so the test also exercises valid UTF-8 JSON.
        json.loads(path.read_text(encoding="utf-8"))
        return path

    def test_accepts_matching_fixture_and_database(self):
        path = self.write_fixture([self.user])
        output = StringIO()

        call_command("verify_migration_fixture", str(path), stdout=output)

        self.assertIn(
            "FIXTURE AND CONNECTED DATABASE MATCH",
            output.getvalue(),
        )

    def test_detects_datetime_mismatch_beyond_fixture_precision(self):
        path = self.write_fixture([self.user])
        self.user.date_joined = self.user.date_joined + timedelta(seconds=2)
        self.user.save(update_fields=["date_joined"])

        with self.assertRaises(CommandError):
            call_command("verify_migration_fixture", str(path), stdout=StringIO())

    def test_explicitly_ignores_post_import_login_timestamp(self):
        path = self.write_fixture([self.user])
        self.user.last_login = timezone.now()
        self.user.save(update_fields=["last_login"])
        output = StringIO()

        call_command(
            "verify_migration_fixture",
            str(path),
            "--ignore-field",
            "accounts.User.last_login",
            stdout=output,
        )

        self.assertIn(
            "Explicitly ignored fields (not compared): accounts.User.last_login",
            output.getvalue(),
        )
        self.assertIn(
            "FIXTURE AND CONNECTED DATABASE MATCH",
            output.getvalue(),
        )

    def test_rejects_unknown_ignored_field(self):
        path = self.write_fixture([self.user])

        with self.assertRaises(CommandError):
            call_command(
                "verify_migration_fixture",
                str(path),
                "--ignore-field",
                "accounts.User.not_a_real_field",
                stdout=StringIO(),
            )

    def test_detects_field_value_mismatch(self):
        path = self.write_fixture([self.user])
        self.user.full_name = "Changed after export"
        self.user.save(update_fields=["full_name"])

        with self.assertRaises(CommandError):
            call_command("verify_migration_fixture", str(path), stdout=StringIO())

    def test_detects_missing_fixture_record(self):
        path = self.write_fixture([self.user])
        self.user.delete()

        with self.assertRaises(CommandError):
            call_command("verify_migration_fixture", str(path), stdout=StringIO())

    def test_detects_unexpected_database_record(self):
        path = self.write_fixture([self.user])
        User.objects.create_user(
            email="extra-fixture-audit@example.com",
            full_name="Unexpected User",
            password="test-only-password",
        )

        with self.assertRaises(CommandError):
            call_command("verify_migration_fixture", str(path), stdout=StringIO())

    def test_detects_many_to_many_relationship_mismatch(self):
        group = Group.objects.create(name="fixture-audit-group")
        self.user.groups.add(group)
        path = self.write_fixture([self.user, group])
        self.user.groups.clear()

        with self.assertRaises(CommandError):
            call_command("verify_migration_fixture", str(path), stdout=StringIO())

    def test_rejects_empty_fixture(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "empty.json"
            path.write_text("[]", encoding="utf-8")

            with self.assertRaises(CommandError):
                call_command("verify_migration_fixture", str(path), stdout=StringIO())

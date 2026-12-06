"""Optional per-test and per-test-class timing for Django's serial test runner.

Run with:
    python manage.py test --testrunner=config.test_runner.ProfilingDiscoverRunner

This is a diagnostic runner only. It does not alter test selection, assertions,
database setup, fixture behaviour, or production settings.
"""

from collections import defaultdict
from time import perf_counter
from unittest.runner import TextTestResult

from django.test.runner import DiscoverRunner


class TimedTextTestResult(TextTestResult):
    """Collect wall-clock duration for each test method."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._test_started_at = {}
        self.test_durations = []

    def startTest(self, test):
        self._test_started_at[test] = perf_counter()
        super().startTest(test)

    def stopTest(self, test):
        started_at = self._test_started_at.pop(test, None)
        if started_at is not None:
            self.test_durations.append((perf_counter() - started_at, test.id()))
        super().stopTest(test)


class ProfilingDiscoverRunner(DiscoverRunner):
    """DiscoverRunner that prints the slowest tests and test classes."""

    def get_resultclass(self):
        return TimedTextTestResult

    def run_suite(self, suite, **kwargs):
        result = super().run_suite(suite, **kwargs)
        durations = getattr(result, "test_durations", None)

        if durations is None:
            self.log(
                "Per-test timings were not returned by this test runner. "
                "Run without parallel workers to profile individual tests."
            )
            return result

        class_totals = defaultdict(lambda: [0.0, 0])
        for elapsed, test_id in durations:
            class_name = test_id.rsplit(".", 1)[0]
            class_totals[class_name][0] += elapsed
            class_totals[class_name][1] += 1

        self.log("\n" + "=" * 72)
        self.log("SLOWEST TEST CLASSES (cumulative test-method time)")
        self.log("=" * 72)
        for name, (elapsed, count) in sorted(
            class_totals.items(), key=lambda item: item[1][0], reverse=True
        )[:20]:
            self.log(f"{elapsed:9.2f}s | {count:4} tests | {name}")

        self.log("\n" + "=" * 72)
        self.log("SLOWEST INDIVIDUAL TEST METHODS")
        self.log("=" * 72)
        for elapsed, test_id in sorted(durations, reverse=True)[:30]:
            self.log(f"{elapsed:9.2f}s | {test_id}")

        self.log(
            "\nNote: class totals are sums of test-method wall time. "
            "They can include per-test setup/teardown, and may not equal "
            "the overall suite wall time."
        )
        return result

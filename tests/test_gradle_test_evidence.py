"""Tests for scripts/gradle_test_evidence.py. Run: python3 -m unittest discover tests"""
import json, os, subprocess, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "scripts", "gradle_test_evidence.py")
NOW = datetime.now(timezone.utc).replace(microsecond=0)

SUITE = """<?xml version="1.0" encoding="UTF-8"?>
<testsuite name="com.example.{cls}" tests="3" timestamp="{timestamp}">
  <testcase name="passes" classname="com.example.{cls}"/>
  <testcase name="isSkipped" classname="com.example.{cls}"><skipped/></testcase>
  {extra}
</testsuite>
"""
FAILING = '<testcase name="fails" classname="com.example.{cls}"><failure message="boom"/></testcase>'
PASSING = '<testcase name="alsoPasses" classname="com.example.{cls}"/>'


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = tmp.name
        self.results = os.path.join(self.repo, "build", "test-results", "test")
        os.makedirs(self.results)
        os.makedirs(os.path.join(self.repo, "src"))
        self.changed = os.path.join("src", "Foo.java")
        open(os.path.join(self.repo, self.changed), "w").close()

    def edit_at(self, when):
        os.utime(os.path.join(self.repo, self.changed), (when.timestamp(), when.timestamp()))

    def suite(self, cls, ran_at, extra=PASSING):
        with open(os.path.join(self.results, f"TEST-com.example.{cls}.xml"), "w") as f:
            f.write(SUITE.format(cls=cls, timestamp=ran_at.strftime("%Y-%m-%dT%H:%M:%SZ"), extra=extra.format(cls=cls)))

    def evidence(self, *classes):
        args = [sys.executable, SCRIPT, "--repo", self.repo, "--changed", self.changed]
        for c in classes:
            args += ["--class", c]
        return json.loads(subprocess.run(args, capture_output=True, text=True, check=True).stdout)

    def test_a_run_after_the_last_edit_counts(self):
        self.edit_at(NOW - timedelta(minutes=10))
        self.suite("FooTest", NOW - timedelta(minutes=5))
        out = self.evidence("FooTest")
        self.assertEqual(out["changedFilesSeen"], 1)
        self.assertEqual(out["classes"], [{"class": "FooTest", "found": True, "fresh": True, "executed": 2, "skipped": 1, "failed": []}])

    def test_a_run_before_the_last_edit_does_not_count(self):
        self.suite("FooTest", NOW - timedelta(minutes=10))
        self.edit_at(NOW - timedelta(minutes=5))
        c = self.evidence("FooTest")["classes"][0]
        self.assertTrue(c["found"])
        self.assertFalse(c["fresh"])
        self.assertEqual(c["executed"], 0)

    def test_failures_are_listed_by_name(self):
        self.edit_at(NOW - timedelta(minutes=10))
        self.suite("FooTest", NOW - timedelta(minutes=5), extra=FAILING)
        c = self.evidence("FooTest")["classes"][0]
        self.assertEqual(c["failed"], ["com.example.FooTest.fails"])

    def test_a_class_with_no_result_file_is_not_found(self):
        self.edit_at(NOW - timedelta(minutes=10))
        self.suite("FooTest", NOW - timedelta(minutes=5))
        c = self.evidence("BarTest")["classes"][0]
        self.assertEqual((c["found"], c["fresh"], c["executed"]), (False, False, 0))

    def test_an_unreadable_result_file_is_reported(self):
        self.edit_at(NOW - timedelta(minutes=10))
        with open(os.path.join(self.results, "TEST-com.example.FooTest.xml"), "w") as f:
            f.write("<testsuite")
        out = self.evidence("FooTest")
        self.assertEqual(len(out["unreadable"]), 1)
        self.assertFalse(out["classes"][0]["found"])


if __name__ == "__main__":
    unittest.main()

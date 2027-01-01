"""Tests for the cloud-lint orchestrator (unittest-based; subprocess calls are faked).

Written with plain unittest so the suite runs under `python -m unittest discover`
in a bare clone — no pytest required. This matches the zero-dependency house style
of the companion tools and the tool-table checker.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

# src-layout: make `cloud_lint` importable in a bare clone (no pip install),
# so `python -m unittest discover` counts the suite exactly like the
# profile's check-tool-table workflow does.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "src"))

from cloud_lint import cli
from cloud_lint.cli import CheckResult, run_check, summarize


class SummarizeTests(unittest.TestCase):
    def test_all_pass(self):
        results = [
            CheckResult("gitops", "gitops-check", "pass"),
            CheckResult("tags", "cost-tag-validator", "pass"),
        ]
        line = summarize(results)
        self.assertTrue(line.startswith("cloud-lint: 2/2 checks passed"))
        self.assertNotIn("FAILED", line)

    def test_with_failures_and_missing(self):
        results = [
            CheckResult("gitops", "gitops-check", "pass"),
            CheckResult("portability", "portability-lint", "fail", "exit code 1"),
            CheckResult("tags", "cost-tag-validator", "missing", "not installed"),
            CheckResult("schema", "event-schema-lint", "error", "timed out"),
        ]
        line = summarize(results)
        self.assertIn("1/4 checks passed", line)
        self.assertIn("1 not installed", line)
        self.assertIn("FAILED: portability, schema", line)


class RunCheckTests(unittest.TestCase):
    def test_missing_tool_is_not_a_hard_failure(self):
        """No console script, no vendored file -> status 'missing', ok=True."""
        with mock.patch.object(cli.shutil, "which", return_value=None):
            cwd = os.getcwd()
            try:
                os.chdir(tempfile.mkdtemp(prefix="cl-missing-"))
                result = run_check("tags", [os.getcwd()])
            finally:
                os.chdir(cwd)
        self.assertEqual(result.status, "missing")
        self.assertTrue(result.ok)
        self.assertIn("raw.githubusercontent.com", result.detail)

    def test_vendored_script_is_detected_and_run(self):
        """A vendored <tool>.py in the target dir is found and executed via python."""
        with mock.patch.object(cli.shutil, "which", return_value=None):
            with tempfile.TemporaryDirectory(prefix="cl-vendored-") as target:
                vendored = os.path.join(target, "cost_tag_validator.py")
                with open(vendored, "w", encoding="utf-8") as handle:
                    handle.write(
                        "import sys\n"
                        "print('vendored ok:', sys.argv[1])\n"
                        "sys.exit(0)\n"
                    )
                result = run_check("tags", [target])
        self.assertEqual(result.status, "pass")
        self.assertEqual(result.source, "vendored")
        self.assertTrue(any("vendored ok" in line for line in result.output))


class MainTests(unittest.TestCase):
    def test_only_runs_requested_checks_in_suite_order(self):
        def fake(name, args):
            return CheckResult(name, cli.CHECKS[name][0], "pass")
        out = io.StringIO()
        with mock.patch.object(cli, "run_check", side_effect=fake) as run, contextlib.redirect_stdout(out):
            rc = cli.main(["all", "target", "--only", "portability, gitops,gitops", "--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(run.call_args_list, [mock.call("gitops", ["target"]), mock.call("portability", ["target"])])
        payload, summary = out.getvalue().strip().rsplit("\n", 1)
        self.assertEqual([row["check"] for row in json.loads(payload)], ["gitops", "portability"])
        self.assertEqual(summary, "cloud-lint: 2/2 checks passed")

    def test_exclude_omits_check_and_preserves_failure_missing_semantics(self):
        def fake(name, args):
            status = "fail" if name == "tags" else "missing"
            return CheckResult(name, cli.CHECKS[name][0], status)
        out = io.StringIO()
        with mock.patch.object(cli, "run_check", side_effect=fake) as run, contextlib.redirect_stdout(out):
            rc = cli.main(["all", ".", "--exclude", "gitops,portability", "--json"])
        self.assertEqual(rc, 1)
        self.assertEqual([call.args[0] for call in run.call_args_list], ["tags", "schema", "boundaries"])
        payload, summary = out.getvalue().strip().rsplit("\n", 1)
        self.assertEqual([row["check"] for row in json.loads(payload)], ["tags", "schema", "boundaries"])
        self.assertEqual(summary, "cloud-lint: 0/3 checks passed | 2 not installed | FAILED: tags")

    def test_invalid_filters_do_not_run_any_checks(self):
        cases = [
            (["all", "--only", "gitops", "--exclude", "tags"], "not allowed"),
            (["all", "--only", "unknown"], "unknown check"),
            (["all", "--exclude", "tags,"], "unknown check"),
            (["all", "--only", ""], "unknown check"),
            (["gitops", "--only", "gitops"], "requires the 'all' command"),
            (["all", "--exclude", ",".join(cli.CHECKS)], "no checks selected"),
        ]
        for argv, message in cases:
            with self.subTest(argv=argv):
                err = io.StringIO()
                with mock.patch.object(cli, "run_check") as run, contextlib.redirect_stderr(err):
                    with self.assertRaises(SystemExit) as exc:
                        cli.main(argv)
                self.assertEqual(exc.exception.code, 2)
                run.assert_not_called()
                self.assertIn(message, err.getvalue())

    def test_unfiltered_all_and_single_preserve_defaults(self):
        for argv, expected in [(["all"], list(cli.CHECKS)), (["gitops"], ["gitops"])]:
            with self.subTest(argv=argv):
                with mock.patch.object(cli, "run_check", side_effect=lambda n, a: CheckResult(n, cli.CHECKS[n][0], "missing")) as run, contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(argv), 0)
                self.assertEqual([call.args[0] for call in run.call_args_list], expected)

    def test_exit_code_reflects_failures(self):
        fake = [
            CheckResult("gitops", "gitops-check", "pass"),
            CheckResult("tags", "cost-tag-validator", "fail", "exit code 1"),
        ]
        with mock.patch.object(cli, "run_check", side_effect=lambda name, args, timeout=120: fake[0] if name == "gitops" else fake[1]), \
             mock.patch("sys.stdout"):
            rc = cli.main(["all", "."])
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()

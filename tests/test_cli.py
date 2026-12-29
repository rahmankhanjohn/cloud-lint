"""Tests for the cloud-lint orchestrator (subprocess calls are faked)."""

from cloud_lint.cli import CheckResult, run_check, summarize


def test_summarize_all_pass():
    results = [
        CheckResult("gitops", "gitops-check", "pass"),
        CheckResult("tags", "cost-tag-validator", "pass"),
    ]
    line = summarize(results)
    assert line.startswith("cloud-lint: 2/2 checks passed")
    assert "FAILED" not in line


def test_summarize_with_failures_and_missing():
    results = [
        CheckResult("gitops", "gitops-check", "pass"),
        CheckResult("portability", "portability-lint", "fail", "exit code 1"),
        CheckResult("tags", "cost-tag-validator", "missing", "not installed"),
        CheckResult("schema", "event-schema-lint", "error", "timed out"),
    ]
    line = summarize(results)
    assert "1/4 checks passed" in line
    assert "1 not installed" in line
    assert "FAILED: portability, schema" in line


def test_missing_tool_is_not_a_hard_failure(tmp_path, monkeypatch):
    """No console script, no vendored file -> status 'missing', ok=True."""
    import cloud_lint.cli as cli

    monkeypatch.setattr(cli.shutil, "which", lambda _name: None)
    monkeypatch.chdir(tmp_path)  # empty cwd, empty target
    result = run_check("tags", [str(tmp_path)])
    assert result.status == "missing"
    assert result.ok
    assert "raw.githubusercontent.com" in result.detail


def test_vendored_script_is_detected_and_run(tmp_path, monkeypatch):
    """A vendored <tool>.py in the target dir is found and executed via python."""
    import cloud_lint.cli as cli

    monkeypatch.setattr(cli.shutil, "which", lambda _name: None)
    vendored = tmp_path / "cost_tag_validator.py"
    vendored.write_text(
        "import sys\n"
        "args = sys.argv[1:]\n"
        "print('vendored ok:', args[0])\n"
        "sys.exit(0)\n"
    )
    result = run_check("tags", [str(tmp_path)])
    assert result.status == "pass"
    assert result.source == "vendored"
    assert any("vendored ok" in line for line in result.output)


def test_exit_code_reflects_failures(monkeypatch, capsys):
    import cloud_lint.cli as cli

    fake = [
        CheckResult("gitops", "gitops-check", "pass"),
        CheckResult("tags", "cost-tag-validator", "fail", "exit code 1"),
    ]
    monkeypatch.setattr(cli, "run_check", lambda name, args, timeout=120: fake[0] if name == "gitops" else fake[1])
    rc = cli.main(["all", "."])
    out = capsys.readouterr().out
    assert "[PASS] gitops" in out
    assert "[FAIL] tags" in out
    assert rc == 1

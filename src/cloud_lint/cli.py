"""cloud-lint: one CLI that runs the cloud-hygiene linters as a suite.

Each check is a real tool with its own repo; cloud-lint is the orchestrator
that finds installed tools, runs them, and aggregates one report.

    cloud-lint all .            # run every check against the current repo
    cloud-lint gitops .         # GitOps repo structure + secret externalization
    cloud-lint portability .    # what breaks if this moves clouds
    cloud-lint tags plan.yaml   # tagging taxonomy before finance asks
    cloud-lint schema events/   # event schema versioning + idempotency
    cloud-lint boundaries .     # service dependency graph smells
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field

# check name -> (console script if pip-installed, vendored single-file name)
CHECKS: dict[str, tuple[str, str]] = {
    "gitops": ("gitops-check", "gitops_check.py"),
    "portability": ("portability-lint", "portability_lint.py"),
    "tags": ("cost-tag-validator", "cost_tag_validator.py"),
    "schema": ("event-schema-lint", "event_schema_lint.py"),
    "boundaries": ("boundary-check", "boundary_check.py"),
}

FETCH_HINT = (
    "get it: curl -sLO https://raw.githubusercontent.com/rahmankhanjohn/{repo}/main/{file} "
    "(or pip install {script} once published)"
)


@dataclass
class CheckResult:
    name: str
    script: str
    status: str  # "pass" | "fail" | "error" | "missing"
    detail: str = ""
    output: list[str] = field(default_factory=list)
    source: str = ""  # "pip" | "vendored" | ""

    @property
    def ok(self) -> bool:
        return self.status in ("pass", "missing")


def _locate(name: str, target: str) -> tuple[str, str] | None:
    """Find the tool: console script on PATH, or vendored <tool>.py next to the target."""
    script, filename = CHECKS[name]
    console = shutil.which(script)
    if console:
        return [console, "pip"]
    for base in (target, os.getcwd()):
        candidate = os.path.join(base, filename)
        if os.path.isfile(candidate):
            return [sys.executable, candidate], "vendored"
    return None


def run_check(name: str, args: list[str], timeout: int = 120) -> CheckResult:
    """Run one check as a console script or vendored single file; never raises."""
    script, filename = CHECKS[name]
    target = args[0] if args else "."
    found = _locate(name, target)
    if found is None:
        repo = script
        return CheckResult(
            name, script, "missing",
            FETCH_HINT.format(repo=repo, file=filename, script=script),
        )
    cmd, source = found
    cmd = [*cmd, *args]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired:
        return CheckResult(name, script, "error", f"timed out after {timeout}s")
    except OSError as exc:
        return CheckResult(name, script, "error", f"could not execute: {exc}")
    output = (proc.stdout or "").splitlines() + (proc.stderr or "").splitlines()
    if proc.returncode == 0:
        return CheckResult(name, script, "pass", output=output, source=source)
    return CheckResult(name, script, "fail", f"exit code {proc.returncode}", output, source)


def summarize(results: list[CheckResult]) -> str:
    """One paste-ready line for your next review, like every tool in the suite."""
    ok = sum(1 for r in results if r.status == "pass")
    missing = sum(1 for r in results if r.status == "missing")
    bad = [r.name for r in results if r.status in ("fail", "error")]
    parts = [f"{ok}/{len(results)} checks passed"]
    if missing:
        parts.append(f"{missing} not installed")
    if bad:
        parts.append("FAILED: " + ", ".join(bad))
    return "cloud-lint: " + " | ".join(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cloud-lint",
        description="Run cloud-hygiene linters (gitops, portability, tags, schema, boundaries) as one suite.",
    )
    parser.add_argument(
        "check",
        choices=[*CHECKS.keys(), "all"],
        help="which check to run, or 'all'",
    )
    parser.add_argument("path", nargs="?", default=".", help="target path (default: current dir)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument(
        "--check", dest="extra", action="append", default=[],
        help="extra argument passed through to the underlying tool (repeatable)",
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--only", metavar="CHECKS", help="comma-separated checks to run with 'all'")
    selection.add_argument("--exclude", metavar="CHECKS", help="comma-separated checks to skip with 'all'")
    ns = parser.parse_args(argv)

    names = list(CHECKS.keys()) if ns.check == "all" else [ns.check]
    if ns.only is not None or ns.exclude is not None:
        flag, value = ("--only", ns.only) if ns.only is not None else ("--exclude", ns.exclude)
        if ns.check != "all":
            parser.error(f"{flag} requires the 'all' command")
        selected = {part.strip() for part in value.split(",")}
        unknown = selected - CHECKS.keys()
        if unknown:
            parser.error(f"{flag}: unknown check(s): {', '.join(repr(n) for n in sorted(unknown))}; "
                         f"choose from: {', '.join(CHECKS)}")
        names = [name for name in names if (name in selected) == (flag == "--only")]
        if not names:
            parser.error(f"{flag}: no checks selected")
    args = [ns.path, *ns.extra]

    results = [run_check(n, args) for n in names]

    if ns.json:
        print(json.dumps(
            [
                {"check": r.name, "status": r.status, "detail": r.detail, "output": r.output}
                for r in results
            ],
            indent=2,
        ))
    else:
        for r in results:
            marker = {"pass": "PASS", "fail": "FAIL", "error": "ERR ", "missing": "----"}[r.status]
            src = f" via {r.source}" if r.source else ""
            print(f"[{marker}] {r.name:<12} ({r.script}{src})")
            for line in r.output:
                print(f"         {line}")
            if r.status == "missing":
                print(f"         hint: {r.detail}")

    print(summarize(results))
    # exit 0 unless something actually failed (missing tools are a warning)
    return 1 if any(r.status in ("fail", "error") for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())

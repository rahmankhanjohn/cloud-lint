# cloud-lint

[![CI](https://github.com/rahmankhanjohn/cloud-lint/actions/workflows/ci.yml/badge.svg)](https://github.com/rahmankhanjohn/cloud-lint/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB)](pyproject.toml)
[![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)](pyproject.toml)

**One command for the questions that break production later:**

```
cloud-lint all .
cloud-lint: 4/5 checks passed | 1 not installed | FAILED: portability
```

Your repo is valid YAML, passes the linter, and deploys — and it is still one
hardcoded `s3.` endpoint away from a week of migration work, one untagged
resource away from a Finance escalation, and one inline secret away from a bad day.
`cloud-lint` runs the checks for those questions as a single suite.

## The checks

| Check | Question it answers | Standalone repo |
|-------|--------------------|-----------------|
| `gitops` | Is this a valid GitOps repo — controllers, config, **secrets externalized**? | [gitops-check](https://github.com/rahmankhanjohn/gitops-check) |
| `portability` | What breaks if this moves to another cloud? (find it **before** you promise portability) | [portability-lint](https://github.com/rahmankhanjohn/portability-lint) |
| `tags` | Will the tagging taxonomy survive Finance asking for cost per customer? | [cost-tag-validator](https://github.com/rahmankhanjohn/cost-tag-validator) |
| `schema` | Do event schemas version cleanly, stay idempotent, declare required fields? | [event-schema-lint](https://github.com/rahmankhanjohn/event-schema-lint) |
| `boundaries` | Co-deploy pairs and circular dependencies in the service graph | [boundary-check](https://github.com/rahmankhanjohn/boundary-check) |

Each is a real standalone tool with its own tests and repo, shipped as a
**single Python file with zero dependencies**. `cloud-lint` adds the orchestration:
find the tools, run them, aggregate one line you can paste into a review.

## Install

```bash
pip install cloud-lint          # the orchestrator
```

The checks auto-detect each tool in two ways — no lock-in to either:

1. **Vendored** (the intended mode): the `<tool>.py` single file sitting in the
   repo you're linting. Vendor the whole suite with one loop:
   ```bash
   for t in gitops_check portability_lint cost_tag_validator event_schema_lint boundary_check; do
     curl -sLO "https://raw.githubusercontent.com/rahmankhanjohn/${t/_/-}/main/$t.py"
   done
   ```
2. **pip-installed**: console scripts on `PATH` (`gitops-check`, `portability-lint`, …).

Output shows how each check was found: `(cost-tag-validator via vendored)` or
`(gitops-check via pip)`. Missing tools are reported as warnings, never failures.

## Usage

```bash
cloud-lint all .                  # everything, current repo
cloud-lint gitops manifests/      # one check, one path
cloud-lint portability infra/ --check --verbose   # extra args pass through
cloud-lint all . --json | jq      # CI-friendly output
cloud-lint all . --only gitops,portability  # fast pre-merge gate
cloud-lint all . --exclude schema          # run all except schema
```

The mutually exclusive `--only` and `--exclude` options select checks for the
`all` command. Use the comma-separated names from the checks table above.
Only selected checks appear in the report and summary; invalid names or an
empty selection are usage errors (exit code `2`).

Exit codes: `0` clean (missing tools don't fail the run), `1` at least one
check failed or errored. Wire it into CI as a gate or run it pre-merge.

```
[PASS] gitops        (gitops_check.py via vendored)
[FAIL] portability   (portability_lint.py via vendored)
         hardcoded provider endpoint: s3.us-east-1.amazonaws.com (infra/backup.tf:14)
         region-pinned instance type: db.r5.2xlarge only on AWS (infra/db.tf:31)
[----] tags          (cost-tag-validator)
         hint: get it: curl -sLO https://raw.githubusercontent.com/rahmankhanjohn/cost-tag-validator/main/cost_tag_validator.py
cloud-lint: 1/3 checks passed | 1 not installed | FAILED: portability
```

## Why an umbrella instead of one mega-linter

Focused tools stay small, testable, and independently useful — you can run
`portability-lint` alone in a migration review without the rest. The suite
composition is what teams actually want in CI, so that's the thin layer this
repo provides: no configs, no plugins, no runtime dependencies, just the five
consoles scripts and an aggregator (~150 lines).

## CI gate (copy-paste)

```yaml
- name: cloud hygiene
  run: |
    pip install cloud-lint
    # vendor the suite (or commit the <tool>.py files to the repo)
    for t in gitops_check portability_lint cost_tag_validator event_schema_lint boundary_check; do
      curl -sLO "https://raw.githubusercontent.com/rahmankhanjohn/${t/_/-}/main/$t.py"
    done
    cloud-lint all . --json
```

## License

[MIT](LICENSE)

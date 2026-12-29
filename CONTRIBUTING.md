# Contributing to cloud-lint

cloud-lint is deliberately a **thin orchestrator (~150 lines)** around five
standalone single-file linters. Most improvements belong in a companion repo,
not here.

## Where does my change go?

| Change | Repo |
|---|---|
| A new *finding* inside an existing check (gitops, portability, tags, schema, boundaries) | the tool's own repo — [gitops-check](https://github.com/rahmankhanjohn/gitops-check), [portability-lint](https://github.com/rahmankhanjohn/portability-lint), [cost-tag-validator](https://github.com/rahmankhanjohn/cost-tag-validator), [event-schema-lint](https://github.com/rahmankhanjohn/event-schema-lint), [boundary-check](https://github.com/rahmankhanjohn/boundary-check) |
| A whole *new check* (new domain of cloud hygiene) | this repo, via an issue first |
| Orchestration: detection, aggregation, output formats, exit codes | this repo |

A **new check** must:

1. Ship as a single Python file, stdlib-only, named `<check_name>.py` at the
   target repo root (the vendored-detection contract — see `cli.py::_locate`)
2. Exit `0` clean / non-zero with findings on stdout
3. Be added to `CHECKS` in `cli.py`, the README table, and the vendor loop

## Ground rules for the orchestrator

- **No runtime dependencies, ever.** The zero-dependency badge is the product.
  Stdlib only; dev-only extras are fine.
- **Tests are stdlib `unittest`**, discoverable in a bare clone
  (`python -m unittest discover -p "test_*.py"`). This is load-bearing: the
  profile's tool-table workflow counts tests that way. Subprocess calls are
  faked in tests; no test hits the network or installs anything.
- **Missing tools are warnings, never failures.** `run_check` returning
  `status="missing"` must keep `ok=True`.

## Local checks (same as CI)

```bash
python -m unittest discover -p "test_*.py" -v
cloud-lint --help
pip install -e . && cloud-lint all .   # missing tools -> warnings, exit 0
```

## Commit style

- `orchestrator: ...`, `checks: ...`, `tests: ...`, `docs: ...`
- One logical change per PR; CI runs the unittest suite + CLI smoke test on
  Python 3.10 and 3.12

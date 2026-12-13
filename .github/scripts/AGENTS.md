# CI and live-test script instructions

Scope: all files under `.github/scripts/`.

Inherit [parent instructions](../AGENTS.md), [root AGENTS.md](../../AGENTS.md),
[root AI_POLICY.md](../../AI_POLICY.md) and
[home-assistant.md](../../home-assistant.md).

## Test dependency installer

- Keep `install-test-dependencies.sh` the common installation path for CI and
  dependency-update workflows. Preserve hash enforcement and the binary-only
  default; maintain the explicit source-distribution allowlist only with
  evidence from the lock file and package availability.
- Do not bypass dependency resolution, hash checks or security controls.

## Live API validation

- Maintain one shared `liander_live_test.py` for both account workflows.
  Read standardized credential variables and validate the gas expectation.
  Keep credentials out of subprocess environments where possible.
- Reuse the production coordinator and parsing helpers. Use asynchronous
  network I/O, bounded requests and the existing authentication/read/renewal
  sequence; never add account-setting mutations.
- Validate both API reads; distinguish missing, null, false, zero, empty and
  malformed data. Inspect all relevant records without masking valid siblings.
- Print only static field labels, fixed type categories and PASS/SKIP/WARN/FAIL
  outcomes. Required contract/identity failures must exit nonzero. Missing
  optional data cannot be presented as a pass. Never print raw API values,
  remote field names, identifiers, credentials, tokens or exception details.
- Keep DSMR checks independent of DSMR installation. Distinguish candidate
  metadata from an actual device match; do not infer missing fuse ratings.
- Keep ordinary tests offline using synthetic payloads and mocked I/O. Run
  `python -m pytest -q tests/test_live_api_smoke.py` and the full suite when
  feasible; lint the shared script with the repository Ruff configuration.
  Update README when validation behavior changes.

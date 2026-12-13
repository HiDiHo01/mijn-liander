# Regression test instructions

Scope: all files under `tests/`, including fixtures.

Read [root AGENTS.md](../AGENTS.md), [AI_POLICY.md](../AI_POLICY.md) and
[home-assistant.md](../home-assistant.md) first. These scoped rules supplement
the root requirements.

- Keep tests offline, deterministic and credential-free. Use synthetic
  account payloads, identifiers and timestamps; never copy real API responses,
  EANs, meter numbers, addresses, tokens or credentials into fixtures.
- Use the repository's configured pytest-homeassistant plugin, pytest
  configuration and production integration helpers. Mock network I/O and avoid
  blocking operations in async tests. Do not replace meaningful assertions
  with mocks of the behavior under test.
- Cover happy paths, missing/null/malformed data, explicit false/zero,
  multiple accounts and addresses, and gas contract activation/absence
  as applicable. Preserve entity identities, isolation and cleanup.
- For live-test changes, assert both read stages, exit codes, optional-field
  statuses, malformed siblings, and absence of sensitive values in output.
  Test actual sensor state/unit mappings with synthetic data where relevant.
- Verify icon membership using the pinned catalog fixture when icon behavior
  changes; do not fetch external catalogs during normal unit tests.
- Investigate deprecation warnings at their source. Do not introduce warning
  suppression or remove tests merely to obtain a pass.
- Run the focused pytest tests, then `python -m pytest -q` and repository Ruff
  checks using the locked test environment when feasible. Report exact
  results and limitations, including upstream warnings.

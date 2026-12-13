# GitHub Actions workflow instructions

Scope: all files under `.github/workflows/`.

Inherit [parent instructions](../AGENTS.md), [root AGENTS.md](../../AGENTS.md),
[root AI_POLICY.md](../../AI_POLICY.md) and
[home-assistant.md](../../home-assistant.md).

## Workflow safety

- Pin external actions to full commit SHAs and keep version comments accurate.
- Grant read-only permissions by default; limit write permissions to jobs
  requiring them. Disable persisted checkout credentials when not needed.
- Treat event data and workflow inputs as untrusted. Do not interpolate
  arbitrary event text into shell programs.
- Preserve existing runner hardening and egress restrictions. Do not broaden
  network access or bypass security checks without documented justification.
- Keep both dependency-update workflows aligned with the shared installer,
  compiler versions and hash-verification policy.

## Protected Liander live tests

- Keep `live-test.yaml` and `live-test-gas.yaml` manual (`workflow_dispatch`),
  restricted to `refs/heads/main`, and bound to the protected
  `liander-live-test` environment. Do not add PR or scheduled secret access.
- Electricity-only: map `LIANDER_USERNAME` / `LIANDER_PASSWORD` to the
  standard runtime names, with `LIANDER_EXPECT_GAS: "false"`.
- Electricity and gas: map `LIANDER_USERNAME_A` / `LIANDER_PASSWORD_A` to
  the same standard runtime names, with `LIANDER_EXPECT_GAS: "true"`.
- Supply secrets only to the live execution step. Both workflows must call
  `.github/scripts/liander_live_test.py`; keep shared concurrency and a
  bounded timeout. Never print secrets or use them as dispatch inputs.
- Validate YAML, script paths, environment mappings, triggers and permissions
  when changing workflows. Run relevant credential-free CI; live verification
  requires an authorized dispatch on the merged revision.

# GitHub automation instructions

Scope: all files under `.github/`, including nested workflows and scripts.

Read [root AGENTS.md](../AGENTS.md), [AI_POLICY.md](../AI_POLICY.md) and
[home-assistant.md](../home-assistant.md) first. More specific AGENTS.md files
add requirements; the root AI_POLICY.md remains authoritative.

- Keep CI, security checks, dependency automation and live API testing separate.
- Keep ordinary CI and pull-request validation credential-free. Never give
  untrusted PR code access to production credentials.
- Preserve least-privilege permissions, immutable action pins and runner
  security controls. Do not weaken existing quality gates to obtain a pass.
- Inspect callers, shared scripts, workflow triggers and documentation together
  before changing automation. Keep Python and dependency tooling aligned with
  the current repository configuration.
- Report actual checks and their commit SHAs; distinguish successful, pending,
  skipped and inaccessible checks. Never claim that a live workflow ran unless
  its run result is verified.

# Repository Instructions

These instructions apply to the entire repository. More specific `AGENTS.md` files in subdirectories may add requirements but must not weaken `AI_POLICY.md`.

## Before making changes

1. Read this file, the root `AI_POLICY.md`, and `home-assistant.md` before changing code or workflows.
2. Inspect the relevant implementation, tests, configuration, and Git history before proposing a fix. Follow existing architecture and avoid unrelated changes.
3. Treat `AI_POLICY.md` as the repository's authoritative policy. If instructions conflict, follow the higher-priority instruction and explain material conflicts.
4. Do not claim to have inspected files, run checks, or verified behavior unless you actually did so.

## Scope and implementation

- Keep changes focused, maintainable, and compatible with the repository's supported Home Assistant and Python versions.
- Preserve existing public behavior unless the task explicitly requests a behavior change.
- Prefer small, cohesive functions with descriptive names and explicit control flow.
- Refactor functions to keep **cognitive complexity at or below 15**. Split complex logic into well-named private helpers without changing behavior.
- Validate untrusted API payloads at the boundary. Do not assume external fields are present, non-null, or of the expected type.
- Provide actionable error messages while avoiding credentials, tokens, personal data, and sensitive API payloads in logs.
- Do not introduce dependencies without demonstrating that they are necessary and compatible.
- Keep documentation and translations synchronized with user-visible behavior changes.

## Python conventions

- Follow the detailed rules in `home-assistant.md`.
- Use type hints for functions and methods, and docstrings for modules, classes, and functions/methods.
- Use modern Python syntax supported by the repository's declared minimum version; do not raise that minimum without an explicit reason.
- Use `snake_case` for variables and functions, and prefix class-internal helper methods with an underscore.
- Use lowercase `list` and `dict` annotations; do not import `List` or `Dict`.
- Use lazy %-style formatting in logging calls, for example `_LOGGER.debug("Loaded %s records", count)`.
- Use timezone-aware datetimes. Avoid deprecated APIs and floating-point equality comparisons; use tolerances or suitable numeric comparison helpers when comparing measured floating-point values.
- Do not reuse a function parameter name for a local variable or shadow names from an outer scope unnecessarily.
- Keep exception handling consistent. Catch specific exceptions where practical, preserve exception context, and do not silently suppress failures.
- Add input validation where it protects data integrity and report invalid input clearly.
- Use two blank lines before top-level function definitions and keep formatting consistent with the project's formatter and linter.

## Home Assistant integration requirements

- Follow `home-assistant.md` and current Home Assistant APIs supported by this repository.
- Use config entries and the existing coordinator architecture. Avoid duplicate API clients, polling loops, or per-entity network requests.
- Keep setup, unload, reload, and listener cleanup symmetrical. Register cleanup callbacks for listeners and other resources.
- Use asynchronous APIs for I/O. Never perform blocking network, filesystem, or subprocess operations on the event loop.
- Preserve isolation between config entries. Store per-entry runtime data by `entry.entry_id`; do not merge accounts or devices accidentally.
- Keep entity unique IDs stable and device identifiers and `via_device` references valid. Do not create orphaned devices or entities.
- Create gas-related entities only when the account has an active gas contract; handle contract changes and stale registry entries safely.
- Handle missing, `None`, malformed, and unexpected API values without making unrelated entities unavailable.
- For Mijn Liander credentials entered on the Home Assistant origin, keep email/password selectors and request `autocomplete="off"` for both fields. Do not use the origin-login hints `username` or `current-password` for these external-service credentials. Browsers and password managers can override this request; do not describe it as credential isolation.
- Keep manifest metadata, translations, entity descriptions, diagnostics, and documentation aligned with implementation.

## Pull requests and review comments

- Read all relevant review comments, including CodeRabbit comments, before changing a reviewed pull request.
- Address valid review findings and requested fixes; do not dismiss comments without checking them against the current code and repository policy.
- After making changes to a pull request, trigger or request a fresh review when the repository's available workflow supports it. Do not claim a review was triggered unless confirmed.
- Recheck comments after revisions and resolve a thread only after its concern has been addressed.
- Keep pull requests focused and describe behavior changes, tests, and any remaining limitations.

<!-- ai-review-rules:obsolete-pr-triage:start -->
### Check for obsolete pull requests before resolving conflicts

- Before resolving merge/rebase conflicts, rebasing, or rewriting a pull request, compare its complete changes against the **current** target branch. Inspect the PR diff, relevant code, tests, documentation, review feedback, and commit history.
- Verify whether **all** meaningful functionality, bug fixes, regression coverage, and documentation changes are already present on the target branch with equivalent behavior. Similar code, a matching PR title, or a conflict flag alone is not sufficient evidence.
- Classify the PR using evidence, not automation guesses:
  - **Obsolete:** all meaningful changes are present with equivalent behavior and tests; recommend closing without merging.
  - **Partially superseded:** some changes are present; retain and validate only unique changes before resolving conflicts.
  - **Still relevant:** unique changes are missing; preserve them and resolve conflicts with relevant checks.
  - **Unverified:** the evidence is insufficient or inaccessible; keep the PR open and report the missing proof.
- Record the PR-head and target-branch commit SHAs used for the comparison. **Immediately before closing a PR or rewriting its branch**, re-fetch both refs and confirm that both SHAs are unchanged. If either differs, stop and repeat the complete comparison and classification against the new refs before taking action; re-confirm approval if it depended on the earlier assessment. Never close or rewrite a PR based on stale evidence.
- When a PR is **obsolete**, do not resolve unnecessary conflicts or merge duplicate changes. If explicitly authorized to comment and close, cite replacement commits, relevant files, and existing tests in a concise explanation, then close **without merging**. In review-only tasks, report the recommendation without changing the PR. Never disclose confidential vulnerability details publicly.
- For partially superseded or still relevant PRs, preserve the missing changes, perform relevant validation, and report the actual results. Never close a PR automatically based only on a matching title, similar patch, or GitHub mergeability flag.
- Document the disposition and checks not run. Never claim that an obsolete PR was merged or that unexecuted tests passed.
<!-- ai-review-rules:obsolete-pr-triage:end -->

### When GitHub reports `rebaseable: false`

- Check `rebaseable` separately from `mergeable`: `mergeable: true` does not prove that GitHub can rebase the branch. Fetch the latest pull-request head and target branch before diagnosing the conflict.
- Preserve the current head in a backup branch before rewriting history. Resolve conflicts by rebasing onto the current target branch, or rebuild the reviewed changes as linear commits on that target when merge history prevents rebasing. Merging the target into the pull-request branch alone is not sufficient evidence that rebasing works.
- Inspect the resulting diff to preserve the reviewed changes and unrelated updates on the target branch. For a history-only rewrite with an unchanged target, verify that the new commit's file tree matches the previously tested tree exactly.
- Update the branch with `git push --force-with-lease` or an API update guarded by the expected previous head SHA. If the head changed concurrently, fetch and reconcile those changes before retrying.
- Run the applicable tests and CI checks and request a fresh review through the configured tooling. Before reporting the problem as resolved, fetch the pull request again and verify `rebaseable: true` for the exact final head SHA; report this separately from ordinary mergeability.

## Deprecation handling

- Inspect deprecation warnings during development, dependency updates and reviews. Fix confirmed integration-owned uses of deprecated APIs with supported replacements and regression coverage; do not introduce new warning suppressions to pass CI.
- Treat integration-attributed DeprecationWarning and PendingDeprecationWarning as test errors. Keep upstream warnings visible and distinguish attribution from root cause (warning stacklevel may point at a caller).
- Record each unresolved upstream warning, affected version, migration or removal deadline when known, upstream tracking link, and next verification step. Recheck after dependency upgrades. Do not force incompatible dependencies or declare a warning resolved merely because it was filtered.

## Mandatory security remediation

- Treat confirmed Critical and High security vulnerabilities in runtime, test, development and CI dependencies or repository code as priority security work. Check authoritative advisories, affected versions, actual resolved dependency paths and exposure; distinguish repository test exposure from deployed Home Assistant instances.
- Fix confirmed in-scope vulnerabilities with a compatible, supported patched release or minimal upstream-supported remediation before declaring the affected work complete. For Critical findings use P1 and create or update a dedicated issue; link evidence, scope, affected/fixed versions and the remediation PR. Do not ignore a newly discovered critical vulnerability merely because existing tests pass.
- If the fix is blocked by dependency compatibility, upstream availability or access, document the exact blocker, safe temporary mitigation and follow-up issue. Never fabricate a fix, silently dismiss an alert, suppress a security check, disable hash verification, bypass the dependency resolver, force conflicting dependencies or downgrade to a vulnerable version.
- Regenerate affected dependency locks with the repository's pinned compiler, verify reproducibility and normal hash-enforced installation, inspect actual resolved versions and dependency-specific security behavior, run relevant regression tests and quality gates, and report findings and remaining warnings. Verify alert disposition when accessible; never claim an alert is closed before confirmation.
- Keep changes focused, request a fresh CodeRabbit review after every PR creation or change, verify the review status for the current commit, and do not merge without explicit authorization. Do not disclose confidential vulnerability details publicly.

## Verification

Use the checks defined by the current repository workflows and README. At minimum, for relevant changes:

- Run the focused pytest tests, then the full test suite when feasible.
- Run Ruff using the repository configuration.
- Run Home Assistant's `hassfest` and HACS validation when integration metadata, translations, manifest, or packaging changes.
- Inspect the final diff for accidental changes, missing tests, secrets, and stale documentation.

If a check cannot be run, state why and distinguish unverified checks from passing checks. Never fabricate test results.

## Controlled release procedure

- Use the documented Prepare release and Publish release workflows for stable
  releases. Synchronize manifest version, const.VERSION and the new CalVer tag.
- Require explicit PR merge and protected environment publication approval,
  exact-commit CI, an actual current-head CodeRabbit review, no unresolved
  review threads and latest stable Home Assistant lock validation.
- Never rewrite published tags or publish after failed/pending tag CI. A failed
  tag attempt is recorded and investigated; use a new version for a correction.
- Keep credentials restricted to main-only release environments. Do not
  bypass the release gates or use release credentials in ordinary PR CI.
- Record verified release evidence in the tracking issue; close only after
  every acceptance criterion is verified, including manual installation when
  applicable. Do not close tracking overviews automatically.

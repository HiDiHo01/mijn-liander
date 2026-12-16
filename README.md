# Mijn Liander

**English** | [Nederlands](README.nl.md)

Home Assistant integration for Mijn Liander.

## Requirements

The current integration requires **Home Assistant Core 2026.12.2 or newer**.
This is the minimum supported and tested release, including the
[critical JSON security remediation](https://alerts.home-assistant.io/alerts/orjson/).
The integration uses Python 3.14 syntax; Core manages its Python runtime.
Upgrade Home Assistant before installing or updating this integration.

## Install via Home Assistant Marketplace

Install Mijn Liander using the built-in Marketplace. Open the repository in your
Home Assistant instance with the button below:

[![Open your Home Assistant instance and show the Mijn Liander repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=HiDiHo01&repository=mijn-liander&category=integration)

You can also install it directly from Home Assistant:

1. Go to **Settings > Marketplace** and accept the community-content warning if prompted.
2. Search for **Mijn Liander**. If it is not listed, select **Add from link**,
   connect your GitHub account when prompted, and enter
   `https://github.com/HiDiHo01/mijn-liander`. Select **Add** and, if requested,
   choose **Integration** as the type.
3. Open the repository, select **Install**, review the version, and confirm.
4. Restart Home Assistant if prompted.
5. If the integration setup does not open automatically, go to
   **Settings > Devices & services > Add integration**, select **Mijn Liander**,
   and sign in with your Mijn Liander account.

Updates appear under **Settings > Updates**. Restart Home Assistant after an
integration update.

### Migrating from HACS

Since Home Assistant 2026.11, Marketplace replaces the separate HACS
integration. Existing HACS installations, custom repositories and update
entities migrate automatically when Home Assistant starts after the upgrade.
Do not reinstall HACS or add Mijn Liander a second time if it is already
installed and configured. See the
[official Marketplace documentation](https://www.home-assistant.io/integrations/marketplace/#coming-from-hacs).

Gas entities are created only for an active gas contract. The integration removes
them when every address confirms an empty gas list or inactive contracts.
Missing or malformed gas records leave existing registrations intact. Valid
electricity readings remain available. Home Assistant retries a refresh if the
response contains no usable connection lists.

The User device includes the combined Address sensor and separate Postal code,
Street, House number, House number addition, and City sensors. They share the
same account address and update with coordinator data. Missing or invalid fields
are unknown; an explicitly empty house number addition remains empty. House
numbers are text, preserving leading zeros.

You can add multiple Mijn Liander accounts by adding the integration again for each
email address. Each account has its own data and devices. The same email address
can only be configured once; capitalization and surrounding whitespace do not
create a separate account. Re-authentication renews credentials for the existing
account; add another integration entry to use a different email address.
New accounts receive numbered titles such as `Mijn Liander 1`. During setup,
the integration replaces older titles that match the login email before any
network requests. Custom names and entity IDs are preserved. Reauthentication
suggests only the email address and timeout. Enter the password again.

Each coordinator refresh obtains one fresh bearer token for the account read.
Liander validates the token. The integration no longer decodes its contents or
saves it in the config entry. Setup removes any previously saved bearer token.
If the API rejects authentication (HTTP 401 or 403), Home Assistant requests
reauthentication. Temporary connection failures and service errors are retried
by Home Assistant instead of permanently failing setup.

Use your Mijn Liander credentials in the login fields. The integration requests
that automatic completion be disabled, but browsers and password managers can
override this request. Check that suggested credentials belong to Mijn Liander
before submitting the form.

The generation and storage installation sensors use outlined icons when their
count is zero and filled icons for positive counts. Unknown counts keep their
default icon. This visual distinction applies to these two installation sensors.

Maximum power and network costs accept decimal commas from Mijn Liander, such as
`8,1`, and expose numeric values to Home Assistant. Missing or invalid measurements
appear as unknown. Network costs default to two displayed decimals for currency
formatting. Maximum power defaults to one displayed decimal when its raw
API value contains a comma, and zero decimals otherwise. This display default
follows data updates and respects a display precision set by the user; it does not
round the underlying measurement.

Maximum gas capacity is an integer sensor in cubic meters per hour (`m³/h`),
displayed with zero decimals. It accepts decimal commas and truncates fractional
parts toward zero (`8,9` becomes `8`). Missing or invalid values remain unknown.

Additional sensors show electricity/gas meter types, contractless-case counts,
and total registered generation and solar-panel ratings in kW. Rating totals
require every installation to have a finite, non-negative value and a known kW
unit; incomplete data is unknown rather than a partial total. Explicitly empty
installation lists yield zero, while missing/malformed lists are unknown.
The generation-installation count also exposes the allowlisted registration,
inverter, source, identifier and rating fields in its `installations` attribute.
The feed-in start sensor is a timezone-aware timestamp.

Binary sensors initialize from the first API payload and update through one
coordinator listener. Explicit `false` remains off; absent/malformed flags are
unknown. The deprecated analog-meter binary sensor is removed, including its
existing registry entries. Binary attributes and debug logs no
longer duplicate raw account payloads or login credentials.

Registry migration uses Home Assistant's public entity-ID lookup. When both a
legacy and current unique ID exist for the same account, the current entry keeps
its entity ID, settings and device assignment; the redundant legacy entry is
removed. Inactive gas cleanup recognizes owned gas unique IDs even when their
device is missing or differs from the gas device. Entries from other config
entries and devices with remaining entities are preserved.

## Manual installation

1. Download the latest compatible stable version from [Releases](https://github.com/HiDiHo01/mijn-liander/releases).
2. Copy the `custom_components/mijn_liander` directory to `<config>/custom_components/mijn_liander` in Home Assistant.
3. Restart Home Assistant.
4. Add **Mijn Liander** through **Settings > Devices & services > Add integration** and sign in with your Mijn Liander account.

## Development checks

CI validates HACS metadata, Home Assistant integration metadata and translations
(hassfest), Python lint, and the regression tests. HACS requires the repository
to have the `home-assistant` topic.

With Python 3.14.2 or newer, install the locked test dependencies and run the tests:

```shell
bash .github/scripts/install-test-dependencies.sh
python -m pytest -q
```

The shared installer keeps binary-only installation as the default and explicitly allows hash-verified source distributions for PyRIC. The dependency-update workflows run the same installer after compiling the lock file, so an unexpected source-only dependency fails validation before a pull request is created.
To run the lint check, install Ruff 0.16.10 with `python -m pip install ruff==0.16.10` and run `ruff check --config ruff.toml custom_components/mijn_liander tests .github/scripts/liander_live_test.py .github/scripts/release.py`.
To update the dependency lock, edit `requirements_test.in` and use the same
compiler versions as both dependency-update workflows (Python 3.14, pip 25.3
and pip-tools 7.6.2):

```shell
python -m pip install --only-binary=:all: "pip==25.3" "pip-tools==7.6.2"
pip-compile --generate-hashes --output-file=requirements_test.txt requirements_test.in
bash .github/scripts/install-test-dependencies.sh
```

To check reproducibility of an unchanged lock, run the same compile command
without `--upgrade` and verify `git diff --exit-code -- requirements_test.txt`.
Use `--upgrade` only when intentionally refreshing the resolved dependencies.


## Controlled releases

Use the **Prepare release** and **Publish release** workflows instead of creating
a release directly in the GitHub UI. Both run only from current `main` and share
a concurrency group. They never merge a PR, force-update or delete a tag.

One-time repository configuration (maintainer action):

1. Create a dedicated GitHub App installed only on this repository. Grant
   Contents and Pull requests read/write, Issues read/write, Actions, Checks,
   and Environments read. Each workflow requests a narrower installation token.
2. Create environments `release-prepare` and `release`, with custom deployment
   branch policy allowing exactly the branch `main` (no tag policy).
   For `release`, configure required reviewers, disable administrator bypass,
   and prevent self-review if a separate reviewer is available.
3. In both environments configure variable `RELEASE_APP_CLIENT_ID` and secret
   `RELEASE_APP_PRIVATE_KEY`. Never use repository-wide secrets for this key.
   Protect `main` with required PR reviews and CI. Configure tag rules to
   prevent updates/deletions and unauthorized creation where available.
4. Verify the setup with a real, authorized release before reuse elsewhere.

Dispatch Prepare release with an open tracking issue. Leave version blank to
use the UTC calendar date, or provide an unused, strictly newer `YYYY.MM.DD`.
It creates a version-only PR on `release/<version>` and requests CodeRabbit
review. Review and merge it explicitly after CI succeeds. Do not merge unrelated
changes between this PR and publication: its merge commit must remain main.

Dispatch Publish release on main with the exact version, merged PR number,
and matching issue. Approve the protected release job. It checks matching
metadata, the latest stable Home Assistant lock, exact main CI and Validate,
actual CodeRabbit review on the release PR head, and unresolved review threads.
The GitHub App creates the new tag atomically, waits for successful tag CI,
rechecks the gates, then creates the stable release with generated notes.
No release is published if the tag checks fail. A tag may remain if CI or a
later gate fails; investigate and use a new version, never overwrite the tag.
CI also checks metadata equality on every run and equality with any v-prefixed
tag. A direct manual GitHub release is not prevented by CI alone; restrict
release/tag creation with repository rules and follow this procedure.

The workflow records verified release and CI links on the tracking issue.
Select the optional close-issue input only after independently confirming all
manual acceptance criteria; the workflow additionally requires at least one
checked task and no unchecked tasks. Otherwise the issue remains open.
Marketplace installation and live account validation are separate, and are
not inferred from successful release CI. Do not close a tracking overview.

Offline release regression tests:
```shell
python -m pytest -q tests/test_release.py
python .github/scripts/release.py check
ruff check --config ruff.toml .github/scripts/release.py tests/test_release.py
```

## Optional live API smoke tests

Configure the protected `liander-live-test` environment with a deployment branch
rule matching only `main` and required approval where available. Configure these
environment secrets (never put credentials in the repository or workflow inputs):

| Workflow | Environment secrets | Expected active contracts |
| --- | --- | --- |
| Liander live API test | `LIANDER_USERNAME`, `LIANDER_PASSWORD` | Electricity only |
| Liander live API test gas | `LIANDER_USERNAME_A`, `LIANDER_PASSWORD_A` | Electricity and gas |

Dispatch each workflow independently on `main` only. Both map their secret pair
to the same runtime credential variables and use the shared
`.github/scripts/liander_live_test.py` script. The workflows explicitly set
`LIANDER_EXPECT_GAS` to `"false"` or `"true"`, respectively.

The integration coordinator authenticates and reads the connections endpoint
twice, using a fresh login for each read. Both responses must confirm an active
electricity contract and match the configured gas-contract expectation. Missing
or malformed contract data that prevents a reliable determination fails safely.
An explicitly empty gas list or exclusively inactive gas contracts can confirm
absence; an omitted gas list cannot.

Only sanitized outcomes are reported; account payloads, identifiers, tokens and
artifacts are not published. Regular CI remains offline and credential-free.
These smoke tests do not verify the full Home Assistant setup or every entity.

### Per-field live results

Each API read (initial authentication and post-renewal) prints independent
electricity and gas checks. The gas workflow checks EAN format, connection
capacity, status/type, network costs, maximum gas capacity, meter-list
structure, each meter's identifier/type/register count and supported boolean
flags. Electricity additionally checks phase count, maximum power and supported
generation/storage fields. Counts are derived from validated lists, not
estimated from account data. Capacity labels are validated as nonempty text;
no fuse rating is inferred. EAN checks are format-only (18 ASCII digits).

Results cover all explicitly active connections and their meters. The feed-in
start timestamp (`levertTerugVanaf`) is applicable only when the connection's
`levertTerug` flag is explicitly `true`. Disabled feed-in produces `SKIP
(feed-in disabled)`; unknown or incomplete feed-in status cannot produce a
PASS for the date. Enabled connections retain the timezone-aware timestamp
validation and missing/invalid optional-field handling.

Result meanings:

- `PASS`: the checked field exists and is valid across all relevant records.
- `SKIP`: an optional field is missing/null or the service is not applicable.
  Partial availability does not count as a pass.
- `WARN`: a present optional field is malformed or an unrecognized schema
  field was found; unknown keys and values are never printed.
- `FAIL`: required EAN or contract/response validation failed. The workflow
  exits nonzero. EAN is required for the identity of every active connection.

The electricity-only workflow explicitly skips gas field checks. A successful
combined-account run with gas warnings/skips does not mean every gas field was
validated. Check both stage sections in the log. This is connection and meter
metadata validation, not a live meter-reading, DSMR, or Home Assistant entity
lifecycle test. The existing offline fixture tests cover sensor state and unit
mapping; no real response is saved.

Optional malformed fields report fixed expected/observed type categories,
never raw values or dynamic key names. Malformed meter-list entries do not
hide checks on valid sibling records, and unknown contract flags are reported
as incomplete coverage even if another active contract is confirmed.

The meter count availability check describes the derived sensor count (a valid
empty list can produce zero). The DSMR identity candidate check reports whether
one active connection and one meter with valid identifiers are available; it
does not establish a match to a DSMR device. Multiple candidates require
explicit selection and incomplete identities are skipped. Phase count and
capacity labels are independently checked where present. Main fuse mapping is
explicitly skipped because no verified explicit rating field is available;
the capacity label is not interpreted as a fuse rating.

To verify a revision, dispatch both manual workflows on `main` and inspect
both read sections. Record only the workflow run links and sanitized statuses
in the tracking issue. A successful job with optional warnings or skips is
not proof that those fields passed. Never attach raw responses.

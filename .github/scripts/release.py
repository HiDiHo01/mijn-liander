"""Prepare and publish immutable, reviewed CalVer releases."""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import time
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "custom_components/mijn_liander/manifest.json"
CONSTANTS = ROOT / "custom_components/mijn_liander/const.py"
LOCK = ROOT / "requirements_test.txt"
CI_WORKFLOWS = ("ci.yaml", "validate.yml")
VERSION_PATTERN = re.compile(r"\d{4}\.\d{1,2}\.\d{1,2}", re.ASCII)
SHA_PATTERN = re.compile(r"[0-9a-f]{40}")
UNCHECKED = re.compile(r"^\s*[-*+]\s+\[ \]", re.MULTILINE)
CHECKED = re.compile(r"^\s*[-*+]\s+\[[xX]\]", re.MULTILINE)


def require(condition: bool, message: str) -> None:
    """Stop rather than bypass an unsuccessful release gate."""
    if not condition:
        raise ValueError(message)


def parse_version(value: str) -> date:
    """Validate a calendar version, including legacy unpadded dates."""
    require(bool(VERSION_PATTERN.fullmatch(value)), "Expected YYYY.MM.DD.")
    return date(*map(int, value.split(".")))


def choose_version(requested: str, current: str, tags: list[str], today: date) -> str:
    """Select a new canonical version without reusing older calendar dates."""
    selected = parse_version(requested) if requested else today
    if requested:
        require(requested == selected.strftime("%Y.%m.%d"), "Use YYYY.MM.DD.")
    previous = [parse_version(current)]
    for tag in tags:
        if tag.startswith("v") and VERSION_PATTERN.fullmatch(tag[1:]):
            previous.append(parse_version(tag[1:]))
    require(selected > max(previous), "Version must exceed current metadata and all release tags.")
    return selected.strftime("%Y.%m.%d")


def read_versions(manifest: Path, constants: Path) -> tuple[str, str]:
    """Read both version fields without importing Home Assistant."""
    manifest_version = json.loads(manifest.read_text(encoding="utf-8"))["version"]
    tree = ast.parse(constants.read_text(encoding="utf-8"))
    assignments = [
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "VERSION" for target in node.targets)
    ]
    require(len(assignments) == 1, "Expected exactly one VERSION assignment.")
    constant_version = ast.literal_eval(assignments[0])
    require(isinstance(manifest_version, str) and isinstance(constant_version, str), "Versions must be strings.")
    parse_version(manifest_version)
    parse_version(constant_version)
    return manifest_version, constant_version


def verify_versions(manifest: Path, constants: Path, expected: str | None = None) -> str:
    """Reject inconsistent metadata or a mismatched release tag."""
    manifest_version, constant_version = read_versions(manifest, constants)
    require(manifest_version == constant_version, "Manifest and VERSION differ.")
    if expected is not None:
        require(manifest_version == expected, "Release tag and metadata differ.")
    return manifest_version


def bump_versions(manifest: Path, constants: Path, version: str) -> None:
    """Update only the two version literals and preserve file line endings."""
    previous = verify_versions(manifest, constants)
    require(parse_version(version) > parse_version(previous), "Version must increase.")
    replacements = (
        (manifest, f'"version": "{previous}"', f'"version": "{version}"'),
        (constants, f'VERSION = "{previous}"', f'VERSION = "{version}"'),
    )
    pending = []
    for path, old, new in replacements:
        data = path.read_bytes()
        require(data.count(old.encode()) == 1, "Expected exactly one version literal.")
        pending.append((path, data.replace(old.encode(), new.encode(), 1)))
    for path, content in pending:
        path.write_bytes(content)
    verify_versions(manifest, constants, version)


def command(*args: str) -> str:
    """Run a bounded command without a shell or logging credentials."""
    result = subprocess.run(args, cwd=ROOT, check=True, capture_output=True, text=True, timeout=90)
    return result.stdout.strip()


def api(endpoint: str, *args: str) -> dict | list:
    """Read or mutate the authenticated repository via GitHub CLI."""
    return json.loads(command("gh", "api", endpoint, *args))


def pages(endpoint: str, key: str) -> list:
    """Collect all pages of a GitHub REST collection."""
    result = json.loads(command("gh", "api", endpoint, "--paginate", "--slurp"))
    return [item for page in result for item in page[key]]


def repo() -> str:
    """Get the trusted GitHub Actions repository name."""
    value = os.environ["GITHUB_REPOSITORY"]
    require(bool(re.fullmatch(r"[\w.-]+/[\w.-]+", value)), "Invalid repository.")
    return value


def main_sha() -> str:
    """Require the dispatched revision to remain the current main tip."""
    sha = os.environ["GITHUB_SHA"]
    require(os.environ["GITHUB_REF"] == "refs/heads/main", "Dispatch on main only.")
    require(bool(SHA_PATTERN.fullmatch(sha)), "Invalid commit SHA.")
    remote = api(f"repos/{repo()}/git/ref/heads/main")
    require(remote["object"]["sha"] == sha, "Main advanced; dispatch again.")
    require(command("git", "rev-parse", "HEAD") == sha, "Checkout differs from dispatch.")
    return sha


def issue_data(number: int) -> dict:
    """Verify that the tracking issue is an existing open issue."""
    require(number > 0, "Provide a positive tracking issue number.")
    issue = api(f"repos/{repo()}/issues/{number}")
    require("pull_request" not in issue and issue["state"] == "open", "Tracking issue must be open.")
    return issue


def verify_latest_home_assistant(lock: Path, latest: str) -> None:
    """Require the locked test target to be the latest stable Core release."""
    locked = re.findall(r"^homeassistant==([^\s\\]+)", lock.read_text(encoding="utf-8"), re.MULTILINE)
    require(locked == [latest], "Update and validate the Home Assistant test lock before releasing.")


def latest_home_assistant() -> str:
    """Read the public stable Core release without sending repository secrets."""
    with urlopen("https://api.github.com/repos/home-assistant/core/releases/latest", timeout=20) as response:
        payload = json.load(response)
    require(not payload["draft"] and not payload["prerelease"], "Stable Core release unavailable.")
    version = payload["tag_name"].removeprefix("v")
    parse_version(version)
    return version


def latest_success(runs: list[dict], sha: str, event: str) -> dict:
    """Require the latest matching workflow run to have succeeded."""
    matching = [run for run in runs if run["head_sha"] == sha and run["event"] == event and run["head_branch"] == "main"]
    require(bool(matching), f"No {event} workflow run found for candidate.")
    newest = max(matching, key=lambda run: (run["id"], run.get("run_attempt", 1)))
    require(newest["status"] == "completed" and newest["conclusion"] == "success", "Latest workflow run is not successful.")
    return newest


def workflow_runs(workflow: str, sha: str, event: str) -> list[dict]:
    """Retrieve workflow runs for exactly one commit and event."""
    return pages(f"repos/{repo()}/actions/workflows/{workflow}/runs?head_sha={sha}&event={event}&branch=main&per_page=100", "workflow_runs")


def verify_main_ci(sha: str) -> None:
    """Require both repository CI workflows on the exact main commit."""
    for workflow in CI_WORKFLOWS:
        latest_success(workflow_runs(workflow, sha, "push"), sha, "push")


def verify_review_checks(checks: list[dict], reviews: list[dict], sha: str) -> None:
    """Require an actual current-head CodeRabbit review, not a skipped check."""
    bot_checks = [check for check in checks if check["app"]["slug"] == "coderabbitai" and check["head_sha"] == sha]
    require(bool(bot_checks), "No CodeRabbit check for the release PR.")
    latest = max(bot_checks, key=lambda check: check["id"])
    require(latest["status"] == "completed" and latest["conclusion"] in {"success", "neutral"}, "CodeRabbit review has not completed successfully.")
    # CodeRabbit can report success without posting a formal review when clean.
    # A neutral result, however, requires corroborating current-head review evidence.
    if latest["conclusion"] == "neutral":
        require(
            any(review["user"]["login"] == "coderabbitai[bot]" and review["commit_id"] == sha
                and review["state"] in {"COMMENTED", "APPROVED"} for review in reviews),
            "No submitted CodeRabbit review for the exact PR head.",
        )


def verify_threads(number: int) -> None:
    """Reject changes requested and unresolved review threads across all pages."""
    query = """
    query($owner: String!, $name: String!, $number: Int!, $endCursor: String) {
      repository(owner: $owner, name: $name) {
        pullRequest(number: $number) {
          reviewDecision
          reviewThreads(first: 100, after: $endCursor) {
            nodes { isResolved }
            pageInfo { hasNextPage endCursor }
          }
        }
      }
    }
    """
    owner, name = repo().split("/")
    result = json.loads(command(
        "gh", "api", "graphql", "--paginate", "--slurp",
        "-f", f"query={query}", "-f", f"owner={owner}", "-f", f"name={name}",
        "-F", f"number={number}",
    ))
    require(bool(result), "Review threads unavailable.")
    for page in result:
        require(not page.get("errors"), "Review query failed.")
        pull = page["data"]["repository"]["pullRequest"]
        require(pull["reviewDecision"] != "CHANGES_REQUESTED", "Changes requested.")
        require(all(thread["isResolved"] for thread in pull["reviewThreads"]["nodes"]), "Unresolved review threads remain.")
    require(not pull["reviewThreads"]["pageInfo"]["hasNextPage"], "Review pagination incomplete.")


def verify_pr(number: int, sha: str, version: str, issue: int) -> None:
    """Require the reviewed release-preparation PR to be the main candidate."""
    require(number > 0, "Provide a positive release PR number.")
    pull = api(f"repos/{repo()}/pulls/{number}")
    require(pull["merged"] and pull["merge_commit_sha"] == sha, "Main must be the merged release PR revision.")
    require(pull["base"]["ref"] == "main" and pull["head"]["repo"]["full_name"] == repo(), "Unexpected PR source or target.")
    require(pull["head"]["ref"] == f"release/{version}", "Not the version preparation PR.")
    require(f"Refs #{issue}" in (pull["body"] or "").splitlines(), "Tracking issue differs from the release PR.")
    head = pull["head"]["sha"]
    require(bool(SHA_PATTERN.fullmatch(head)), "Invalid PR head SHA.")
    checks = pages(f"repos/{repo()}/commits/{head}/check-runs?per_page=100&filter=all", "check_runs")
    reviews = json.loads(command("gh", "api", f"repos/{repo()}/pulls/{number}/reviews?per_page=100", "--paginate", "--slurp"))
    verify_review_checks(checks, [review for page in reviews for review in page], head)
    verify_threads(number)


def verify_environment() -> None:
    """Fail closed if the publication environment lacks required approval."""
    environment = api(f"repos/{repo()}/environments/release")
    require(any(rule["type"] == "required_reviewers" and rule.get("reviewers")
                for rule in environment["protection_rules"]), "Configure required release reviewers.")
    policy = environment.get("deployment_branch_policy") or {}
    require(policy.get("custom_branch_policies") and not policy.get("protected_branches"), "Configure a main-only custom branch policy.")
    branches = pages(f"repos/{repo()}/environments/release/deployment-branch-policies?per_page=100", "branch_policies")
    require(len(branches) == 1 and branches[0]["name"] == "main" and branches[0]["type"] == "branch", "Release environment must allow only main.")


def request_review(url: str, sha: str) -> None:
    """Request CodeRabbit only when no current review is running or complete."""
    endpoint = f"repos/{repo()}/commits/{sha}/check-runs?per_page=100&filter=all"
    for _ in range(6):
        checks = [check for check in pages(endpoint, "check_runs")
                  if check["app"]["slug"] == "coderabbitai"]
        if checks:
            latest = max(checks, key=lambda check: check["id"])
            if latest["status"] != "completed" or latest["conclusion"] in {"success", "neutral"}:
                print("CodeRabbit review already running or completed.")
                return
            if latest["conclusion"] == "skipped":
                break
        time.sleep(5)
    command("gh", "pr", "comment", url, "--body", "@coderabbitai review")


def prepare(requested: str, issue: int) -> None:
    """Create one version PR without merging or overwriting another branch."""
    main_sha()
    issue_data(issue)
    current = verify_versions(MANIFEST, CONSTANTS)
    tags = command("git", "tag", "--list").splitlines()
    version = choose_version(requested, current, tags, datetime.now(UTC).date())
    branch = f"release/{version}"
    require(not command("git", "ls-remote", "--heads", "origin", f"refs/heads/{branch}"), "Release branch already exists.")
    bump_versions(MANIFEST, CONSTANTS, version)
    command("git", "config", "user.name", "release-automation[bot]")
    command("git", "config", "user.email", "release-automation[bot]@users.noreply.github.com")
    command("git", "switch", "-c", branch)
    command("git", "add", str(MANIFEST), str(CONSTANTS))
    command("git", "commit", "-m", f"Prepare release {version}")
    command("gh", "auth", "setup-git")
    # Empty expected ref: create only; never overwrite another branch.
    command("git", "push", f"--force-with-lease=refs/heads/{branch}:", "origin", f"HEAD:refs/heads/{branch}")
    url = command("gh", "pr", "create", "--repo", repo(), "--base", "main", "--head", branch,
                  "--title", f"Prepare release {version}",
                  "--body", f"Synchronize manifest and VERSION for v{version}.\n\nRefs #{issue}\n\nRequires CI and CodeRabbit review before merge.")
    print(url)
    request_review(url, command("git", "rev-parse", "HEAD"))


def wait_for_tag_ci(sha: str, tag: str) -> str:
    """Wait for tag-specific CI, never treating main CI as tag CI."""
    endpoint = f"repos/{repo()}/actions/workflows/ci.yaml/runs?head_sha={sha}&event=push&branch={tag}&per_page=100"
    for _ in range(60):
        runs = pages(endpoint, "workflow_runs")
        matches = [run for run in runs if run["head_sha"] == sha and run["head_branch"] == tag and run["event"] == "push"]
        if matches:
            newest = max(matches, key=lambda run: (run["id"], run.get("run_attempt", 1)))
            if newest["status"] == "completed":
                require(newest["conclusion"] == "success", "Tag CI failed; leave the tag intact and investigate.")
                return newest["html_url"]
        time.sleep(10)
    raise ValueError("Tag CI timed out; leave the tag intact and investigate.")


def can_close_issue(body: str, requested: bool) -> bool:
    """Close only explicitly approved issues with completed checklists."""
    return requested and bool(CHECKED.search(body)) and not UNCHECKED.search(body)


def publish(version: str, pr: int, issue: int, close_issue: bool) -> None:
    """Publish a new tag only after review, main CI and protected approval."""
    require(version == parse_version(version).strftime("%Y.%m.%d"), "Use YYYY.MM.DD.")
    sha = main_sha()
    issue_data(issue)
    verify_environment()
    verify_versions(MANIFEST, CONSTANTS, version)
    verify_latest_home_assistant(LOCK, latest_home_assistant())
    verify_pr(pr, sha, version, issue)
    verify_main_ci(sha)
    tag = f"v{version}"
    tags = command("git", "tag", "--list").splitlines()
    require(all(parse_version(version) > parse_version(item[1:]) for item in tags
                if item.startswith("v") and VERSION_PATTERN.fullmatch(item[1:])), "Tag must be newer than every existing release tag.")
    main_sha()
    # Atomic create: GitHub rejects an existing ref; never replace or delete it.
    api(f"repos/{repo()}/git/refs", "-X", "POST", "-f", f"ref=refs/tags/{tag}", "-f", f"sha={sha}")
    ci_url = wait_for_tag_ci(sha, tag)
    main_sha()
    verify_pr(pr, sha, version, issue)
    verify_main_ci(sha)
    verify_latest_home_assistant(LOCK, latest_home_assistant())
    target = api(f"repos/{repo()}/git/ref/tags/{tag}")
    require(target["object"]["sha"] == sha and target["object"]["type"] == "commit", "Tag points elsewhere.")
    release_url = command("gh", "release", "create", tag, "--repo", repo(), "--verify-tag", "--title", tag, "--generate-notes")
    release = api(f"repos/{repo()}/releases/tags/{tag}")
    require(not release["draft"] and not release["prerelease"] and release["tag_name"] == tag, "Release verification failed.")
    print(release_url)
    latest_issue = issue_data(issue)
    command("gh", "issue", "comment", str(issue), "--repo", repo(), "--body",
            f"Published {release_url} from {sha}. Tag CI: {ci_url}. Manual installation criteria are not inferred.")
    if can_close_issue(latest_issue["body"] or "", close_issue):
        command("gh", "issue", "close", str(issue), "--repo", repo(), "--reason", "completed")
    elif close_issue:
        print("Issue remains open: checklist missing or incomplete.")


def main() -> None:
    """Run the selected release operation, reporting safe failure messages."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("check", "prepare", "publish"))
    parser.add_argument("--version", default="")
    parser.add_argument("--issue", type=int, default=0)
    parser.add_argument("--pr", type=int, default=0)
    parser.add_argument("--close-issue", action="store_true")
    args = parser.parse_args()
    try:
        if args.operation == "check":
            verify_versions(MANIFEST, CONSTANTS, args.version or None)
        elif args.operation == "prepare":
            prepare(args.version, args.issue)
        else:
            publish(args.version, args.pr, args.issue, args.close_issue)
    except subprocess.CalledProcessError as error:
        # Do not expose command arguments or authenticated subprocess output.
        raise SystemExit(f"Release command failed (exit {error.returncode}). Inspect repository state before retrying.") from None
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as error:
        raise SystemExit(f"Release validation failed: {error}") from None


if __name__ == "__main__":
    main()

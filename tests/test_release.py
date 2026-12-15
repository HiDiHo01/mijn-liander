"""Offline release version and approval regression tests."""

import json
import runpy
from datetime import date
from pathlib import Path

import pytest

release = runpy.run_path(str(Path(__file__).parents[1] / ".github/scripts/release.py"))


@pytest.mark.parametrize("value", ["2026.02.30", "2026.13.01", "v2026.12.15", "2026.12.15;echo"])
def test_invalid_calendar_version(value: str) -> None:
    """Reject impossible dates and shell-like version inputs."""
    with pytest.raises(ValueError):
        release["parse_version"](value)


def test_select_version() -> None:
    """Use UTC date and compare legacy versions numerically."""
    assert release["choose_version"]("", "2026.12.9", ["v2026.12.10"], date(2026, 12, 11)) == "2026.12.11"


@pytest.mark.parametrize("version", ["2026.12.10", "2026.12.09", "2026.12.8"])
def test_reused_or_noncanonical_version(version: str) -> None:
    """Reject a duplicate, older, or noncanonical new version."""
    with pytest.raises(ValueError):
        release["choose_version"](version, "2026.12.09", ["v2026.12.10"], date(2026, 12, 11))


def test_metadata_synchronization(tmp_path: Path) -> None:
    """Update the exact literals while retaining CRLF and unrelated fields."""
    manifest = tmp_path / "manifest.json"
    constants = tmp_path / "const.py"
    manifest.write_bytes(b'{\n    "version": "2026.12.15", "name": "Test"\n}\n')
    constants.write_bytes(b'API_VERSION = "v1"\r\nVERSION = "2026.12.15"\r\n')
    release["bump_versions"](manifest, constants, "2026.12.16")
    assert json.loads(manifest.read_bytes()) == {"version": "2026.12.16", "name": "Test"}
    assert constants.read_bytes() == b'API_VERSION = "v1"\r\nVERSION = "2026.12.16"\r\n'
    assert release["verify_versions"](manifest, constants, "2026.12.16") == "2026.12.16"
    with pytest.raises(ValueError, match="Release tag"):
        release["verify_versions"](manifest, constants, "2026.12.17")


def test_mismatched_metadata(tmp_path: Path) -> None:
    """Reject inconsistent versions before making any change."""
    manifest = tmp_path / "manifest.json"
    constants = tmp_path / "const.py"
    manifest.write_text('{"version": "2026.12.15"}', encoding="utf-8")
    constants.write_text('VERSION = "2026.12.13"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="differ"):
        release["bump_versions"](manifest, constants, "2026.12.16")
    assert json.loads(manifest.read_text(encoding="utf-8"))["version"] == "2026.12.15"


def test_latest_core(tmp_path: Path) -> None:
    """Require the exact latest stable Core in the lock."""
    lock = tmp_path / "requirements_test.txt"
    lock.write_text("homeassistant==2026.12.2 \\\n", encoding="utf-8")
    release["verify_latest_home_assistant"](lock, "2026.12.2")
    with pytest.raises(ValueError, match="test lock"):
        release["verify_latest_home_assistant"](lock, "2026.12.3")


def test_latest_run_not_stale_success() -> None:
    """Reject a failing, queued or wrong-commit workflow despite older success."""
    good = {"id": 1, "head_sha": "candidate", "event": "push", "status": "completed", "conclusion": "success"}
    assert release["latest_success"]([good], "candidate", "push") == good
    for status, conclusion in [("queued", None), ("completed", "failure"), ("completed", "skipped")]:
        with pytest.raises(ValueError):
            release["latest_success"]([good, dict(good, id=2, status=status, conclusion=conclusion)], "candidate", "push")
    with pytest.raises(ValueError):
        release["latest_success"]([good], "other", "push")


def test_review_requires_current_bot_review() -> None:
    """Reject skipped checks and reviews on stale commits."""
    check = {"id": 1, "app": {"slug": "coderabbitai"}, "status": "completed", "conclusion": "neutral"}
    review = {"user": {"login": "coderabbitai[bot]"}, "commit_id": "head", "state": "COMMENTED"}
    release["verify_review_checks"]([check], [review], "head")
    with pytest.raises(ValueError):
        release["verify_review_checks"]([dict(check, conclusion="skipped")], [review], "head")
    with pytest.raises(ValueError):
        release["verify_review_checks"]([check], [review], "other")


@pytest.mark.parametrize(
    ("body", "requested", "expected"),
    [("- [x] Done", True, True), ("- [x] Done\n- [ ] Install", True, False),
     ("- [x] Done", False, False), ("No criteria", True, False)],
)
def test_issue_closure(body: str, requested: bool, expected: bool) -> None:
    """Require explicit closure authorization and no unchecked acceptance items."""
    assert release["can_close_issue"](body, requested) is expected

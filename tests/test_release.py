"""Offline release version and approval regression tests."""

import json
import runpy
from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest

release = runpy.run_path(str(Path(__file__).parents[1] / ".github/scripts/release.py"))


@pytest.mark.parametrize("value", ["2026.02.30", "2026.13.01", "v2026.12.15", "2026.12.15;echo"])
def test_invalid_calendar_version(value: str) -> None:
    """Reject impossible dates and shell-like version inputs."""
    with pytest.raises(ValueError):
        release["parse_version"](value)


@pytest.mark.parametrize(
    "value",
    [
        "\u0662\u0660\u0662\u0666.12.15",
        "2026.\uff11\uff12.15",
        "2026.12.\u0967\u096b",
    ],
)
def test_non_ascii_calendar_version(value: str) -> None:
    """Reject Unicode decimal digits in every CalVer component."""
    with pytest.raises(ValueError, match="Expected YYYY.MM.DD"):
        release["parse_version"](value)


@pytest.mark.parametrize("value", ["2026.12.15", "2026.1.5"])
def test_ascii_calendar_version(value: str) -> None:
    """Accept ASCII dates, including legacy unpadded components."""
    assert release["parse_version"](value) == date(*map(int, value.split(".")))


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
    good = {"id": 1, "head_sha": "candidate", "head_branch": "main", "event": "push", "status": "completed", "conclusion": "success"}
    assert release["latest_success"]([good], "candidate", "push") == good
    for status, conclusion in [("queued", None), ("completed", "failure"), ("completed", "skipped")]:
        with pytest.raises(ValueError):
            release["latest_success"]([good, dict(good, id=2, status=status, conclusion=conclusion)], "candidate", "push")
    with pytest.raises(ValueError):
        release["latest_success"]([good], "other", "push")
    with pytest.raises(ValueError):
        release["latest_success"]([dict(good, head_branch="v2026.12.16")], "candidate", "push")


def test_review_requires_current_bot_review() -> None:
    """Reject skipped checks and reviews on stale commits."""
    check = {"id": 1, "app": {"slug": "coderabbitai"}, "head_sha": "head", "status": "completed", "conclusion": "neutral"}
    review = {"user": {"login": "coderabbitai[bot]"}, "commit_id": "head", "state": "COMMENTED"}
    release["verify_review_checks"]([check], [review], "head")
    release["verify_review_checks"]([dict(check, conclusion="success")], [], "head")
    with pytest.raises(ValueError):
        release["verify_review_checks"]([check], [], "head")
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


def test_publication_stops_before_tag_on_failed_review(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never create a tag after a failed review gate."""
    globals_ = release["publish"].__globals__
    for name in ("issue_data", "verify_environment", "verify_versions", "verify_latest_home_assistant"):
        monkeypatch.setitem(globals_, name, Mock())
    monkeypatch.setitem(globals_, "main_sha", Mock(return_value="a" * 40))
    monkeypatch.setitem(globals_, "latest_home_assistant", Mock(return_value="2026.12.2"))
    monkeypatch.setitem(globals_, "verify_pr", Mock(side_effect=ValueError("Unresolved review threads remain.")))
    api_mock = Mock()
    monkeypatch.setitem(globals_, "api", api_mock)
    with pytest.raises(ValueError, match="Unresolved review"):
        release["publish"]("2026.12.16", 1, 2, False)
    api_mock.assert_not_called()


def test_publication_stops_after_failed_tag_ci(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never publish a stable release when its tag CI fails."""
    globals_ = release["publish"].__globals__
    for name in ("issue_data", "verify_environment", "verify_versions", "verify_latest_home_assistant", "verify_pr", "verify_main_ci"):
        monkeypatch.setitem(globals_, name, Mock())
    monkeypatch.setitem(globals_, "main_sha", Mock(return_value="a" * 40))
    monkeypatch.setitem(globals_, "repo", Mock(return_value="owner/repo"))
    monkeypatch.setitem(globals_, "latest_home_assistant", Mock(return_value="2026.12.2"))
    command_mock = Mock(return_value="v2026.12.15")
    api_mock = Mock()
    monkeypatch.setitem(globals_, "command", command_mock)
    monkeypatch.setitem(globals_, "api", api_mock)
    monkeypatch.setitem(globals_, "wait_for_tag_ci", Mock(side_effect=ValueError("Tag CI failed")))
    with pytest.raises(ValueError, match="Tag CI failed"):
        release["publish"]("2026.12.16", 1, 2, False)
    api_mock.assert_called_once_with("repos/owner/repo/git/refs", "-X", "POST", "-f",
                                     "ref=refs/tags/v2026.12.16", "-f", f"sha={'a' * 40}")
    command_mock.assert_called_once_with("git", "tag", "--list")

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from stanley.cli import main
from stanley.devenv.verify import (
    REPO_REQUIRED_FILES,
    REQUIRED_FILES,
    Status,
    Verifier,
    find_project_dir,
    summarize,
    to_markdown,
)

REAL_REPO = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="requiere git")


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Repositorio mínimo con la misma estructura y .gitignore que el real."""
    root = tmp_path / "repo"
    project = root / "stanley-ia"
    project.mkdir(parents=True)
    (project / "pyproject.toml").write_text(
        '[project]\nname = "stanley"\nrequires-python = ">=3.12"\n', encoding="utf-8"
    )
    for name in REQUIRED_FILES:
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text("x\n", encoding="utf-8")
    for name in REPO_REQUIRED_FILES:
        source = REAL_REPO / name
        content = source.read_text(encoding="utf-8") if source.is_file() else "x\n"
        (root / name).write_text(content, encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "inicial")
    return project


def _by_id(verifier: Verifier) -> dict[str, Status]:
    return {c.id: c.status for c in verifier.run()}


def test_clean_repository_passes_git_and_file_checks(repo: Path) -> None:
    status = _by_id(Verifier(repo))
    for check_id in ("python", "files", "git-fsck", "git-ignore", "git-secrets", "kernel", "env"):
        assert status[check_id] is Status.OK, check_id


def test_detects_missing_required_file(repo: Path) -> None:
    (repo / "DEVELOPMENT.md").unlink()
    check = Verifier(repo).check_required_files()
    assert check.status is Status.FAIL
    assert "DEVELOPMENT.md" in check.detail


def test_detects_tracked_secret(repo: Path) -> None:
    (repo.parent / ".env").write_text("TOKEN=x\n", encoding="utf-8")
    _git(repo.parent, "add", "-f", ".env")
    _git(repo.parent, "commit", "-q", "-m", "error")
    check = Verifier(repo).check_tracked_secrets()
    assert check.status is Status.FAIL
    assert ".env" in check.detail


def test_detects_weak_gitignore(repo: Path) -> None:
    (repo.parent / ".gitignore").write_text("*.pyc\n", encoding="utf-8")
    check = Verifier(repo).check_git_ignores()
    assert check.status is Status.FAIL
    assert ".env" in check.detail


def test_dirty_tree_is_a_warning(repo: Path) -> None:
    (repo / "nuevo.txt").write_text("x", encoding="utf-8")
    assert Verifier(repo).check_git_integrity().status is Status.WARN


def test_env_example_is_not_a_tracked_secret(repo: Path) -> None:
    assert Verifier(repo).check_tracked_secrets().status is Status.OK  # .env.example rastreado


@pytest.mark.skipif(os.name == "nt", reason="los permisos POSIX no aplican en Windows")
def test_env_permissions_warning(repo: Path) -> None:
    env = repo / ".env"
    env.write_text("A=1\n", encoding="utf-8")
    env.chmod(0o644)
    assert Verifier(repo).check_env_file().status is Status.WARN
    env.chmod(0o600)
    assert Verifier(repo).check_env_file().status is Status.OK


def test_hooks_detection(repo: Path) -> None:
    verifier = Verifier(repo)
    assert verifier.check_hooks().status is Status.WARN
    hooks = repo.parent / ".git" / "hooks"
    for name in ("pre-commit", "pre-push"):
        (hooks / name).write_text("#!/bin/sh\n# generado por pre-commit\n", encoding="utf-8")
    assert verifier.check_hooks().status is Status.OK


def test_failing_commands_are_reported(repo: Path) -> None:
    def failing(command: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        if command[0] == "git":
            return subprocess.CompletedProcess(command, 0, str(repo.parent), "")
        return subprocess.CompletedProcess(command, 1, "", "error simulado")

    verifier = Verifier(repo, full=True, runner=failing)
    assert verifier.check_pip().status is Status.FAIL
    quality = verifier.quality_checks()
    assert [c.status for c in quality] == [Status.FAIL] * 4
    assert all("error simulado" in c.detail for c in quality)


def test_find_project_dir_from_subdirectory(repo: Path) -> None:
    nested = repo / "a" / "b"
    nested.mkdir(parents=True)
    assert find_project_dir(nested) == repo


def test_report_rendering(repo: Path) -> None:
    checks = Verifier(repo).run()
    markdown = to_markdown(checks)
    assert markdown.startswith("# Validación del entorno")
    assert "**Resumen:**" in markdown
    assert sum(summarize(checks).values()) == len(checks)


def test_cli_verify_json_and_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    report = tmp_path / "informe.md"
    code = main(["dev", "verify", "--json", "--report", str(report)])
    data = json.loads(capsys.readouterr().out)
    assert code in (0, 1)
    assert {item["id"] for item in data} >= {"python", "git-ignore", "kernel"}
    assert report.read_text(encoding="utf-8").startswith("# Validación")

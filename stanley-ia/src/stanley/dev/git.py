"""Git y control de versiones de STANLEY DEV (siempre a través del COMPUTER ENGINE).

* Historial, estado, diferencias, contenido de un archivo en una versión, ramas.
* **Checkpoints**: commit de todo el proyecto en los momentos importantes (antes y después de
  generar, antes de cada corrección, al entregar).
* **Recuperar una versión** sin perder nada: primero se guarda el estado actual en un checkpoint
  y después se escribe el contenido antiguo (así siempre se puede volver atrás).
* **Nunca se sobrescribe trabajo del usuario**: si en un repositorio existente hay cambios sin
  confirmar que no hizo STANLEY, :meth:`GitManager.user_changes` lo detecta y DEV se detiene a
  preguntar antes de tocar nada.
* Commit que rompió las pruebas: con el registro de ejecuciones (``dev_runs``) por commit.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from stanley.dev.runner import CommandResult, ComputerRunner, git_identity

LOG_FORMAT = "%H%x1f%h%x1f%an%x1f%aI%x1f%s"


class GitError(RuntimeError):
    pass


@dataclass(frozen=True)
class Commit:
    sha: str
    short: str
    author: str
    date: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return self.__dict__.copy()


class GitManager:
    def __init__(self, runner: ComputerRunner) -> None:
        self.runner = runner

    def _git(self, root: Path, *args: str, title: str) -> CommandResult:
        return self.runner.run(root, [*git_identity(), *args], title=title, timeout_s=120)

    def _ok(self, result: CommandResult, what: str) -> str:
        if result.exit_code != 0:
            raise GitError(f"git {what} falló: {result.output.strip()[-400:] or result.error}")
        return result.output

    def is_repo(self, root: Path) -> bool:
        return (root / ".git").is_dir()

    def init(self, root: Path) -> None:
        if not self.is_repo(root):
            self._ok(self._git(root, "init", "-b", "main", title="git init"), "init")

    def status(self, root: Path) -> list[dict[str, str]]:
        out = self._ok(self._git(root, "status", "--porcelain=v1", title="git status"), "status")
        return [
            {"state": line[:2].strip(), "path": line[3:]}
            for line in out.splitlines()
            if len(line) > 3
        ]

    def user_changes(self, root: Path, managed: set[str]) -> list[str]:
        """Cambios sin confirmar en archivos que STANLEY no gestiona (trabajo del usuario)."""
        if not self.is_repo(root):
            return []
        return [c["path"] for c in self.status(root) if c["path"] not in managed]

    def checkpoint(self, root: Path, message: str) -> str | None:
        """Commit de todo el proyecto; ``None`` si no había cambios."""
        self.init(root)
        # Las salidas del Test Engine (.stanley-build) nunca entran en el historial del proyecto
        add = ["add", "-A", "--", ".", ":(exclude).stanley-build"]
        self._ok(self._git(root, *add, title="git add"), "add")
        if not self.status(root):
            return None
        self._ok(
            self._git(root, "commit", "-m", f"STANLEY DEV: {message}"[:200], title="git commit"),
            "commit",
        )
        return self.head(root)

    def head(self, root: Path) -> str:
        return self._ok(
            self._git(root, "rev-parse", "HEAD", title="git rev-parse"), "rev-parse"
        ).strip()

    def log(self, root: Path, limit: int = 50) -> list[Commit]:
        if not self.is_repo(root):
            return []
        result = self._git(
            root,
            "log",
            f"-{max(1, min(limit, 500))}",
            f"--pretty=format:{LOG_FORMAT}",
            title="git log",
        )
        if result.exit_code != 0:  # repositorio sin commits
            return []
        commits = []
        for line in result.output.splitlines():
            parts = line.split("\x1f")
            if len(parts) == 5:
                commits.append(Commit(*parts))
        return commits

    def diff(
        self, root: Path, base: str | None = None, target: str | None = None, *, stat: bool = False
    ) -> str:
        args = ["diff", "--no-color"] + (["--stat"] if stat else [])
        args += [a for a in (base, target) if a]
        return self._ok(self._git(root, *args, title="git diff"), "diff")

    def show_file(self, root: Path, commit: str, path: str) -> str:
        return self._ok(self._git(root, "show", f"{commit}:{path}", title="git show"), "show")

    def branch(self, root: Path, name: str) -> None:
        self._ok(self._git(root, "switch", "-c", name, title=f"git switch -c {name}"), "switch")

    def branches(self, root: Path) -> list[str]:
        out = self._ok(self._git(root, "branch", "--list", title="git branch"), "branch")
        return [b.strip(" *") for b in out.splitlines() if b.strip()]

    def restore(self, root: Path, commit: str, paths: list[str]) -> dict[str, Any]:
        """Recupera archivos de una versión anterior sin perder el estado actual."""
        saved = self.checkpoint(root, f"antes de recuperar {commit[:8]}")
        contents = {path: self.show_file(root, commit, path) for path in paths}
        self.runner.write_files(root, contents, reason=f"recuperar {commit[:8]}")
        after = self.checkpoint(root, f"recuperado {', '.join(paths)[:80]} de {commit[:8]}")
        return {"saved_before": saved, "restored_commit": after, "paths": paths}


def first_bad_commit(runs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Con ejecuciones ordenadas de la más antigua a la más nueva (cada una con ``commit`` y
    ``ok``), el primer commit en fallar después del último en pasar."""
    last_good = None
    for run in runs:
        if run.get("ok"):
            last_good = run
        elif last_good is not None and run.get("commit") != last_good.get("commit"):
            return {"bad": run.get("commit"), "last_good": last_good.get("commit")}
    return None

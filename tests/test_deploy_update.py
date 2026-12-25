"""deploy/update.sh against throwaway git repositories.

`sudo`, `uv` and the service are stand-ins: the fake sudo accepts only the
command deploy/ecuador-mcp-update.sudoers allows, and "restarts" by publishing
the checkout's HEAD where the fake curl reads /health. A commit holding a file
named BROKEN does not come up.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parent.parent / "deploy"

pytestmark = pytest.mark.skipif(
    os.name == "nt" or not all(map(shutil.which, ("bash", "git", "flock"))),
    reason="needs bash, git and flock",
)

FAKE_SUDO = """#!/bin/sh
[ "$*" = "-n /usr/bin/systemctl restart ecuador-mcp" ] || { echo "refused: $*" >&2; exit 1; }
echo restart >>"$STATE/calls"
rm -f "$STATE/health"
[ -e "$STATE/down" ] && exit 0
[ -e BROKEN ] || git rev-parse HEAD >"$STATE/health"
"""
FAKE_UV = """#!/bin/sh
echo "uv $*" >>"$STATE/calls"
[ ! -e NOSYNC ]
"""
FAKE_CURL = """#!/bin/sh
[ -s "$STATE/health" ] || exit 7
printf '{"status": "ok", "commit": "%s", "sources": {}}' "$(cat "$STATE/health")"
"""
FAKE_PYTHON = """#!/bin/sh
[ ! -e NOIMPORT ]
"""
SYNC = "uv sync --no-dev --locked"


class Vm:
    """A remote, a clone of it with a running service, and a way to push."""

    def __init__(self, root: Path):
        self.state, self.author, self.clone = root / "state", root / "author", root / "clone"
        self.state.mkdir()
        fakes = root / "bin"
        fakes.mkdir()
        scripts = {"sudo": FAKE_SUDO, "uv": FAKE_UV, "curl": FAKE_CURL}
        for name, body in scripts.items():
            (fakes / name).write_text(body)
            (fakes / name).chmod(0o755)
        self.env = {
            "PATH": f"{fakes}:{os.environ['PATH']}",
            "HOME": str(root),
            "STATE": str(self.state),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
            "UPDATE_HEALTH_TIMEOUT": "0",
        }
        self.git(root, "init", "-q", "--bare", "-b", "main", "remote.git")
        self.git(root, "clone", "-q", "remote.git", "author")
        self.git(self.author, "checkout", "-q", "-b", "main")
        (self.author / "deploy").mkdir()
        shutil.copy2(DEPLOY / "update.sh", self.author / "deploy" / "update.sh")
        self.first = self.push("app.py")
        self.git(root, "clone", "-q", "remote.git", "clone")
        python = self.clone / ".venv" / "bin" / "python"
        python.parent.mkdir(parents=True)
        python.write_text(FAKE_PYTHON)
        python.chmod(0o755)
        self.serve(self.first)

    def git(self, cwd: Path, *args: str) -> str:
        done = subprocess.run(
            ["git", *args], cwd=cwd, env=self.env, capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def push(self, name: str, *, remove: str = "", force: bool = False) -> str:
        (self.author / name).write_text(name)
        if remove:
            (self.author / remove).unlink()
        self.git(self.author, "add", "-A")
        self.git(self.author, "commit", "-q", "-m", name)
        self.git(self.author, "push", "-q", *(["--force"] if force else []), "origin", "main")
        return self.git(self.author, "rev-parse", "HEAD")

    def serve(self, commit: str) -> None:
        (self.state / "health").write_text(commit)

    def update(self, **env: str) -> subprocess.CompletedProcess:
        (self.state / "calls").unlink(missing_ok=True)
        return subprocess.run(
            [str(self.clone / "deploy" / "update.sh")],
            env=self.env | env,
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )

    @property
    def calls(self) -> list[str]:
        path = self.state / "calls"
        return path.read_text().splitlines() if path.exists() else []

    @property
    def head(self) -> str:
        return self.git(self.clone, "rev-parse", "HEAD")

    @property
    def running(self) -> str:
        path = self.state / "health"
        return path.read_text().strip() if path.exists() else ""


@pytest.fixture
def vm(tmp_path):
    return Vm(tmp_path)


def test_update_moves_checkout_and_service(vm):
    new = vm.push("b.py")
    done = vm.update()
    assert done.returncode == 0, done.stderr
    assert (vm.head, vm.running) == (new, new)
    assert vm.calls == [SYNC, "restart"]
    assert f"el servicio corre {new[:12]}" in done.stdout
    assert vm.git(vm.clone, "status", "--porcelain", "--untracked-files=no") == ""


def test_nothing_to_do(vm):
    done = vm.update()
    assert done.returncode == 0
    assert "Al día" in done.stdout
    assert vm.calls == []


def test_current_checkout_with_an_old_service_is_reported(vm):
    vm.push("b.py")
    vm.git(vm.clone, "pull", "-q", "--ff-only")
    done = vm.update()
    assert done.returncode == 1
    assert f"el servicio corre {vm.first[:12]}" in done.stderr
    assert vm.calls == []


def test_failed_start_rolls_back_once(vm):
    bad = vm.push("BROKEN")
    done = vm.update()
    assert done.returncode == 1
    assert (vm.head, vm.running) == (vm.first, vm.first)
    assert vm.calls == [SYNC, "restart", SYNC, "restart"]
    assert f"{bad[:12]} no arrancó" in done.stderr

    # The timer comes back every hour: the same commit must not cost another outage.
    again = vm.update()
    assert again.returncode == 1
    assert "ya falló antes" in again.stderr
    assert vm.calls == []
    assert vm.update(UPDATE_RETRY="1").returncode == 1
    assert vm.calls == [SYNC, "restart", SYNC, "restart"]

    fixed = vm.push("c.py", remove="BROKEN")
    assert vm.update().returncode == 0
    assert (vm.head, vm.running) == (fixed, fixed)


def test_rollback_that_does_not_come_up_is_exit_2(vm):
    vm.push("b.py")
    (vm.state / "down").touch()
    done = vm.update()
    assert done.returncode == 2
    assert vm.head == vm.first
    assert "necesita atención" in done.stderr


@pytest.mark.parametrize("marker", ["NOSYNC", "NOIMPORT"])
def test_commit_that_cannot_be_installed_causes_no_restart(vm, marker):
    vm.push(marker)
    done = vm.update()
    assert done.returncode == 1
    assert (vm.head, vm.running) == (vm.first, vm.first)
    assert "restart" not in vm.calls


def test_dirty_tree_is_refused(vm):
    vm.push("b.py")
    (vm.clone / "app.py").write_text("edited on the VM")
    done = vm.update()
    assert done.returncode == 1
    assert "app.py" in done.stderr
    assert (vm.clone / "app.py").read_text() == "edited on the VM"
    assert vm.head == vm.first
    assert vm.calls == []


def test_untracked_file_in_the_way_is_kept(vm):
    vm.push("b.py")
    (vm.clone / "b.py").write_text("mine")
    done = vm.update()
    assert done.returncode == 1
    assert (vm.clone / "b.py").read_text() == "mine"
    assert vm.head == vm.first
    assert vm.calls == []


def test_rewritten_remote_history_stops(vm):
    vm.git(vm.author, "commit", "-q", "--amend", "-m", "rewritten")
    vm.push("b.py", force=True)
    done = vm.update()
    assert done.returncode == 1
    assert "la historia remota se reescribió" in done.stderr
    assert (vm.head, vm.running) == (vm.first, vm.first)
    assert vm.calls == []


def test_local_commit_stops(vm):
    (vm.clone / "local.py").write_text("x")
    vm.git(vm.clone, "add", "local.py")
    vm.git(vm.clone, "commit", "-q", "-m", "local")
    local = vm.head
    done = vm.update()
    assert done.returncode == 1
    assert vm.head == local
    assert vm.calls == []


def test_other_branch_and_unreachable_remote_stop(vm):
    vm.push("b.py")
    vm.git(vm.clone, "checkout", "-q", "-b", "prueba")
    assert "no está en la rama main" in vm.update().stderr
    vm.git(vm.clone, "checkout", "-q", "main")
    vm.git(vm.clone, "remote", "set-url", "origin", str(vm.state / "nada.git"))
    done = vm.update()
    assert done.returncode == 1
    assert "git fetch falló" in done.stderr
    assert vm.calls == []


def test_second_run_does_not_start(vm):
    vm.push("b.py")
    lock = vm.clone / ".git" / "ecudata-update.lock"
    holder = subprocess.Popen(
        ["flock", str(lock), "sh", "-c", "echo ready; read _"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        holder.stdout.readline()
        assert vm.update().returncode == 75
        assert vm.head == vm.first
    finally:
        holder.communicate(b"\n")


def test_interrupted_run_is_finished(vm):
    """Cut after the merge: the checkout is current but the service is not."""
    new = vm.push("b.py")
    vm.git(vm.clone, "pull", "-q", "--ff-only")
    (vm.clone / ".git" / "ecudata-update.pending").write_text(vm.first)
    done = vm.update()
    assert done.returncode == 0, done.stderr
    assert "quedó a medias" in done.stdout
    assert vm.running == new


def test_interrupted_rollback_is_finished(vm):
    bad = vm.push("BROKEN")
    vm.git(vm.clone, "pull", "-q", "--ff-only")
    (vm.clone / ".git" / "ecudata-update.pending").write_text(vm.first)
    (vm.clone / ".git" / "ecudata-update.failed").write_text(bad)
    done = vm.update()
    assert done.returncode == 1
    assert (vm.head, vm.running) == (vm.first, vm.first)


def test_units_match_the_script():
    rule = (DEPLOY / "ecuador-mcp-update.sudoers").read_text()
    allowed = re.search(r"NOPASSWD: (.+)", rule).group(1)
    assert allowed == "/usr/bin/systemctl restart ecuador-mcp"
    unit = (DEPLOY / "ecuador-mcp-update.service").read_text()
    # systemd implies NoNewPrivileges, which breaks sudo, for these.
    settings = {line.partition("=")[0] for line in unit.splitlines() if not line.startswith("#")}
    assert not settings & {
        "NoNewPrivileges",
        "PrivateDevices",
        "SystemCallFilter",
        "RestrictNamespaces",
        "RestrictAddressFamilies",
        "ProtectKernelModules",
        "LockPersonality",
    }

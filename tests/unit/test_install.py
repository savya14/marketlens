"""ops/install.sh: when it stops, and what it leaves alone.

Docker is a stand-in that notes its calls. The CI job `install` runs the script on the real one.
"""

import os
import pty
import select
import shutil
import signal
import socket
import stat
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest
import yaml

from tests.helpers import ROOT

SCRIPT = ROOT / "ops" / "install.sh"
ADDRESS = "someone@marketlens.test"
RELEASE_FILES = ("docker-compose.yml", "docker-compose.prod.yml", "Caddyfile")

DOCKER = r"""#!/bin/bash
echo "$*" >> "$STUB/calls"
case "$*" in
  "info "*) [ -z "$DOCKER_DOWN" ] || exit 1; echo "${DOCKER_MEMORY:-8000000000}" ;;
  "volume inspect "*) [ -n "$OLD_VOLUME" ] ;;
  "compose ps "* | *" ps --all "*) [ -z "$APP_RUNNING" ] || echo 0123 ;;
  *"config --quiet") [ -z "$OLD_COMPOSE" ] ;;
  *"from pg_database"*) [ -z "$DATABASE_BROKEN" ] || { echo "no answer" >&2; exit 2; }; echo 1 ;;
  *to_regclass*) if [ -e "$STUB/restored" ] || [ -n "$HAS_DATA" ]; then echo t; else echo f; fi ;;
  *pg_restore*) cat > "$STUB/restored" ;;
esac
"""
CURL = r"""#!/bin/bash
echo "$*" >> "$STUB/downloads"
case "$*" in
  *releases/latest*) echo "https://github.test/releases${LATEST:+/tag/$LATEST}" ;;
  *127.0.0.1*) ;;
  *) exec /usr/bin/curl "$@" ;;
esac
"""


@dataclass
class Computer:
    """A home folder, the files of a release, and stand-ins for `docker` and `curl`."""

    root: Path
    settings: dict[str, str] = field(default_factory=dict)

    @property
    def folder(self) -> Path:
        return self.root / "home" / "marketlens"

    @property
    def files(self) -> Path:
        return self.root / "release"

    @property
    def calls(self) -> str:
        file = self.root / "calls"
        return file.read_text() if file.exists() else ""

    def environment(self, **extra: str) -> dict[str, str]:
        return {
            "PATH": f"{self.root / 'bin'}:/usr/bin:/bin:/usr/sbin:/sbin",
            "HOME": str(self.root / "home"),
            "STUB": str(self.root),
            "MARKETLENS_RELEASE": "v1.0.0",
            "MARKETLENS_FILES": self.files.as_uri(),
            "MARKETLENS_PORT": self.settings["port"],
            **extra,
        }

    def install(self, **extra: str) -> subprocess.CompletedProcess[str]:
        """As a user does: through a pipe. In a session of its own, so there is no terminal."""
        with SCRIPT.open() as script:
            return subprocess.run(
                ["/bin/bash"],
                stdin=script,
                env=self.environment(**extra),
                cwd=self.root,
                capture_output=True,
                text=True,
                timeout=60,
                start_new_session=True,
            )

    def env(self) -> dict[str, str]:
        lines = (self.folder / ".env").read_text().splitlines()
        assert len({line.split("=")[0] for line in lines}) == len(lines), "a setting is there twice"
        return dict(line.split("=", 1) for line in lines)


@pytest.fixture
def computer(tmp_path: Path) -> Iterator[Computer]:
    for name in ("bin", "home", "release"):
        (tmp_path / name).mkdir()
    for name, text in (("docker", DOCKER), ("curl", CURL)):
        (tmp_path / "bin" / name).write_text(text)
        (tmp_path / "bin" / name).chmod(0o755)
    for name in RELEASE_FILES:
        (tmp_path / "release" / name).write_text(f"{name} of v1.0.0")
    dump = tmp_path / "release" / "marketlens-db.dump"
    dump.write_text("the database")
    digest = subprocess.run(
        ["shasum", "-a", "256", dump.name], cwd=dump.parent, capture_output=True
    )
    (tmp_path / "release" / "marketlens-db.dump.sha256").write_bytes(digest.stdout)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = str(free.getsockname()[1])
    yield Computer(tmp_path, {"port": port})


def stopped(done: subprocess.CompletedProcess[str], reason: str) -> None:
    assert done.returncode == 1, done.stdout + done.stderr
    assert "Stopped: " in done.stderr and reason in done.stderr


def test_a_first_install_restores_the_database_then_starts_the_app(computer: Computer) -> None:
    done = computer.install()

    assert done.returncode == 0, done.stderr
    assert f"http://localhost:{computer.settings['port']}" in done.stdout
    assert (computer.root / "restored").read_text() == "the database"
    order = [
        "up --detach --wait postgres redis",
        "create database incoming",
        "timescaledb_pre_restore",
        "pg_restore",
        "timescaledb_post_restore",
        "drop database if exists marketlens",
        "alter database incoming rename to marketlens",
        "alembic upgrade head",
        "up --detach --wait --wait-timeout",
    ]
    places = [computer.calls.index(call) for call in order]
    assert places == sorted(places)
    left = sorted(path.name for path in computer.folder.iterdir())
    assert left == [".env", "docker-compose.prod.yml", "docker-compose.yml", "ops"]


def test_no_download_waits_long_for_an_address_that_does_not_answer(computer: Computer) -> None:
    done = computer.install(MARKETLENS_RELEASE="", LATEST="v3.2.1")

    assert done.returncode == 0, done.stderr
    assert "Downloading the files of v3.2.1" in done.stdout
    calls = (computer.root / "downloads").read_text().splitlines()
    downloads = [call for call in calls if "127.0.0.1" not in call]
    assert len(downloads) == 6  # the latest release, three files, the database and its checksum
    assert all("--connect-timeout 10 " in call for call in downloads)


def test_the_passwords_are_random_private_and_never_shown(computer: Computer) -> None:
    done = computer.install()
    env = computer.env()
    passwords = [env["POSTGRES_PASSWORD"], env["REDIS_PASSWORD"]]

    assert len(set(passwords)) == 2
    for password in passwords:
        assert len(password) == 40 and password.isalnum()
        assert password not in done.stdout + done.stderr + computer.calls
    assert stat.S_IMODE((computer.folder / ".env").stat().st_mode) == 0o600


def test_running_it_again_changes_nothing_and_keeps_the_database(computer: Computer) -> None:
    computer.install(MARKETLENS_SEC_EMAIL=ADDRESS)
    before = computer.env()
    (computer.root / "calls").unlink()

    done = computer.install()

    assert done.returncode == 0, done.stderr
    assert computer.env() == before
    assert "drop database" not in computer.calls and "pg_restore" not in computer.calls


def test_an_update_takes_the_new_files_and_keeps_everything_else(computer: Computer) -> None:
    computer.install(MARKETLENS_SEC_EMAIL=ADDRESS)
    before = computer.env()
    for name in RELEASE_FILES:
        (computer.files / name).write_text(f"{name} of v2.0.0")
    (computer.root / "calls").unlink()

    done = computer.install(MARKETLENS_RELEASE="v2.0.0")

    assert done.returncode == 0, done.stderr
    assert computer.env() == before | {"RELEASE": "v2.0.0"}
    assert (computer.folder / "ops/caddy/Caddyfile").read_text() == "Caddyfile of v2.0.0"
    assert "rm --stop --force caddy" in computer.calls
    assert "drop database" not in computer.calls


@pytest.mark.parametrize("problem", ["a missing file", "an old Compose"])
def test_an_update_that_fails_leaves_the_installed_release(
    computer: Computer, problem: str
) -> None:
    computer.install()
    before = computer.env()
    (computer.files / "docker-compose.yml").write_text("docker-compose.yml of v2.0.0")
    extra = {"MARKETLENS_RELEASE": "v2.0.0"}
    if problem == "a missing file":
        (computer.files / "Caddyfile").unlink()
    else:
        extra["OLD_COMPOSE"] = "yes"

    done = computer.install(**extra)

    assert done.returncode != 0
    assert computer.env() == before
    assert (computer.folder / "docker-compose.yml").read_text() == "docker-compose.yml of v1.0.0"


@pytest.mark.parametrize(
    ("setting", "reason"),
    [
        ({"DOCKER_DOWN": "yes"}, "Docker does not answer"),
        ({"DOCKER_MEMORY": "1000000000"}, "1000 MB of memory; MarketLens needs 2000 MB"),
        ({"OLD_VOLUME": "yes"}, "start again: docker compose -p marketlens-app down -v"),
        ({"MARKETLENS_RELEASE": "", "LATEST": ""}, "there is no release"),
        ({"MARKETLENS_RELEASE": "v1/../x"}, "there is no release"),
    ],
)
def test_it_stops_before_it_makes_anything(
    computer: Computer, setting: dict[str, str], reason: str
) -> None:
    stopped(computer.install(**setting), reason)

    assert not computer.folder.exists()
    assert "compose up" not in computer.calls


def test_without_docker_it_says_where_to_get_it(computer: Computer) -> None:
    # Only what the script needs until then: a real Docker may be in the same folder as `uname`.
    tools = computer.root / "bin"
    (tools / "docker").unlink()
    (tools / "uname").symlink_to(shutil.which("uname") or "")

    stopped(computer.install(PATH=str(tools)), "https://docs.docker.com/get-docker/")


def test_the_latest_release_is_the_default(computer: Computer) -> None:
    done = computer.install(MARKETLENS_RELEASE="", LATEST="v3.2.1")

    assert done.returncode == 0, done.stderr
    assert computer.env()["RELEASE"] == "v3.2.1"


def test_a_folder_with_other_files_is_left_alone(computer: Computer) -> None:
    computer.folder.mkdir()
    (computer.folder / ".env").write_text("SOMETHING=else\n")

    stopped(computer.install(), "has other files in it")

    assert (computer.folder / ".env").read_text() == "SOMETHING=else\n"
    assert len(list(computer.folder.iterdir())) == 1


def test_a_port_of_another_program_is_not_taken_but_its_own_is_kept(computer: Computer) -> None:
    with socket.socket() as other:
        other.bind(("127.0.0.1", int(computer.settings["port"])))
        other.listen()
        stopped(computer.install(), "is used by another program")

    assert computer.install().returncode == 0
    with socket.socket() as own:
        own.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        own.bind(("127.0.0.1", int(computer.settings["port"])))
        own.listen()
        assert computer.install(APP_RUNNING="yes", MARKETLENS_PORT="").returncode == 0


def test_a_damaged_database_file_is_deleted_and_never_restored(computer: Computer) -> None:
    (computer.files / "marketlens-db.dump").write_text("half of the da")

    stopped(computer.install(), "damaged or incomplete")

    assert "pg_restore" not in computer.calls and "drop database" not in computer.calls
    assert not list(computer.folder.glob("*.dump*"))


def test_a_database_that_cannot_be_asked_is_neither_replaced_nor_used(computer: Computer) -> None:
    done = computer.install(DATABASE_BROKEN="yes")

    assert done.returncode != 0
    assert "It failed while looking at the database" in done.stderr
    assert "no answer" in done.stderr
    assert "drop database" not in computer.calls and "alembic" not in computer.calls


def test_data_that_is_there_is_never_replaced(computer: Computer) -> None:
    assert computer.install(HAS_DATA="yes").returncode == 0
    assert "drop database" not in computer.calls and "pg_restore" not in computer.calls


def test_an_address_switches_the_updates_on_and_none_switches_them_off(computer: Computer) -> None:
    computer.install(MARKETLENS_SEC_EMAIL=ADDRESS)
    assert computer.env()["SEC_USER_AGENT"] == f"MarketLens {ADDRESS}"
    assert computer.env()["COMPOSE_PROFILES"] == "updates"
    assert "rm --stop --force worker-io" not in computer.calls

    computer.install(MARKETLENS_SEC_EMAIL="", APP_RUNNING="yes")
    assert (computer.env()["SEC_USER_AGENT"], computer.env()["COMPOSE_PROFILES"]) == ("", "")
    assert "rm --stop --force worker-io worker-cpu" in computer.calls


@pytest.mark.parametrize("address", ["nobody", "a@b", "a@b.c d", "$(id)@b.c", "a@b.c\nX=1"])
def test_what_is_no_address_is_refused(computer: Computer, address: str) -> None:
    stopped(computer.install(MARKETLENS_SEC_EMAIL=address), "not an e-mail address")

    assert "SEC_USER_AGENT" not in computer.env()


def test_with_a_terminal_it_asks_even_though_it_comes_through_a_pipe(computer: Computer) -> None:
    command = f"cat '{SCRIPT}' | /bin/bash"
    # Python ignores the signal for a closed pipe, and so does what is started this way.
    pid, terminal = pty.fork()
    if pid == 0:
        os.chdir(computer.root)
        os.execve("/bin/bash", ["bash", "-c", command], computer.environment())
    shown, answers = b"", [b"nonsense\n", f"{ADDRESS}\n".encode()]
    while select.select([terminal], [], [], 10)[0]:
        try:
            piece = os.read(terminal, 4096)
        except OSError:  # Linux: the other end is closed
            break
        if not piece:
            break
        shown += piece
        if answers and shown.count(b"Enter for none: ") > 2 - len(answers):
            os.write(terminal, answers.pop(0))
    if answers:  # it never asked, and may be waiting for something else
        os.kill(pid, signal.SIGKILL)
    _, status = os.waitpid(pid, 0)

    assert os.waitstatus_to_exitcode(status) == 0, shown.decode()
    assert b"That is not an e-mail address." in shown
    assert computer.env()["SEC_USER_AGENT"] == f"MarketLens {ADDRESS}"


def test_the_volume_it_looks_for_is_the_one_a_release_makes() -> None:
    text = (ROOT / "docker-compose.prod.yml").read_text()
    name = next(line for line in text.splitlines() if line.startswith("name: ")).split()[1]
    volumes = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["volumes"]

    assert "pgdata" in volumes
    assert f'PROJECT="{name}"\nDATA_VOLUME="${{PROJECT}}_pgdata"\n' in SCRIPT.read_text()

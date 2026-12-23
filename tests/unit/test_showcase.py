"""scripts/showcase.py (spec launch.md 7.2) without a container: the file of the release, the order
of the steps, and what is left when one of them fails."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.helpers import load_script

script = load_script("showcase")

DUMP = b"the database file of a release"


# --------------------------------------------------------------------------------------
# The file of the release
# --------------------------------------------------------------------------------------


class Releases:
    """GitHub's download server: the checksum of DUMP, and `served` as the file itself."""

    def __init__(self, served: bytes = DUMP) -> None:
        self.asked: list[str] = []
        self.served = served
        self.client = httpx.Client(transport=httpx.MockTransport(self._answer))

    def _answer(self, request: httpx.Request) -> httpx.Response:
        assert str(request.url).startswith(script.RELEASE_FILES)
        name = request.url.path.rsplit("/", 1)[-1]
        self.asked.append(name)
        if name.endswith(".sha256"):
            digest = hashlib.sha256(DUMP).hexdigest()
            return httpx.Response(200, text=f"{digest}  {script.DUMP}\n")
        return httpx.Response(200, content=self.served)


def test_the_file_is_downloaded_once(tmp_path: Path) -> None:
    releases = Releases()

    first = script.release_file(releases.client, tmp_path / "new")
    second = script.release_file(releases.client, tmp_path / "new")

    assert first == second and first.read_bytes() == DUMP
    checksum = f"{script.DUMP}.sha256"
    assert releases.asked == [checksum, script.DUMP, checksum]


def test_the_file_of_another_release_is_replaced(tmp_path: Path) -> None:
    (tmp_path / script.DUMP).write_bytes(b"of the release before")

    assert script.release_file(Releases().client, tmp_path).read_bytes() == DUMP


def test_a_damaged_download_is_not_kept(tmp_path: Path) -> None:
    with pytest.raises(script.Stopped, match="damaged or incomplete"):
        script.release_file(Releases(served=DUMP[:10]).client, tmp_path)

    assert not (tmp_path / script.DUMP).exists()


# --------------------------------------------------------------------------------------
# The containers
# --------------------------------------------------------------------------------------


def test_only_this_computer_reaches_a_container(monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[tuple[str, ...]] = []

    def docker(*arguments: str) -> str:
        commands.append(arguments)
        return "127.0.0.1:50123"

    monkeypatch.setattr(script, "docker", docker)

    assert script.start("postgres") == "127.0.0.1:50123"
    assert "127.0.0.1::5432" in commands[0]  # a free port, so it can stand beside the real one


def test_the_addresses_never_come_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """In .env and in the environment are the addresses of the real database."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://me:secret@localhost:5432/marketlens")
    monkeypatch.setenv("REDIS_URL", "redis://:secret@localhost:6379/0")
    monkeypatch.setenv("RAW_DATA_DIR", "data/raw")

    settings = script.settings_for("127.0.0.1:50123", "127.0.0.1:50124", tmp_path)

    assert str(settings.database_url) == "postgresql+asyncpg://postgres@127.0.0.1:50123/restored"
    assert str(settings.redis_url) == "redis://127.0.0.1:50124/0"
    assert settings.raw_data_dir == tmp_path


# --------------------------------------------------------------------------------------
# The order, and a step that fails
# --------------------------------------------------------------------------------------


@pytest.fixture
def steps(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    """Every step replaced by its name in this list; `work` is an empty folder."""
    done: list[str] = []

    def step(name: str, result: Any = None) -> Callable[..., Any]:
        def run(*_: Any, **__: Any) -> Any:
            done.append(name)
            return result

        return run

    def step_async(name: str) -> Callable[..., Any]:
        async def run(*_: Any, **__: Any) -> None:
            done.append(name)

        return run

    def start(service: str, *_: str) -> str:
        done.append(service)
        return "127.0.0.1:1"

    monkeypatch.setattr(script, "WORK", tmp_path)
    monkeypatch.setattr(script, "start", start)
    monkeypatch.setattr(script, "wait_until_ready", lambda *_: None)
    monkeypatch.setattr(script, "remove_containers", step("remove"))
    monkeypatch.setattr(script, "ask_the_sec", step("ask"))
    monkeypatch.setattr(script, "release_file", step("download", tmp_path / script.DUMP))
    monkeypatch.setattr(script, "restore", step("restore"))
    monkeypatch.setattr(script, "migrate", step("migrate"))
    monkeypatch.setattr(script, "keep_companies", step_async("keep"))
    monkeypatch.setattr(script, "bring_up_to_date", step_async("update"))
    return done


RESTORED = ["download", "postgres", "restore", "migrate", "keep"]


def state(folder: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((folder / script.STATE).read_text())
    return data


def test_the_sec_is_asked_before_the_long_steps(steps: list[str], tmp_path: Path) -> None:
    script.make_data(ask=True)

    assert steps == ["remove", "redis", "ask", *RESTORED, "update"]
    assert state(tmp_path)["release"] == script.RELEASE
    assert state(tmp_path)["refreshed"] is not None


def test_without_the_update_the_sec_is_asked_nothing(steps: list[str], tmp_path: Path) -> None:
    script.make_data(ask=False)

    assert steps == ["remove", "redis", *RESTORED]
    assert state(tmp_path)["refreshed"] is None  # the pages must not claim a refresh


@pytest.mark.parametrize("failing", ["ask_the_sec", "restore", "bring_up_to_date"])
def test_a_step_that_fails_leaves_nothing_to_build_from(
    steps: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failing: str,
) -> None:
    (tmp_path / script.STATE).write_text("{}")  # of the day before

    def fail(*_: Any, **__: Any) -> None:
        raise script.Stopped("not today")

    monkeypatch.setattr(script, failing, fail)

    assert script.main(["data"]) == 1
    assert "showcase: STOPPED: Stopped: not today" in capsys.readouterr().err
    assert steps[-1] == "remove"
    assert not (tmp_path / script.STATE).exists()


@pytest.mark.parametrize("problem", [None, "REFUSED: 403"])
def test_one_bad_answer_of_the_sec_is_enough_to_stop(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], problem: str | None
) -> None:
    async def check(_: object) -> list[Any]:
        answer = script.sec_check.Answer
        return [answer("filing list", None, 0.1), answer("report", problem, 0.1)]

    monkeypatch.setattr(script.sec_check, "check", check)

    if problem is None:
        script.ask_the_sec(None)
    else:
        with pytest.raises(script.Stopped, match="does not answer"):
            script.ask_the_sec(None)
    assert capsys.readouterr().out.count("showcase: SEC: ") == 2

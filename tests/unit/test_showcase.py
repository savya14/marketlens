"""scripts/showcase.py (spec launch.md 7.2) without a container: the file of the release, the order
of the steps, the check of the pages, and what is left when something fails."""

import hashlib
import json
import subprocess
import sys
from collections.abc import Callable, Iterable
from contextlib import nullcontext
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

    def step_async(name: str, result: Any = None) -> Callable[..., Any]:
        async def run(*_: Any, **__: Any) -> Any:
            done.append(name)
            return result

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
    monkeypatch.setattr(script, "bring_up_to_date", step_async("update", ["JPM"]))
    return done


RESTORED = ["download", "postgres", "restore", "migrate", "keep"]


def state(folder: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((folder / script.STATE).read_text())
    return data


def test_the_sec_is_asked_before_the_long_steps(steps: list[str], tmp_path: Path) -> None:
    script.make_data(["JPM", "NVDA"], ask=True)

    assert steps == ["remove", "redis", "ask", *RESTORED, "update"]
    assert state(tmp_path)["release"] == script.RELEASE
    assert state(tmp_path)["refreshed"] is not None
    assert state(tmp_path)["companies"] == ["JPM", "NVDA"]
    assert state(tmp_path)["not_refreshed"] == ["JPM"]  # its pages say so


def test_without_the_update_the_sec_is_asked_nothing(steps: list[str], tmp_path: Path) -> None:
    script.make_data(["NVDA"], ask=False)

    assert steps == ["remove", "redis", *RESTORED]
    assert state(tmp_path)["refreshed"] is None  # the pages must not claim a refresh
    assert state(tmp_path)["not_refreshed"] == []


def test_the_companies_are_those_of_the_universe() -> None:
    everything = script.chosen_companies(None)

    assert len(everything) == 50
    assert script.chosen_companies("jpm, AAPL") == ["AAPL", "JPM"]  # in the order of the file


@pytest.mark.parametrize(("only", "named"), [("AAPL,UBER", "UBER"), (" , ", "nothing")])
def test_a_company_we_do_not_have_is_refused_at_once(
    steps: list[str], capsys: pytest.CaptureFixture[str], only: str, named: str
) -> None:
    assert script.main(["data", "--only", only]) == 1
    assert f"not in config/universe.yaml: {named}" in capsys.readouterr().err
    assert steps == []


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


# --------------------------------------------------------------------------------------
# The check of the pages
# --------------------------------------------------------------------------------------

REPORT = f'<a href="{script.BASE_PATH}filings/1/">10-Q</a>'
TABLE = "<table><tr><th>Metric</th><th>FY2026</th></tr><tr><td>Revenue<span>$ millions</span></td>"


def page(body: str = "") -> str:
    return f"<html><body>{body}<footer>{script.ADVICE}</footer></body></html>"


def company(revenue: str = "215,938", report: str = REPORT) -> str:
    return page(
        f"{TABLE}<td><a href='https://www.sec.gov/x'>{revenue}</a></td></tr></table>{report}"
    )


def data_file(**changes: Any) -> str:
    """What web/showcase/app/data/ writes for a company, as far as the check looks at it."""
    values = [{"fiscal_year": 2025}, {"fiscal_year": 2026}]
    data = {
        "company": {"ticker": "NVDA"},
        "annual": [{"metric": "revenue", "values": values}, {"metric": "cash", "values": values}],
        "quarterly": [{"metric": "revenue", "values": values}],
        "reports": [{"accession_no": "1"}],
    }
    return json.dumps(data | changes)


@pytest.fixture
def site(tmp_path: Path) -> Path:
    """A small site with nothing wrong: one company and its report."""
    pages = dict.fromkeys(script.SITE_PAGES, page()) | {
        "index.html": page(f'<a href="{script.BASE_PATH}companies/NVDA/#top">NVDA</a>'),
        "compare/index.html": page(f'<script src="{script.BASE_PATH}_next/a.js?v=1"></script>'),
        "companies/NVDA/index.html": company(),
        "companies/NVDA/financials/index.html": page(),
        "companies/NVDA/financials/quarterly/index.html": page(),
        "data/NVDA.json": data_file(),
        "filings/1/index.html": page(),
        "_next/a.js": "",
    }
    pages["sitemap.xml"] = sitemap(name for name in pages if name.endswith("index.html"))
    for name, content in pages.items():
        write(tmp_path / "built" / name, content)
    return tmp_path / "built"


def sitemap(names: Iterable[str]) -> str:
    """The addresses of pages, as web/showcase/app/sitemap.ts writes them."""
    start = "https://savya14.github.io/marketlens/"
    return "".join(
        f"<url><loc>{start}{name.removesuffix('index.html')}</loc></url>" for name in names
    )


def write(file: Path, content: str) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content)


def test_good_pages_have_no_problems(site: Path) -> None:
    assert script.problems_of(site, ["NVDA"]) == []


@pytest.mark.parametrize(
    ("name", "content", "problem"),
    [
        ("compare/index.html", None, "compare/index.html is missing"),
        ("companies/NVDA/index.html", None, "companies/NVDA/index.html is missing"),
        ("dashboard/index.html", None, "dashboard/index.html is missing"),
        ("companies/NVDA/financials/quarterly/index.html", None, "quarterly/index.html is missing"),
        ("data/NVDA.json", None, "data/NVDA.json is missing"),
        ("data/NVDA.json", "{", "data/NVDA.json cannot be read"),
        ("data/NVDA.json", "{}", "data/NVDA.json cannot be read"),
        ("data/NVDA.json", data_file(annual=[]), "data/NVDA.json cannot be read"),
        ("data/NVDA.json", data_file(quarterly=[]), "data/NVDA.json has no quarterly"),
        ("data/NVDA.json", data_file(reports=[]), "data/NVDA.json has no reports"),
        ("data/NVDA.json", data_file(company={"ticker": "JPM"}), "data/NVDA.json is about JPM"),
        (
            "data/NVDA.json",
            data_file(
                annual=[
                    {"metric": "revenue", "values": [{"fiscal_year": 2025}]},
                    {"metric": "cash", "values": [{"fiscal_year": 2026}]},
                ]
            ),
            "data/NVDA.json has no revenue for 2026",
        ),
        ("filings/1/index.html", "<p>text</p>", "filings/1/index.html does not say: Research"),
        # Next repeats the page in a script; a visitor does not see it there.
        ("404.html", f"<script>{script.ADVICE}</script>", "404.html does not say: Research"),
        ("_next/a.js", None, "links to /marketlens/_next/a.js, which is not there"),
        (
            "index.html",
            page(f'<video src="{script.BASE_PATH}_next/a.js" poster="/tour.jpg"></video>'),
            "index.html links to /tour.jpg, which is not there",
        ),
        # The app's own address, without the folder that GitHub Pages puts in front.
        ("404.html", page('<a href="/compare">x</a>'), "links to /compare, which is not there"),
        ("companies/NVDA/index.html", company(revenue="—"), "NVDA has no revenue for its newest"),
        ("companies/NVDA/index.html", page(REPORT), "NVDA has no revenue for its newest"),
        ("companies/NVDA/index.html", company(report=""), "NVDA has no report"),
        ("sitemap.xml", None, "sitemap.xml is missing"),
        ("sitemap.xml", sitemap(["index.html"]), "sitemap.xml lacks https://savya14.github.io/"),
        (
            "sitemap.xml",
            sitemap(["companies/XOM/index.html"]),
            "sitemap.xml names https://savya14.github.io/marketlens/companies/XOM/, which is not",
        ),
    ],
)
def test_everything_that_is_wrong_is_named(
    site: Path, name: str, content: str | None, problem: str
) -> None:
    if content is None:
        (site / name).unlink()
    else:
        (site / name).write_text(content)

    assert any(problem in line for line in script.problems_of(site, ["NVDA"]))


# --------------------------------------------------------------------------------------
# Building them
# --------------------------------------------------------------------------------------


def test_the_build_is_never_told_the_address(monkeypatch: pytest.MonkeyPatch) -> None:
    """It runs the code of several hundred npm packages."""
    monkeypatch.setenv("SEC_USER_AGENT", "MarketLens somebody.private@example.test")
    monkeypatch.setenv("SEC_CONTACT_EMAIL", "somebody.private@example.test")
    monkeypatch.setenv("GITHUB_TOKEN", "a-token")
    told: dict[str, str] = {}

    def run(command: list[str], *, env: dict[str, str], **_: Any) -> Any:
        told.update(env)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(script.subprocess, "run", run)

    about = {"release": "v1", "refreshed": "2026-12-24", "not_refreshed": ["JPM", "V"]}
    script.build("http://127.0.0.1:1", about)

    assert told["SHOWCASE_RELEASE"] == "v1"
    assert told["SHOWCASE_REFRESHED"] == "2026-12-24"
    assert told["SHOWCASE_NOT_REFRESHED"] == "JPM,V"
    assert "PATH" in told
    assert "private" not in str(told) and "a-token" not in str(told)


def test_an_api_that_ends_at_once_is_not_waited_for() -> None:
    with subprocess.Popen([sys.executable, "-c", "raise SystemExit(3)"]) as process:
        process.wait()
        with pytest.raises(script.Stopped, match="the API ended with exit code 3"):
            script.wait_for_api(process, "http://127.0.0.1:1")


@pytest.fixture
def second_half(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, site: Path) -> Path:
    """Everything around `make_pages` replaced: `site` is what a build would make. Returns the
    folder of the finished site, which still has a page of the day before."""
    work = tmp_path / "work"
    about = {"release": "v1", "refreshed": "2026-12-24", "not_refreshed": [], "companies": ["NVDA"]}
    write(work / script.STATE, json.dumps(about))
    write(work / "marketlens" / "yesterday.html", "yesterday")
    monkeypatch.setattr(script, "WORK", work)
    monkeypatch.setattr(script, "SITE", work / "marketlens")
    monkeypatch.setattr(script, "BUILT", site)

    monkeypatch.setattr(script, "address", lambda _: "127.0.0.1:1")
    monkeypatch.setattr(script, "running_api", lambda *_: nullcontext("http://127.0.0.1:1"))
    monkeypatch.setattr(script, "build", lambda *_: None)
    monkeypatch.setattr(script, "remove_containers", lambda: write(work / "removed", ""))
    return work / "marketlens"


def test_good_pages_replace_those_of_the_day_before(second_half: Path) -> None:
    script.make_pages()

    assert (second_half / "companies" / "NVDA" / "index.html").is_file()
    assert not (second_half / "yesterday.html").exists()
    assert state(second_half)["refreshed"] == "2026-12-24"  # what the second start of a day reads
    assert (second_half.parent / "removed").exists()


@pytest.mark.parametrize("failing", ["build", "check"])
def test_a_failure_keeps_the_pages_of_the_day_before(
    second_half: Path,
    site: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failing: str,
) -> None:
    def fail(*_: Any) -> None:
        raise script.Stopped("the pages could not be built")

    if failing == "build":
        monkeypatch.setattr(script, "build", fail)
    else:
        (site / "404.html").unlink()

    assert script.main(["pages"]) == 1
    assert "STOPPED" in capsys.readouterr().err
    assert [file.name for file in second_half.iterdir()] == ["yesterday.html"]
    assert (second_half.parent / "removed").exists()
    # Its containers are gone, so the data cannot be used a second time.
    assert not (second_half.parent / script.STATE).exists()


def test_pages_without_data_are_refused(
    second_half: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (second_half.parent / script.STATE).unlink()

    assert script.main(["pages"]) == 1
    assert "there is no data to build from" in capsys.readouterr().err

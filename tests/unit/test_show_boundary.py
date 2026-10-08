"""scripts/show_boundary.py: the rendering and the command line, on small texts and on fixtures."""

import importlib.util
from types import ModuleType

import pytest

from tests.helpers import ROOT, FilingDocuments, ItemLabels, locate_label

SCRIPT = ROOT / "scripts" / "show_boundary.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("show_boundary", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


show = load_script()
TEXT = "".join(str(i % 10) for i in range(1_000))


def test_the_boundary_is_marked_with_the_width_either_side() -> None:
    shown = show.render_boundary(TEXT, 500, 300)

    before, after = shown.split(show.MARK)
    assert before == TEXT[200:500]
    assert after == TEXT[500:800]


def test_near_the_start_of_the_text_the_before_side_is_shorter() -> None:
    before, after = show.render_boundary(TEXT, 40, 300).split(show.MARK)

    assert before == TEXT[:40]
    assert len(after) == 300


def test_near_the_end_of_the_text_the_after_side_is_shorter() -> None:
    before, after = show.render_boundary(TEXT, 990, 300).split(show.MARK)

    assert len(before) == 300
    assert after == TEXT[990:]


def test_a_boundary_at_the_very_end_has_nothing_after_it() -> None:
    assert show.render_boundary(TEXT, len(TEXT), 5) == TEXT[-5:] + show.MARK


def test_describe_reports_the_offsets_the_labels_locate(filing_documents: FilingDocuments) -> None:
    doc_id, code = "pm-10k-2019-02-07", "1A"
    label = ItemLabels().documents[doc_id]["items"][code]
    text = filing_documents.text(doc_id)
    start, end = locate_label(text, label) or (-1, -1)

    report = show.describe(doc_id, code, label, text, 50)

    assert f"START at offset {start}\n" in report
    assert f"END at offset {end}\n" in report
    assert text[start : start + 50] in report
    assert text[end - 50 : end] + show.MARK in report


def test_describe_names_the_label_and_prints_the_deltas() -> None:
    text = "Item 2. A body one. Item 3. B tail page 4. Item 3. B"
    label = {
        "via": "heading",
        "chars": 18,
        "start": "Item 2. A",
        "end": "Item 3. B",
        "end_delta": -2,
    }

    report = show.describe("x", "2", label, text, 5)

    assert report.startswith("x  Item 2  via heading  labelled 18 characters")
    assert "end anchor at 20, end_delta -2" in report
    assert "start_delta" not in report
    assert "START at offset 0\n<<HERE>>Item " in report
    assert "END at offset 18\n" in report


def test_describe_gives_none_when_the_anchors_are_not_in_the_text() -> None:
    label = {"via": "heading", "chars": 100, "start": "not there", "end": "nor this"}

    assert show.describe("x", "1A", label, "some other text", 50) is None


def test_the_command_prints_both_boundaries(capsys: pytest.CaptureFixture[str]) -> None:
    assert show.main(["ms-10q-2019-05-03", "i.2", "--width", "40"]) == 0

    out = capsys.readouterr().out
    assert "ms-10q-2019-05-03  Item I.2" in out
    assert out.count(show.MARK) == 2
    assert "START at offset 8692" in out


@pytest.mark.parametrize(
    ("args", "code"),
    [
        (["no-such-fixture", "1A"], 2),
        (["pm-10k-2019-02-07", "I.2"], 2),  # a 10-K has no I.2
        (["rtx-10k-2019-02-07", "7"], 1),  # by_reference: no boundary
        (["ge-10k-2019-02-26", "1"], 1),  # not_labelled: no boundary
    ],
)
def test_the_command_refuses_what_it_cannot_show(
    args: list[str], code: int, capsys: pytest.CaptureFixture[str]
) -> None:
    assert show.main(args) == code

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err

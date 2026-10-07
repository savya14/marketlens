"""The text space of the Item parser: decode_document, visible_text, its block starts, squash."""

# The test data contains typographic quotes, dashes and no-break spaces on purpose.
# ruff: noqa: RUF001

import pytest

from marketlens.ingestion.parsers.text import (
    Layout,
    Look,
    decode_document,
    squash,
    visible_layout,
    visible_text,
    visible_text_and_blocks,
)


def text_of(html: str) -> str:
    return visible_text(html.encode("utf-8"))


# --------------------------------------------------------------------------------------
# decode_document
# --------------------------------------------------------------------------------------


def test_utf8_is_decoded_as_utf8() -> None:
    assert decode_document("café — “quoted”".encode()) == "café — “quoted”"


def test_bytes_that_are_not_utf8_fall_back_to_windows_1252() -> None:
    assert decode_document(b"it\x92s \x96 \xe9") == "it’s – é"


def test_bytes_that_are_neither_decode_with_replacement_characters() -> None:
    assert decode_document(b"a\x81b") == "a�b"  # 0x81 is undefined in windows-1252


# --------------------------------------------------------------------------------------
# visible_text: what separates words
# --------------------------------------------------------------------------------------


def test_inline_tags_do_not_separate_words() -> None:
    assert (
        text_of("<p><b>Item</b><i>1A</i>. Risk <span>Fac</span>tors</p>") == "Item1A. Risk Factors"
    )


@pytest.mark.parametrize(
    "html",
    [
        "<p>one</p><p>two</p>",
        "<div>one</div><div>two</div>",
        "one<br>two",
        "one<br/>two",
        "<table><tr><td>one</td><td>two</td></tr></table>",
        "<table><tr><th>one</th><th>two</th></tr></table>",
        "<ul><li>one</li><li>two</li></ul>",
        "<h2>one</h2>two",
        "one<hr>two",
    ],
)
def test_blocks_cells_and_breaks_separate_words(html: str) -> None:
    assert text_of(html) == "one two"


def test_whitespace_runs_and_no_break_spaces_become_one_space() -> None:
    assert text_of("<p>  Item&nbsp;1A.\n\t Risk  Factors  </p>") == "Item 1A. Risk Factors"


def test_the_result_has_no_leading_or_trailing_space() -> None:
    assert text_of("<p> </p><p>text</p><p> </p>") == "text"


def test_character_references_are_decoded() -> None:
    assert text_of("<p>R&amp;D &#8212; 5&nbsp;&lt; 6</p>") == "R&D — 5 < 6"


@pytest.mark.parametrize("html", ["", "<html></html>", "<p></p>", "   \n  "])
def test_a_document_without_text_gives_an_empty_string(html: str) -> None:
    assert text_of(html) == ""


def test_text_without_markup_is_returned_as_it_is() -> None:
    assert text_of("plain text, no markup") == "plain text, no markup"


def test_tables_are_plain_cell_text_in_row_order() -> None:
    html = "<table><tr><td>Revenue</td><td>100</td></tr><tr><td>Costs</td><td>60</td></tr></table>"

    assert text_of(html) == "Revenue 100 Costs 60"


# --------------------------------------------------------------------------------------
# visible_text: what is hidden
# --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "html",
    [
        "<head><title>Form 10-K</title></head><body>shown</body>",
        "<script>var hidden = 1;</script>shown",
        "<style>p { color: red }</style>shown",
        "<ix:header><ix:hidden>hidden</ix:hidden></ix:header>shown",
        '<div style="display:none">hidden</div>shown',
        '<div style="DISPLAY: NONE;">hidden</div>shown',
        '<div style="display:none"><p>hidden <b>deeper</b></p></div>shown',
    ],
)
def test_hidden_content_is_dropped(html: str) -> None:
    assert text_of(html) == "shown"


def test_an_element_that_is_not_hidden_keeps_its_text() -> None:
    assert text_of('<div style="color:red; display:block">shown</div>') == "shown"


def test_text_after_a_hidden_element_is_shown_again() -> None:
    assert text_of('before<div style="display:none">x</div>after') == "before after"


def test_a_hidden_element_closed_by_its_parent_does_not_hide_what_follows() -> None:
    # The <p> is never closed, so the hidden <div> is closed by its own end tag around it.
    assert text_of('<div style="display:none"><p>hidden</div>after') == "after"


def test_a_stray_end_tag_is_ignored() -> None:
    assert text_of("one</span></div>two") == "one two"


def test_unclosed_inline_tags_do_not_hide_anything() -> None:
    assert text_of("<font>one<font>two</font>three") == "onetwothree"


# --------------------------------------------------------------------------------------
# visible_text_and_blocks: where blocks start
# --------------------------------------------------------------------------------------


def blocks_of(html: str) -> tuple[str, list[str]]:
    """The text, and the text from each block start to the next one, stripped."""
    text, starts = visible_text_and_blocks(html.encode("utf-8"))
    ends = [*starts[1:], len(text)]
    return text, [text[start:end].strip() for start, end in zip(starts, ends, strict=True)]


def test_paragraphs_and_cells_each_start_a_block() -> None:
    html = "<p>Item 1A.</p><table><tr><td>Risk</td><td>Factors</td></tr></table><p>Body text</p>"

    assert blocks_of(html) == (
        "Item 1A. Risk Factors Body text",
        ["Item 1A.", "Risk", "Factors", "Body text"],
    )


def test_inline_tags_and_whitespace_do_not_start_a_block() -> None:
    _, blocks = blocks_of("<p>see <b>Item</b> 1A.\n Risk Factors</p><p>Next</p>")

    assert blocks == ["see Item 1A. Risk Factors", "Next"]


def test_nested_and_empty_blocks_start_one_block_at_the_next_word() -> None:
    _, blocks = blocks_of("<div><div><p></p><p>  one</p></div></div><div></div>two")

    assert blocks == ["one", "two"]


def test_text_before_any_block_tag_starts_a_block() -> None:
    assert visible_text_and_blocks(b"plain text") == ("plain text", (0,))
    assert visible_text_and_blocks(b"") == ("", ())


def test_the_text_is_exactly_visible_text() -> None:
    html = "<html><head><title>T</title></head><body><p>a <b>b</b>c</p>\n<td> d </td></body></html>"

    assert visible_text_and_blocks(html.encode())[0] == text_of(html) == "a bc d"


# --------------------------------------------------------------------------------------
# visible_layout: looks and pages
# --------------------------------------------------------------------------------------


def layout_of(html: str) -> Layout:
    return visible_layout(html.encode("utf-8"))


def look_at(html: str, words: str) -> Look | None:
    layout = layout_of(html)
    return layout.looks.get(layout.text.index(words))


def test_the_layout_text_and_blocks_are_visible_text_and_its_blocks() -> None:
    html = '<p style="font-size:12pt">A <b>b</b></p><hr style="page-break-after:always"/><p>c</p>'
    layout = layout_of(html)

    assert (layout.text, layout.block_starts) == visible_text_and_blocks(html.encode())
    assert layout.text == text_of(html)


def test_a_look_has_the_font_size_in_points() -> None:
    assert look_at('<p style="font-size:12pt">Big</p>', "Big") == Look(12.0, False, False)
    assert look_at('<p style="font-size: 16px">Px</p>', "Px") == Look(12.0, False, False)
    assert look_at('<p style="font-size:1.2em">Em</p>', "Em") == Look(None, False, False)


def test_bold_comes_from_bold_tags_and_font_weight() -> None:
    assert look_at("<p><b>Strong words</b></p>", "Strong") == Look(None, True, False)
    assert look_at("<h2>Heading</h2>", "Heading") == Look(None, True, False)
    assert look_at('<p style="font-weight:700">Heavy</p>', "Heavy") == Look(None, True, False)
    assert look_at('<b><span style="font-weight:normal">Plain</span></b>', "Plain") == Look(
        None, False, False
    )


def test_a_style_is_inherited_until_its_tag_closes() -> None:
    html = '<div style="font-size:9pt;font-weight:bold"><p><span>Inner</span></p></div><p>After</p>'

    assert look_at(html, "Inner") == Look(9.0, True, False)
    assert look_at(html, "After") == Look(None, False, False)


def test_caps_means_the_first_letters_are_capitals() -> None:
    assert look_at("<p>RISK FACTORS</p>", "RISK") == Look(None, False, True)
    assert look_at("<p>MANAGEMENT’S DISCUSSION and more</p>", "MANAGEMENT") == Look(
        None, False, True
    )
    assert look_at("<p>Risk Factors</p>", "Risk") == Look(None, False, False)
    assert look_at("<p>2023 2022</p>", "2023") == Look(None, False, False)  # no letters


def test_a_page_starts_at_the_first_block_after_a_page_break() -> None:
    html = (
        "<p>one</p><p>1</p>"
        '<hr style="page-break-after: always"/>'
        '<div></div><p>two</p><p style="page-break-before:always"></p><p>three</p>'
    )
    layout = layout_of(html)

    assert layout.page_starts == (layout.text.index("two"), layout.text.index("three"))


def test_a_page_break_before_any_text_does_not_start_a_page() -> None:
    layout = layout_of('<p style="page-break-before:always">first</p><p>second</p>')

    assert layout.page_starts == ()


# --------------------------------------------------------------------------------------
# squash
# --------------------------------------------------------------------------------------


def test_squash_keeps_lower_case_letters_and_digits_only() -> None:
    assert squash("Item 1A. Risk Factors — “None”, 2024!") == "item1ariskfactorsnone2024"


def test_squash_makes_quote_style_irrelevant() -> None:
    assert squash("Management’s") == squash("Management's") == "managements"


def test_squash_of_text_with_no_letters_or_digits_is_empty() -> None:
    assert squash(" |-| — ") == ""

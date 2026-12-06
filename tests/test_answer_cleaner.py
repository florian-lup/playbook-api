from app.services.answer_cleaner import AnswerCleaner


def _clean(chunks: list[str]) -> str:
    cleaner = AnswerCleaner()
    parts = [cleaner.push(chunk) for chunk in chunks]
    parts.append(cleaner.finish())
    return "".join(parts)


def test_citation_marker_is_removed() -> None:
    assert _clean(["She is weak to fire [1] and frost [2]."]) == (
        "She is weak to fire and frost."
    )


def test_citation_split_across_chunks_is_removed() -> None:
    assert _clean(["She is weak to fire [", "1]."]) == "She is weak to fire."


def test_typed_citation_is_removed() -> None:
    assert _clean(
        ["Searing Gorge starts around 43. [web:1][web:4] Zul'Farrak [web:8]."]
    ) == ("Searing Gorge starts around 43. Zul'Farrak.")


def test_typed_citation_split_across_chunks_is_removed() -> None:
    assert _clean(["Fire [web:", "1][file:2]."]) == "Fire."


def test_citation_range_and_fullwidth_marker_are_removed() -> None:
    assert _clean(["Paris [1-2] and 【web:3】."]) == "Paris and."


def test_typed_markdown_link_is_dropped() -> None:
    assert _clean(["Fire [web:1](https://example.com/a) still works."]) == (
        "Fire still works."
    )


def test_keybind_brackets_stay() -> None:
    assert _clean(["Press [F] to interact."]) == "Press [F] to interact."


def test_keybind_split_across_chunks_stays() -> None:
    assert _clean(["Press [F]", " to interact."]) == "Press [F] to interact."


def test_bare_url_is_removed() -> None:
    assert _clean(["See https://example.com/boss for the fight."]) == (
        "See for the fight."
    )


def test_url_split_across_chunks_is_removed() -> None:
    assert _clean(["See https://exam", "ple.com/boss now."]) == "See now."


def test_markdown_link_keeps_the_label() -> None:
    assert _clean(["Read the [wiki](https://example.com/a) page."]) == (
        "Read the wiki page."
    )


def test_numeric_markdown_link_is_dropped() -> None:
    assert _clean(["Fire [1](https://example.com/a) still works."]) == (
        "Fire still works."
    )


def test_word_ending_in_h_is_sent_whole() -> None:
    cleaner = AnswerCleaner()
    assert cleaner.push("Restore health.") == "Restore health."


def test_partial_url_scheme_is_held_until_it_resolves() -> None:
    cleaner = AnswerCleaner()
    assert cleaner.push("See http") == "See"
    assert cleaner.push("s://example.com/a now.") == " now."
    assert cleaner.finish() == ""


def test_image_is_removed() -> None:
    assert _clean(["Map:\n![map](https://example.com/m.png)\nGo left."]) == (
        "Map:\n\nGo left."
    )

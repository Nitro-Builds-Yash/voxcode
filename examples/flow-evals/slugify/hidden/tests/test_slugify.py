from textkit.strings import slugify, title_case


def test_basic():
    assert slugify("Hello, World!") == "hello-world"


def test_collapses_runs_and_strips_edges():
    assert slugify("  spaces   everywhere ") == "spaces-everywhere"
    assert slugify("---a---") == "a"


def test_symbols_become_one_hyphen():
    assert slugify("C++ & Rust") == "c-rust"


def test_empty_and_symbols_only():
    assert slugify("") == ""
    assert slugify("!!!") == ""


def test_digits_are_kept():
    assert slugify("Top 10 Tips") == "top-10-tips"


def test_existing_behaviour_untouched():
    assert title_case("a b") == "A B"

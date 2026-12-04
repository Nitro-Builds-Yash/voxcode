from textkit.strings import title_case


def test_title_case():
    assert title_case("hello wide world") == "Hello Wide World"

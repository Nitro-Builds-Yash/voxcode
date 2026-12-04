from pager.paginate import page_count, paginate


def test_page_count_exact_multiple():
    assert page_count(10, 5) == 2


def test_paginate_empty():
    assert paginate([], 1, 5) == []

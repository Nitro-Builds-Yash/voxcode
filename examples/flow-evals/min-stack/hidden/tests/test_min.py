import pytest

from stacks.stack import Stack


def test_min_tracks_pushes_and_pops():
    s = Stack()
    for x in (3, 1, 2):
        s.push(x)
    assert s.min() == 1
    s.pop()
    assert s.min() == 1
    s.pop()
    assert s.min() == 3


def test_duplicates_of_the_minimum():
    s = Stack()
    s.push(1)
    s.push(1)
    s.pop()
    assert s.min() == 1


def test_min_on_empty_raises():
    with pytest.raises(IndexError):
        Stack().min()


def test_min_after_emptying_and_refilling():
    s = Stack()
    s.push(5)
    s.pop()
    s.push(9)
    assert s.min() == 9


def test_existing_behaviour_untouched():
    s = Stack()
    s.push(4)
    assert s.peek() == 4 and len(s) == 1

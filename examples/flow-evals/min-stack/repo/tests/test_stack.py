import pytest

from stacks.stack import Stack


def test_push_pop_peek():
    s = Stack()
    s.push(1)
    s.push(2)
    assert s.peek() == 2 and s.pop() == 2 and len(s) == 1


def test_pop_empty():
    with pytest.raises(IndexError):
        Stack().pop()

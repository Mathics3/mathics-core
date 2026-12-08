# -*- coding: utf-8 -*-
"""
Unit tests for mathics.completion.
"""

from mathics.completion import (
    complete,
    get_completion_candidates,
    inspect_symbol,
    is_input_complete,
)
from mathics.session import MathicsSession

_SESSION = MathicsSession(add_builtin=True)
_DEFS = _SESSION.definitions


def test_symbol_and_named_character_completion():
    matches, start, end = complete(_DEFS, "Plot[Sin[x]] + Integrat", 23)
    assert (start, end) == (15, 23)
    assert "Integrate" in matches
    assert "Integrate" in get_completion_candidates(_DEFS, "Integrat")

    char_matches, start, end = complete(_DEFS, "x + \\[Al", 8)
    assert (start, end) == (4, 8)
    assert "\\[Alpha]" in char_matches

    empty_matches, start, end = complete(_DEFS, "Sin[x] + ", 9)
    assert empty_matches == []
    assert (start, end) == (9, 9)


def test_user_symbol_completion_and_inspection():
    _SESSION.evaluate('myCustomFunc[x_] := x^2; myCustomFunc::usage = "squares x";')
    matches, _, _ = complete(_DEFS, "myCustom", 8)
    assert "myCustomFunc" in matches

    doc = inspect_symbol(_DEFS, "myCustomFunc", 12, is_long_form=False)
    assert doc == "squares x"


def test_enclosing_function_inspection():
    code = "Integrate[Sin[x], "
    doc = inspect_symbol(_DEFS, code, len(code))
    assert doc is not None
    assert "Integrate[" in doc

    # Brackets inside strings or comments must not fool the tokeniser
    code_with_str = 'Plot["Fake[", (* AnotherFake[ *) '
    doc_str = inspect_symbol(_DEFS, code_with_str, len(code_with_str))
    assert doc_str is not None
    assert "Plot[" in doc_str


def test_is_input_complete():
    assert is_input_complete("Integrate[\n  Sin[x],") == "incomplete"
    assert is_input_complete("Integrate[\n  Sin[x],\n  {x, 0, Pi}\n]") == "complete"
    assert is_input_complete("1 + * 2") == "invalid"
    assert is_input_complete("a = (\n  1 + 2") == "incomplete"
    assert is_input_complete('s = "hello\nworld"') == "complete"

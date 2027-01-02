# -*- coding: utf-8 -*-
"""
Tests for the shortcuts used when applying a rule: BasePattern.may_match()
(rejection by the shape of the expression) and simple_match() (matching of
patterns made of single blanks and symbols without the general algorithm).
They must give the same results as the general matching algorithm.
"""

from test.helper import check_evaluation

import pytest


@pytest.mark.parametrize(
    ("str_expr", "str_expected", "msg"),
    [
        ("ClearAll[sm]; sm[x_, y_] := {x, y}; sm[1, 2]", "{1, 2}", "two blanks"),
        ("sm[1]", "sm[1]", "fewer arguments"),
        ("sm[1, 2, 3]", "sm[1, 2, 3]", "more arguments"),
        (
            "ClearAll[sm]; sm[x_, x_] := x; {sm[a, a], sm[a, b]}",
            "{a, sm[a, b]}",
            "repeated",
        ),
        (
            "ClearAll[sm]; sm[x_, x_] := x; {sm[f[1], f[1]], sm[1, 1.]}",
            "{f[1], sm[1, 1.]}",
            "repeated variable compared with SameQ",
        ),
        (
            "ClearAll[sm]; sm[_Integer, y_] := y; {sm[1, a], sm[1., a], sm[x, a]}",
            "{a, sm[1., a], sm[x, a]}",
            "blank with head",
        ),
        (
            "ClearAll[sm]; sm[a, y_] := y; {sm[a, 1], sm[b, 1]}",
            "{1, sm[b, 1]}",
            "symbol as a literal element",
        ),
        (
            "ClearAll[sm]; sm[x_Symbol, 0] := x; {sm[a, 0], sm[a, 1], sm[1, 0]}",
            "{a, sm[a, 1], sm[1, 0]}",
            "named blank with head and an integer",
        ),
        (
            "ClearAll[sm]; sm[x_] := {x}; sm[Sequence[]]",
            "sm[]",
            "empty sequence is not an argument",
        ),
        (
            "ClearAll[sm]; sm[x_] := {x}; sm[Unevaluated[1 + 1]]",
            "{2}",
            "Unevaluated argument",
        ),
        (
            "ClearAll[sm]; sm[x_?NumberQ] := {x}; {sm[1], sm[a]}",
            "{{1}, sm[a]}",
            "pattern test goes to the general algorithm",
        ),
        (
            "ClearAll[sm]; sm[x_, y___] := {x, y}; {sm[1], sm[1, 2, 3]}",
            "{{1}, {1, 2, 3}}",
            "sequence pattern goes to the general algorithm",
        ),
        (
            "ClearAll[sm]; sm[f[x_], y_] := {x, y}; {sm[f[1], 2], sm[g[1], 2], sm[f[1, 2], 2]}",
            "{{1, 2}, sm[g[1], 2], sm[f[1, 2], 2]}",
            "nested pattern: heads and lengths compared",
        ),
        (
            "ClearAll[sm]; sm[f[x_], y_] := {x, y}; sm[h[f[1], 2]]",
            "sm[h[f[1], 2]]",
            "different head",
        ),
        (
            "ClearAll[sm]; sm[x_, y_] := x /; x > y; {sm[3, 1], sm[1, 3]}",
            "{3, sm[1, 3]}",
            "condition in the rule",
        ),
        (
            "ClearAll[sm]; sm[x_][y_] := {x, y}; {sm[1][2], sm[1]}",
            "{{1, 2}, sm[1]}",
            "SubValues",
        ),
        (
            "ClearAll[sm]; sm[<|a -> 1|>] := yes; sm[<|a -> 1|>]",
            "yes",
            "association as an argument",
        ),
        (
            "ClearAll[sm]; sm[x_Association] := Keys[x]; sm[<|a -> 1|>]",
            "{a}",
            "blank with head Association",
        ),
        (
            "ClearAll[sm]; sm[x_, y_] := {x, y}; ReplaceAll[sm[1, 2], sm[a_, b_] :> {b, a}]",
            "{2, 1}",
            "ReplaceAll with a rule with a simple pattern",
        ),
        (
            "ClearAll[sm]; Cases[{f[1, 2], f[1], g[1, 2], f[3, 4]}, f[a_, b_] :> a + b]",
            "{3, 7}",
            "Cases with a simple pattern",
        ),
        (
            "ClearAll[sm]; sm[x___] := {x}; {sm[], sm[1], sm[1, 2]}",
            "{{}, {1}, {1, 2}}",
            "sequence blank null with a user head",
        ),
        (
            "ClearAll[sm]; sm[x__] := {x}; {sm[], sm[1], sm[1, 2]}",
            "{sm[], {1}, {1, 2}}",
            "sequence blank with a user head",
        ),
        (
            "ClearAll[sm]; SetAttributes[sm, Orderless]; sm[x___] := {x}; {sm[b, a], sm[c, b, a]}",
            "{{a, b}, {a, b, c}}",
            "Orderless head",
        ),
        (
            "ClearAll[sm]; SetAttributes[sm, Flat]; sm[x___] := {x}; {sm[a, sm[b, c]], sm[]}",
            "{{a, {b, c}}, {}}",
            "Flat head",
        ),
        (
            "ClearAll[sm]; sm[x___Integer] := {x}; {sm[1, 2], sm[1, a]}",
            "{{1, 2}, sm[1, a]}",
            "sequence with a head is left to the general algorithm",
        ),
        (
            "ClearAll[sm]; sm[x___] := Length[{x}]; Table[sm @@ Range[i], {i, 0, 3}]",
            "{0, 1, 2, 3}",
            "number of arguments",
        ),
    ],
)
def test_simple_match(str_expr, str_expected, msg):
    check_evaluation(str_expr, str_expected, failure_message=msg)


@pytest.mark.parametrize(
    ("str_expr", "str_expected", "msg"),
    [
        ("a b c d e", "a b c d e", "Times with no change"),
        ("Times[]", "1", "empty Times"),
        ("Plus[a]", "a", "Plus with a single argument"),
        (
            "{x^2, x^(-5/6), x^(1/2), a^0, a^1}",
            "{x^2, 1/x^(5/6), Sqrt[x], 1, a}",
            "Power",
        ),
        (
            "{(a + b x)^(-1/2), (a + b x)^2, (2 + x)^(1/3), (2 x + 2)^3}",
            "{1/Sqrt[a + b x], (a + b x)^2, (2 + x)^(1/3), (2 + 2 x)^3}",
            "Power of a sum",
        ),
        (
            "{x^m, x^n, (a + b x)^m, (a + b x)^(-1), (a + b x)^(-2), (a b)^(-1), (a b)^m}",
            "{x^m, x^n, (a + b x)^m, 1/(a + b x), 1/(a + b x)^2, 1/(a b), (a b)^m}",
            "Power with a symbolic exponent or an integer exponent of a sum",
        ),
        (
            "{(x^2)^(1/2), (a b)^2, (-8)^(1/3), 2^(1/2) Sqrt[2]}",
            "{Sqrt[x^2], a^2 b^2, 2 (-1)^(1/3), 2}",
            "Power evaluates",
        ),
    ],
)
def test_sequence_blank_and_power_shortcuts(str_expr, str_expected, msg):
    check_evaluation(str_expr, str_expected, failure_message=msg)


@pytest.mark.parametrize(
    ("str_expr", "str_expected", "msg"),
    [
        (
            "ClearAll[sm, g]; SetAttributes[sm, Flat]; "
            "sm[x__] := g[x] /; Length[{x}] == 2; sm[a, b, c]",
            "g[g[a, b], c]",
            "Flat: if the condition fails, the other matches are tried",
        ),
        (
            "ClearAll[sm, g]; SetAttributes[sm, Flat]; "
            "sm[x__] := With[{n = Length[{x}]}, g[x] /; n == 2]; sm[a, b, c]",
            "g[g[a, b], c]",
            "Flat: the same with the condition inside With",
        ),
        (
            "ClearAll[sm, g]; SetAttributes[sm, Orderless]; "
            "sm[x__] := g[x] /; {x}[[1]] === b; sm[a, b]",
            "sm[a, b]",
            "Orderless: the other orders are not tried, as in WMA",
        ),
        ("ClearAll[sm, g]", "Null", "clean up"),
    ],
)
def test_condition_fails_in_first_match(str_expr, str_expected, msg):
    check_evaluation(str_expr, str_expected, failure_message=msg)

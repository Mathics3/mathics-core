# -*- coding: utf-8 -*-
"""
Rules whose right-hand side has a condition inside a scoping construct, or
after other statements: the condition decides whether the rule applies. The
expected results are those of WMA.
"""

from test.helper import check_evaluation, session

import pytest


@pytest.mark.parametrize(
    ("str_expr", "str_expected"),
    [
        ("f[x_] := With[{a = x}, 1 /; a > 0]; {f[-1], f[1]}", "{f[-1], 1}"),
        ("f[x_] := Module[{a = x}, a + 1 /; a > 0]; {f[-1], f[1]}", "{f[-1], 2}"),
        ("f[x_] := Block[{a = x}, a + 1 /; a > 0]; {f[-1], f[1]}", "{f[-1], 2}"),
        # The next rule is tried.
        (
            "f[x_] := With[{a = x}, Module[{b = a}, b /; b > 0]]; f[x_] := other;"
            "{f[-1], f[1]}",
            "{other, 1}",
        ),
        # Several conditions.
        (
            "f[x_] := With[{a = x}, With[{b = a + 1}, b /; b > 5] /; a > 0];"
            "{f[-1], f[1], f[7]}",
            "{f[-1], f[1], 8}",
        ),
        (
            "f[x_] := With[{a = x}, 1 /; a > 0] /; x < 5; {f[-1], f[1], f[6]}",
            "{f[-1], 1, f[6]}",
        ),
        # A test that is neither True nor False.
        ("f[x_] := With[{a = x}, 1 /; q[a]]; f[2]", "f[2]"),
        # Local variables are set once for each application.
        (
            "n = 0; f[x_] := Module[{a = (n++; x)}, a /; a > 0]; {f[-1], f[1], n}",
            "{f[-1], 1, 2}",
        ),
        # Statements before the value.
        (
            "f[x_] := Module[{a = x}, a = a + 1; a /; a > 1]; {f[1], f[-1]}",
            "{2, f[-1]}",
        ),
        ("f[x_] := (n = x; 1 /; n > 0); {f[-1], f[1]}", "{f[-1], 1}"),
        ("f[x_] := Module[{b}, b /; (b = x; b > 0)]; {f[1], f[-1]}", "{1, f[-1]}"),
        (
            "f[x_] := Module[{a = x}, p[a]; a /; a > 0]; f[x_] := zz;"
            "{f[1], f[-1], Length[DownValues[f]]}",
            "{1, zz, 2}",
        ),
        # Conditions elsewhere do not count.
        ("f[x_] := With[{a = x}, {1 /; a > 0}]; f[1]", "{1 /; 1 > 0}"),
        # Options.
        (
            "Options[f] = {k -> 1};"
            "f[x_, OptionsPattern[]] := "
            "With[{a = OptionValue[k]}, {a, x, OptionValue[k]} /; a > 0];"
            "{f[1], f[1, k -> 2], f[1, k -> -1]}",
            "{{1, 1, 1}, {2, 1, 2}, f[1, k -> -1]}",
        ),
        (
            "f /: h[f[x_]] := With[{a = x}, a /; a > 0]; {h[f[1]], h[f[-1]]}",
            "{1, h[f[-1]]}",
        ),
        # Replacements: the value is not evaluated, except in a Block.
        ("{1, -1} /. x_Integer :> With[{a = x}, p /; a > 0]", "{p, -1}"),
        ("Hold[x] /. x :> With[{a = 1 + 1}, a + 1 /; True]", "Hold[2 + 1]"),
        ("Hold[x] /. x :> Block[{a = 1 + 1}, a + 1 /; True]", "Hold[3]"),
        ("Hold[x] /. x :> With[{a = 1 + 1}, a + 1]", "Hold[With[{a = 1 + 1}, a + 1]]"),
        (
            "ReplaceList[{1, 2, 3}, {a___, b___} :> With[{n = Length[{a}]}, n /; n > 1]]",
            "{2, 3}",
        ),
        ("Cases[{1, -1, 2}, x_ :> x^2 /; x > 0]", "{1, 4}"),
        ("Cases[{1, -1, 2}, x_ :> With[{a = x}, a^2 /; a > 0]]", "{1, 4}"),
        # A repeated variable makes a rule more specific.
        ("f[x_, y_] := 1; f[x_, x_] := 2; {f[1, 1], f[1, 2]}", "{2, 1}"),
        (
            "f[x_, y_, z_] := 1; f[x_, x_, z_] := 2; f[x_, x_, x_] := 3;"
            "{f[1, 1, 1], f[1, 1, 2], f[1, 2, 3]}",
            "{3, 2, 1}",
        ),
        ("f[x_, y_Integer] := 1; f[x_, x_] := 2; f[1, 1]", "1"),
        # Indeterminate in a sum.
        (
            "{a + Indeterminate, 1 + Indeterminate, a + f[Indeterminate]}",
            "{Indeterminate, Indeterminate, a + f[Indeterminate]}",
        ),
    ],
)
def test_conditional_rhs(str_expr, str_expected):
    session.evaluate("ClearAll[f, h, n, a, b, k, p, q, x, zz, other]")
    check_evaluation(str_expr, str_expected)
    session.evaluate("ClearAll[f, h, n]")


def test_module_variables_are_released():
    """The variables of the Module do not stay in the session."""
    session.evaluate("ClearAll[f]; f[x_] := Module[{loc = x}, loc /; loc > 0]")
    session.evaluate("{f[1], f[-1]}")
    names = [n for n in session.definitions.user if n.startswith("Global`loc$")]
    assert names == []
    session.evaluate("ClearAll[f]")

# -*- coding: utf-8 -*-
"""
Tests for mathics.core.pattern.specificity and for the order of the rules
of a definition.
"""

import itertools
import random

import pytest

from mathics.core.definitions import OverlapGroups, insert_rule_by_specificity
from mathics.core.pattern.base import BasePattern
from mathics.core.pattern.specificity import (
    EQUAL,
    INCOMPARABLE,
    LESS_SPECIFIC,
    MORE_SPECIFIC,
    compare_patterns,
    compatible,
    is_literal_pattern,
    overlap_key,
    signature,
)
from mathics.core.rules import RewriteRule
from mathics.session import MathicsSession

session = MathicsSession()


def expr(source):
    return session.evaluate(f"Hold[{source}]").elements[0]


def pat(source):
    return BasePattern.create(expr(source), evaluation=session.evaluation)


def rule(source, rhs="0"):
    new = RewriteRule(expr(source), expr(rhs), evaluation=session.evaluation)
    new.source = source  # to show the rules in the failures and compare them
    return new


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        # Literals.
        ("f[1]", "f[x_]", MORE_SPECIFIC),
        ("f[1]", "f[x_Integer]", MORE_SPECIFIC),
        ("f[1]", "f[x_] /; x > 0", MORE_SPECIFIC),
        ("f[1]", "f[2]", INCOMPARABLE),
        ("f[1]", "f[1]", EQUAL),
        ("a", "x_", MORE_SPECIFIC),
        ("a", "b", INCOMPARABLE),
        # Conditions.
        ("f[1] /; c", "f[1]", MORE_SPECIFIC),
        ("f[1] /; c", "f[1] /; d", INCOMPARABLE),
        ("f[1] /; c", "f[1] /; c", EQUAL),
        ("f[x_] /; x > 0", "f[x_]", MORE_SPECIFIC),
        ("f[x_]", "f[x_] /; x > 0", LESS_SPECIFIC),
        ("f[x_] /; x > 0", "f[x_] /; x < 5", INCOMPARABLE),
        ("f[x_Integer] /; x > 0", "f[x_Integer]", MORE_SPECIFIC),
        ("f[x_Integer] /; x > 0", "f[x_]", MORE_SPECIFIC),
        ("f[x_Integer]", "f[x_] /; x > 0", INCOMPARABLE),
        ("(f[x_] /; x > 0) /; x < 5", "f[x_] /; x > 0", MORE_SPECIFIC),
        # Blanks and expressions.
        ("f[x_Integer]", "f[x_]", MORE_SPECIFIC),
        ("f[x_]", "f[x_Integer]", LESS_SPECIFIC),
        ("f[x_Integer]", "f[x_Real]", INCOMPARABLE),
        ("f[x_]", "f[y_]", EQUAL),
        ("f[x_Integer]", "f[y_Integer]", EQUAL),
        ("f[x_Integer, y_Real]", "f[x_, y_]", MORE_SPECIFIC),
        ("f[x_Integer, y_]", "f[x_, y_Real]", INCOMPARABLE),
        ("f[x_Integer]", "f[x_Integer, y_Real]", INCOMPARABLE),
        ("f[x_]", "g[x_]", INCOMPARABLE),
        ("_Integer", "_", MORE_SPECIFIC),
        ("_", "_Integer", LESS_SPECIFIC),
        ("f[x_]", "_", MORE_SPECIFIC),
        ("f[x_]", "_f", MORE_SPECIFIC),
        ("f[x_]", "_g", INCOMPARABLE),
        ("f[g[x_Integer]]", "f[g[x_]]", MORE_SPECIFIC),
        ("f[g[x_Integer]]", "f[y_]", MORE_SPECIFIC),
        # Repeated variables.
        ("f[x_, x_]", "f[x_, y_]", MORE_SPECIFIC),
        ("f[x_, y_]", "f[x_, x_]", LESS_SPECIFIC),
        ("f[x_, x_]", "f[y_, y_]", EQUAL),
        ("f[x_, x_]", "f[x_, y_Integer]", INCOMPARABLE),
        ("f[x_, x_]", "f[x_, y_] /; y > 0", INCOMPARABLE),
        ("f[x_, x_] /; x > 0", "f[x_, x_]", MORE_SPECIFIC),
        ("f[x_Integer, x_Integer]", "f[x_, x_]", MORE_SPECIFIC),
        ("f[x_Integer, y_Integer]", "f[x_, x_]", INCOMPARABLE),
        ("f[x_, x_, y_]", "f[x_, y_, y_]", INCOMPARABLE),
        ("f[x_, x_, x_]", "f[x_, x_, y_]", MORE_SPECIFIC),
        ("f[x_, x_, x_, x_]", "f[x_, y_, x_, y_]", MORE_SPECIFIC),
        ("f[x_, g[x_]]", "f[x_, g[y_]]", MORE_SPECIFIC),
        ("f[x_, x_]", "f[x_, y__]", MORE_SPECIFIC),
        ("f[x_, x_, y___]", "f[x_, y___]", MORE_SPECIFIC),
        ("f[1, 1]", "f[x_, x_]", MORE_SPECIFIC),
        # Not decided.
        ("f[x_, x_.]", "f[x_, y_]", INCOMPARABLE),
        ("f[x_, y_.]", "f[x_, y_.]", EQUAL),
        ("f[x_]", "f[x___]", MORE_SPECIFIC),
        ("f[x_, y_]", "f[x___]", MORE_SPECIFIC),
        ("f[]", "f[x___]", MORE_SPECIFIC),
        ("f[x_]", "f[x__]", MORE_SPECIFIC),
        ("f[]", "f[x__]", MORE_SPECIFIC),  # a literal
        ("f[1]", "f[x__]", MORE_SPECIFIC),
        ("f[x_Integer, y_Integer]", "f[x__Integer]", MORE_SPECIFIC),
        ("f[x_Integer, y_]", "f[x__Integer]", INCOMPARABLE),
        ("f[x_]", "g[x___]", INCOMPARABLE),
        ("f[x_] /; x > 0", "f[x___]", MORE_SPECIFIC),
        ("f[x_, y_., OptionsPattern[]]", "f[x___]", MORE_SPECIFIC),
        ("f[x_, y_., OptionsPattern[]]", "f[x__]", MORE_SPECIFIC),
        ("f[y_., OptionsPattern[]]", "f[x__]", INCOMPARABLE),
        ("f[y_., OptionsPattern[]]", "f[x___]", MORE_SPECIFIC),
        ("f[x_, y_., OptionsPattern[]]", "f[x__Integer]", INCOMPARABLE),
        ("Power[x_, y_]", "Power[z__]", MORE_SPECIFIC),
        ("Power[x_]", "Power[z___]", MORE_SPECIFIC),
        ("Power[x_Integer, y_]", "Power[x_, y_]", MORE_SPECIFIC),
        ("Power[x_, y_]", "Power[z__Integer]", INCOMPARABLE),
        ("Plus[x_, y_]", "Plus[z__]", MORE_SPECIFIC),
        ("Plus[x_Integer, y_]", "Plus[x_, y_]", MORE_SPECIFIC),
        ("Plus[x_, y_., OptionsPattern[]]", "Plus[z___]", MORE_SPECIFIC),
        ("Plus[x_, y_]", "Plus[x_, y_, z_]", INCOMPARABLE),
        ("Delete[e_, p_Integer]", "Delete[e_, ps___]", MORE_SPECIFIC),
        ("Delete[e_, p_Integer]", "Delete[e_, ps__]", MORE_SPECIFIC),
        ("Delete[e_]", "Delete[e_, ps___]", MORE_SPECIFIC),
        ("Delete[e_]", "Delete[e_, ps__]", INCOMPARABLE),
        ("Delete[e_, p_, q_]", "Delete[e_, ps___]", MORE_SPECIFIC),
        ("Delete[e_, p_]", "Delete[e_List, ps___]", INCOMPARABLE),
        ("Delete[e_List, p_]", "Delete[e_, ps___]", MORE_SPECIFIC),
        ("Delete[e_, ps___]", "Delete[e_, qs___]", EQUAL),
        ("Delete[e_, ps___]", "Delete[e_, qs__]", LESS_SPECIFIC),
        ("Delete[e_, ps___]", "Delete[e_, p_, qs___]", LESS_SPECIFIC),
        (
            "f[x_List, p_, OptionsPattern[]]",
            "f[x_, p_, OptionsPattern[]]",
            MORE_SPECIFIC,
        ),
        (
            "f[x_List, p_, OptionsPattern[f]]",
            "f[x_, p_, OptionsPattern[g]]",
            INCOMPARABLE,
        ),
        ("f[x_Integer, y_.]", "f[x_, y_.]", MORE_SPECIFIC),
        ("f[x_Integer, y_.]", "f[x_, z_.]", INCOMPARABLE),
        ("f[x_List, y__]", "f[x_, y__]", MORE_SPECIFIC),
        ("Set[l_, r___]", "Set[i___]", MORE_SPECIFIC),
        ("Set[i___]", "Set[l_, r___]", LESS_SPECIFIC),
        ("Set[l_, r__]", "Set[l_, r___]", MORE_SPECIFIC),
        ("Set[l_, r___]", "Set[l_, r__]", LESS_SPECIFIC),
        ("Set[l_, r__]", "Set[i__]", MORE_SPECIFIC),
        (
            "Series[f_, {x_Symbol, x0_, n_Integer}]",
            "Series[f_, v__List]",
            MORE_SPECIFIC,
        ),
        ("Series[f_, {x_, x0_, n_}]", "Series[f_, v__Integer]", INCOMPARABLE),
        (
            "Series[f_, {x_, x0_, n_}, {y_, y0_, m_}]",
            "Series[f_, v__List]",
            MORE_SPECIFIC,
        ),
        (
            "Quotient[m_Complex, n_?NumberQ]",
            "Quotient[m_?NumberQ, n_?NumberQ]",
            MORE_SPECIFIC,
        ),
        (
            "Quotient[m_?NumberQ, n_Complex]",
            "Quotient[m_?NumberQ, n_?NumberQ]",
            MORE_SPECIFIC,
        ),
        (
            "Quotient[m_Complex, n_Complex]",
            "Quotient[m_?NumberQ, n_?NumberQ]",
            MORE_SPECIFIC,
        ),
        ("f[x_Integer]", "f[x_?IntegerQ]", MORE_SPECIFIC),
        ("f[x_String]", "f[x_?NumberQ]", INCOMPARABLE),
        ("f[x_Integer?EvenQ]", "f[x_Integer]", MORE_SPECIFIC),
        ("f[x_Integer?EvenQ]", "f[x_?EvenQ]", MORE_SPECIFIC),
        ("f[x_?EvenQ]", "f[x_?OddQ]", INCOMPARABLE),
        ("f[x___]", "f[y___]", EQUAL),
        ("f[x__]", "f[x___]", MORE_SPECIFIC),
        ("f[x_, y_.]", "f[x_, y_]", INCOMPARABLE),
        ("f[x_?EvenQ]", "f[x_]", MORE_SPECIFIC),
        ("f[x_?EvenQ]", "f[x_Integer]", INCOMPARABLE),
        ("f[x:(_Integer | _Real)]", "f[x_]", MORE_SPECIFIC),
        ("f[x_, y:(_Integer | _Real)]", "f[x_, y_]", MORE_SPECIFIC),
        ("f[x:(_Integer | _Real)]", "f[x_Integer]", INCOMPARABLE),
        ("Plus[x_, y_Integer]", "Plus[x_, y_]", MORE_SPECIFIC),
        ("f[x__]", "f[x__]", EQUAL),
    ],
)
def test_compare_patterns(a, b, expected):
    assert compare_patterns(pat(a), pat(b)) is expected
    assert compare_patterns(pat(b), pat(a)) is expected.reverse()


POOL = [
    "f[1]",
    "f[2]",
    "f[1] /; c",
    "f[1] /; d",
    "f[x_]",
    "f[x_] /; x > 0",
    "f[x_] /; x < 5",
    "(f[x_] /; x > 0) /; x < 5",
    "f[x_Integer]",
    "f[x_Integer] /; x > 0",
    "f[x_Real]",
    "f[x_, y_]",
    "f[x_Integer, y_]",
    "f[x_, y_Real]",
    "f[x_Integer, y_Real]",
    "f[1, y_]",
    "f[x__]",
    "f[x_, y_.]",
    "g[x_]",
    "g[1]",
    "_",
    "_Integer",
    "_f",
    "a",
    "x_",
]


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("g[x_, 1]", "g[x_, 2]", False),
        ("g[x_, 1]", "g[x_, 1]", True),
        ("g[x_, 1]", "g[x_, y_]", True),
        ("g[x_Integer, y_]", "g[x_Real, y_]", False),
        ("g[x_Integer, y_]", "g[x_, y_]", True),
        ("g[1, y_]", "g[x_Integer, y_]", True),
        ("g[1, y_]", "g[x_Real, y_]", False),
        ("g[1, y_]", "g[x_String, y_]", False),
        ("g[f[1], y_]", "g[f[x_], y_]", True),
        ("g[f[1], y_]", "g[x_Integer, y_]", False),
        ("g[x_?EvenQ, y_]", "g[2, y_]", True),
        ("g[x_, y_]", "g[1, 2]", True),
        ("g[x_, y_]", "h[x_, y_]", False),
        ("g[x_, y_]", "g[x_]", False),
        ("g[x_, y__]", "g[x_, 1]", True),
    ],
)
def test_compatible_signatures(a, b, expected):
    assert compatible(signature(pat(a)), signature(pat(b))) is expected
    assert compatible(signature(pat(b)), signature(pat(a))) is expected


def test_compare_is_antisymmetric_and_transitive():
    patterns = {source: pat(source) for source in POOL}
    relation = {
        (a, b): compare_patterns(patterns[a], patterns[b])
        for a, b in itertools.product(POOL, repeat=2)
    }
    for a, b in itertools.product(POOL, repeat=2):
        assert relation[a, b].reverse() is relation[b, a], (a, b)
    for a, b, c in itertools.product(POOL, repeat=3):
        if relation[a, b] is MORE_SPECIFIC and relation[b, c] is MORE_SPECIFIC:
            assert relation[a, c] is MORE_SPECIFIC, (a, b, c)


def sources(values):
    return [value.source for value in values]


def build(sources_in_order, groups=True):
    """Insert the rules, in the order given; return the list and its groups."""
    values: list = []
    groups_object = OverlapGroups.build(values) if groups else None
    for source in sources_in_order:
        insert_rule_by_specificity(values, rule(source), groups_object)
    return values, groups_object


def assert_valid_order(values):
    """
    No rule is more specific than a rule that comes before it, if they can
    match the same expression.
    """
    for i, j in itertools.combinations(range(len(values)), 2):
        key_i = overlap_key(values[i].pattern)
        key_j = overlap_key(values[j].pattern)
        if key_i is not None and key_j is not None and key_i != key_j:
            continue
        if not compatible(signature(values[i].pattern), signature(values[j].pattern)):
            continue
        relation = compare_patterns(values[j].pattern, values[i].pattern)
        assert relation is not MORE_SPECIFIC, (
            sources(values)[j],
            "is more specific than",
            sources(values)[i],
        )


@pytest.mark.parametrize("use_groups", [True, False])
def test_insertion_order_examples(use_groups):
    values, _ = build(
        ["f[x_]", "f[x_Integer]", "f[x_Integer] /; x > 0", "f[1]"], use_groups
    )
    assert sources(values) == [
        "f[1]",
        "f[x_Integer] /; x > 0",
        "f[x_Integer]",
        "f[x_]",
    ]

    # Rules that can not be compared stay in the order of definition.
    values, _ = build(["f[x_Integer, y_]", "f[x_, y_Real]"], use_groups)
    assert sources(values) == ["f[x_Integer, y_]", "f[x_, y_Real]"]
    values, _ = build(["f[x_, y_Real]", "f[x_Integer, y_]"], use_groups)
    assert sources(values) == ["f[x_, y_Real]", "f[x_Integer, y_]"]

    values, _ = build(["f[1] /; c", "f[1] /; d", "f[1]"], use_groups)
    assert sources(values) == ["f[1] /; c", "f[1] /; d", "f[1]"]


@pytest.mark.parametrize("use_groups", [True, False])
def test_equal_rules_are_replaced(use_groups):
    values: list = []
    groups = OverlapGroups.build(values) if use_groups else None
    first, second = rule("f[x_]", "1"), rule("f[x_]", "2")
    insert_rule_by_specificity(values, first, groups)
    insert_rule_by_specificity(values, rule("f[1]"), groups)
    insert_rule_by_specificity(values, second, groups)
    assert len(values) == 2
    assert values[1] is second

    literal = rule("f[1]", "7")
    insert_rule_by_specificity(values, literal, groups)
    assert len(values) == 2
    assert values[0] is literal


@pytest.mark.parametrize("seed", range(40))
def test_random_insertion_orders(seed):
    """Any order of insertion gives a valid order, with and without groups."""
    order = list(POOL)
    random.Random(seed).shuffle(order)

    values, groups = build(order, groups=True)
    assert groups.usable
    assert_valid_order(values)
    assert len(values) == len(POOL)
    # The literal rules come first.
    literal = [
        source.startswith(("f[1]", "f[2]", "g[1]", "a")) for source in sources(values)
    ]
    assert literal == sorted(literal, reverse=True)
    assert groups.n_literals == sum(literal)

    values, _ = build(order, groups=False)
    assert_valid_order(values)
    assert len(values) == len(POOL)


def test_unusable_groups_for_a_list_not_ordered_that_way():
    """With a non-literal rule before a literal one, every rule is compared."""
    values = [rule("f[x_]"), rule("f[1]")]
    groups = OverlapGroups.build(values)
    assert not groups.usable
    insert_rule_by_specificity(values, rule("f[2]"), groups)
    assert sources(values) == ["f[2]", "f[x_]", "f[1]"]
    assert len(values) == 3


def test_definitions_in_specificity_order():
    session.evaluate("Clear[ff]")
    try:
        session.evaluate("ff[x_] := general")
        session.evaluate("ff[x_Integer] := integer")
        session.evaluate("ff[1] := one")
        session.evaluate("ff[x_Integer] /; x > 0 := positive")
        session.evaluate("ff[x_Integer, y_] := two")
        session.evaluate("ff[x_, y_Real] := two2")
        for call, result in (
            ("ff[1]", "one"),
            ("ff[5]", "positive"),
            ("ff[-5]", "integer"),
            ("ff[a]", "general"),
            ("ff[1, 2.5]", "two"),
            ("ff[a, 2.5]", "two2"),
        ):
            assert str(session.evaluate(call)) == f"Global`{result}", call
        # A later definition of the same pattern replaces the old one.
        session.evaluate("ff[1] := uno")
        assert str(session.evaluate("ff[1]")) == "Global`uno"
        assert len(session.evaluate("DownValues[ff]").elements) == 6
        # Unset removes a rule and the groups follow.
        session.evaluate("ff[1] =.")
        assert str(session.evaluate("ff[1]")) == "Global`positive"
        session.evaluate("ff[1] := again")
        assert str(session.evaluate("ff[1]")) == "Global`again"
    finally:
        session.evaluate("Clear[ff]")


def test_conditional_rhs_counts_as_a_condition():
    """`f[7] := value /; test` goes before a rule `f[7] = value` already there."""
    session.evaluate("ClearAll[cc]")
    try:
        session.evaluate("cc[7] = stored")
        session.evaluate("cc[x_] := general")
        session.evaluate("cc[7] := cond /; True")
        assert str(session.evaluate("cc[7]")) == "Global`cond"
        assert str(session.evaluate("cc[8]")) == "Global`general"
        session.evaluate("cc[x_Integer] := integer /; x > 0")
        assert str(session.evaluate("cc[3]")) == "Global`integer"
        assert str(session.evaluate("cc[-3]")) == "Global`general"
    finally:
        session.evaluate("ClearAll[cc]")


def test_a_rule_with_the_same_pattern_but_other_kind_is_replaced():
    """After SetAttributes[f, Flat] the pattern of f[1] is not a literal."""
    session.evaluate("ClearAll[fl, fo]")
    try:
        session.evaluate("fl[1] = a; fl[2] = b; SetAttributes[fl, Flat]; fl[1] = c")
        assert len(session.evaluate("DownValues[fl]").elements) == 2
        session.evaluate("fo[x_] := 1; SetAttributes[fo, Orderless]; fo[x_] := 2")
        assert len(session.evaluate("DownValues[fo]").elements) == 1
        assert str(session.evaluate("fo[3]")) == "2"
    finally:
        session.evaluate("ClearAll[fl, fo]")


def test_deferred_patterns_are_compared():
    """The patterns of the builtin rules are built before the attributes are known."""
    from mathics.core.pattern.deferred import DeferredExpressionPattern

    a = DeferredExpressionPattern(expr("Extract[e_, p_, h_]"))
    b = DeferredExpressionPattern(expr("Extract[e___]"))
    assert compare_patterns(a, b) is MORE_SPECIFIC
    assert compare_patterns(b, a) is LESS_SPECIFIC
    c = DeferredExpressionPattern(expr("Extract[e_, p_]"))
    assert compare_patterns(a, c) is INCOMPARABLE


def test_rule_table_of_a_definition_follows_the_changes():
    """In specificity order, the rules are found through a RuleTable."""
    session.evaluate("ClearAll[tt]")
    try:
        session.evaluate("Do[tt[i] = i, {i, 30}]; tt[x_] := general[x]")
        definition = session.definitions.get_definition("Global`tt")
        values = definition.get_values_list("downvalues")
        one = expr("tt[3]")
        selected = list(definition.get_rules_for("downvalues", one))
        assert len(selected) == 2  # tt[3] and tt[x_]
        table = definition._rule_tables["downvalues"]

        # A new literal is added to the same table.
        session.evaluate("tt[100] = hundred")
        assert definition._rule_tables["downvalues"] is table
        assert str(session.evaluate("tt[100]")) == "Global`hundred"
        assert str(session.evaluate("tt[7]")) == "7"
        assert str(session.evaluate("tt[a]")) == "Global`general[Global`a]"

        # Other changes discard it, and the results are right.
        session.evaluate("tt[100] = ciento")
        assert str(session.evaluate("tt[100]")) == "Global`ciento"
        session.evaluate("(tt[5] /; EvenQ[Length[{}]]) := five")
        assert str(session.evaluate("tt[5]")) == "Global`five"
        session.evaluate("tt[7] =.")
        assert str(session.evaluate("tt[7]")) == "Global`general[7]"
        session.evaluate("tt[7] = siete")
        assert str(session.evaluate("tt[7]")) == "Global`siete"
        assert len(values) == len(session.evaluate("DownValues[tt]").elements)
    finally:
        session.evaluate("ClearAll[tt]")


def test_memoized_function_in_specificity_order():
    session.evaluate("ClearAll[fibm]")
    try:
        session.evaluate("fibm[0] = 0; fibm[1] = 1;")
        session.evaluate("fibm[n_Integer] := fibm[n] = fibm[n - 1] + fibm[n - 2]")
        assert str(session.evaluate("fibm[60]")) == "1548008755920"
        assert str(session.evaluate("fibm[59]")) == "956722026041"
        assert len(session.evaluate("DownValues[fibm]").elements) == 62
    finally:
        session.evaluate("ClearAll[fibm]")


INDEX_POOL = (
    [f"f[x_, {i}]" for i in range(6)]
    + [f"f[x_Integer, {i}]" for i in range(6)]
    + [f"f[x_Real, {i}]" for i in range(3)]
    + [f"f[{i}, y_]" for i in range(4)]
    + [f"f[{i}, y_Integer]" for i in range(3)]
    + ['f["s", y_]', "f[g[1], y_]", "f[g[x_], y_]", "f[1.5, y_]", "f[x_?EvenQ, 3]"]
    + ["f[x_, y_]", "f[x_Integer, y_]", "f[x_, y_Real]", "f[x_String, y_]"]
    + ["f[x_] /; x > 0", "f[x_]", "f[x_Integer]", "f[x__]", "g[x_, y_]", "h[x_]"]
)


# Patterns with the heads that are common in the packages with many rules, like
# Rubi: the arguments differ only in what is deep inside them.
NESTED_POOL = (
    [
        f"f[{u}, {x}]"
        for u in (
            "x_",
            "u_",
            "1",
            "a",
            "g[1]",
            "g[2]",
            "x_^2",
            "x_^m_",
            "x_^m_.",
            "x_^m_Integer",
            "(b_.*x_)^m_",
            "(b_*x_)^m_",
            "(a_ + b_.*x_)^m_",
            "(a_ + b_.*x_)^2",
            "(a_ + b_.*x_)^m_Integer",
            "(a_. + b_.*x_)^m_",
            "(a_ + b_*x_)^m_",
            "(a_ + b_*x_)^m_?EvenQ",
            "(a_ + b_*x_)*(c_ + d_*x_)",
            "(a_ + b_*x_)*(a_ + b_*x_)",
            "(3 + 2*x_)*(c_ + d_*x_)",
            "g[x_]*(c_ + d_*x_)",
            "g[x_, y__]",
            "g[x_, y___]",
            "g[y__Integer]",
            "g[h[x_], y_]",
            "g[h[1], y_]",
            "g[h[1], 1.5]",
            "g[1][x_]",
            "k_[x_]",
            "_g",
            "g[x_] | h[x_]",
        )
        for x in ("x_", "x_Symbol", "y_")
    ]
    + ["f[a, x]", "f[g[1], 2]", "f[g[h[1], 1.5], 2]", "f[x_, x_] /; x > 0"]
    + ["f[__]", "f[u_, x_.]"]
)


@pytest.mark.parametrize("pool", [INDEX_POOL, NESTED_POOL], ids=["index", "nested"])
def test_index_finds_every_less_specific_rule(pool):
    """
    `candidates` never leaves out a rule that the new one is more specific
    than, if they are compatible.
    """
    from mathics.core.pattern.specificity import LessSpecificIndex

    rules = [rule(source) for source in pool]
    rules = [new for new in rules if signature(new.pattern) is not None]
    by_key: dict = {}
    for new in rules:
        by_key.setdefault(overlap_key(new.pattern), []).append(new)

    def check(index, group):
        for new in group:
            found = {id(existing) for existing in index.candidates(new.pattern)}
            assert found <= {id(existing) for existing in group}
            for existing in group:
                if (
                    compatible(signature(new.pattern), signature(existing.pattern))
                    and compare_patterns(new.pattern, existing.pattern) is MORE_SPECIFIC
                ):
                    assert id(existing) in found, (new.source, existing.source)

    for group in by_key.values():
        index = LessSpecificIndex()
        for new in group:
            index.add(new)
        check(index, group)
        # Removing leaves the others where they were.
        for existing in group[::2]:
            index.remove(existing)
        check(index, group[1::2])


def test_index_skips_rules_with_another_structure():
    """
    The number of comparisons does not grow with the number of rules, if they
    have a different structure (the time to load Rubi depends on this).
    """
    from mathics.core.pattern.specificity import LessSpecificIndex

    index = LessSpecificIndex()
    for i in range(100):
        index.add(rule(f"f[(a_ + b_.*x_^{i + 2})^m_, x_Symbol]"))
        index.add(rule(f"f[x_^m_.*g{i}[a_. + b_.*x_], x_Symbol]"))
    general = rule("f[(a_ + b_.*x_^n_)^m_, x_Symbol]")
    index.add(general)
    new = rule("f[(a_ + b_.*x_^7)^m_, x_Symbol] /; m > 0")
    found = index.candidates(new.pattern)
    assert len(found) == 2
    assert any(existing is general for existing in found)


@pytest.mark.parametrize("pool", [INDEX_POOL, NESTED_POOL], ids=["index", "nested"])
@pytest.mark.parametrize("seed", range(15))
def test_indexed_insertion_gives_the_same_order_as_the_scan(seed, pool):
    """
    With the groups (and their index) or comparing with every rule, the rules
    that are not literal end up in the same order.
    """
    order = list(pool)
    random.Random(seed).shuffle(order)
    fast, groups = build(order, groups=True)
    assert groups.usable
    slow, _ = build(order, groups=False)

    def not_literal(values):
        return [
            value.source for value in values if not is_literal_pattern(value.pattern)
        ]

    assert not_literal(fast) == not_literal(slow)
    assert len(fast) == len(slow)
    assert_valid_order(fast)


@pytest.mark.parametrize("scope", ["With", "Module", "Block"])
def test_condition_inside_scoping_construct_does_not_replace_rules(scope):
    """
    Rules with the same left-hand side whose conditions are inside
    ``With``, ``Module`` or ``Block`` are different rules, as in Rubi.
    """
    try:
        session.evaluate(f"fsc[x_] := {scope}[{{y = x}}, 1 /; y > 0]")
        session.evaluate(f"fsc[x_] := {scope}[{{y = x}}, 2 /; y < 0]")
        assert len(session.evaluate("DownValues[fsc]").elements) == 2
    finally:
        session.evaluate("ClearAll[fsc]")

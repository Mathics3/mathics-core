# -*- coding: utf-8 -*-
"""
Tests for mathics.core.rule_table.RuleTable and for its use in Dispatch.
"""

import pytest

from mathics.core.rule_table import RuleTable
from mathics.session import MathicsSession

session = MathicsSession()

# Lists of rules mixing literal rules, rules with a fixed number of
# arguments, and rules that the table can not classify (sequences, Optional,
# Condition, HoldPattern, pattern heads, Flat and Orderless heads, ...).
RULE_LISTS = [
    "{f[1] -> a, f[x_] -> b, f[1, 2] -> c, f[x_, y_] -> d, f[__] -> e}",
    "{f[x_] -> b, f[1] -> a}",
    "{f[x_Integer] -> int, f[x_Real] -> real, f[x_] -> other}",
    "{f[x_] /; x > 1 -> big, f[x_] -> small, f[3] -> three}",
    "{HoldPattern[f[x_]] -> hp, f[x_, y_.] -> opt, f[x___] -> seq}",
    "{x_[1] -> headpattern, f[1] -> a}",
    '{a -> 1, b -> 2, 3 -> t, "s" -> str, g[x_] -> x, g[1, 2] -> pair}',
    "{Plus[a, b] -> ab, Plus[x_, y_] -> xy, Times[2, a] -> ta, h[a] -> ha}",
    "{f[1] -> a, f[1] -> shadowed, f[1] :> first /; False, f[1] -> second}",
    "{(f[1] /; False) -> a, (f[1] /; True) -> b, f[x_] -> c}",
    "{f[x_] -> c, (f[1] /; True) -> b, (f[2] /; False) -> d, f[2] -> e}",
    "{(f[x_] /; x > 1) -> big, f[x_] -> small, (f[3] /; True) -> three}",
    "{(a /; False) -> 1, a -> 2, (g[x_, y_] /; x > y) -> gt, g[x_, y_] -> le}",
]

EXPRESSIONS = [
    "f[1]",
    "f[2]",
    "f[3]",
    "f[1, 2]",
    "f[1, 2, 3]",
    "f[]",
    "f[1.5]",
    "f[x]",
    "g[1]",
    "g[1, 2]",
    "g[7]",
    "h[a]",
    "h[1][1]",
    "a",
    "b",
    "3",
    '"s"',
    '{a, b, 3, "s", g[1], g[1, 2], f[1, 2]}',
    "a + b + c",
    "2 a",
    "f[g[1], f[1]]",
]


@pytest.mark.parametrize("rules", RULE_LISTS)
@pytest.mark.parametrize("expr", EXPRESSIONS)
def test_dispatch_is_the_same_as_the_list_of_rules(rules, expr):
    """Replace and ReplaceAll give the same with Dispatch[rules] as with rules."""
    for operator in ("/.", "//."):
        direct = session.evaluate(f"({expr}) {operator} {rules}")
        dispatched = session.evaluate(f"({expr}) {operator} Dispatch[{rules}]")
        assert dispatched.sameQ(direct), (operator, rules, expr)
    direct = session.evaluate(f"Replace[{expr}, {rules}, {{0, Infinity}}]")
    dispatched = session.evaluate(
        f"Replace[{expr}, Dispatch[{rules}], {{0, Infinity}}]"
    )
    assert dispatched.sameQ(direct), ("Replace", rules, expr)


@pytest.mark.parametrize("rules", RULE_LISTS)
@pytest.mark.parametrize("expr", EXPRESSIONS)
def test_rules_for_is_an_ordered_subsequence(rules, expr):
    """`rules_for` only drops rules; the others stay in the order of the list."""
    dispatch = session.evaluate(f"Dispatch[{rules}]")
    table = dispatch.table
    assert isinstance(table, RuleTable)
    expression = session.evaluate(f"Hold[{expr}]").elements[0]
    # The expression is not evaluated, as in the evaluation of rules.
    selected = table.rules_for(expression)
    # Rules are compared by identity: equal rules may be repeated in the list.
    position_of = {id(rule): position for position, rule in enumerate(table.rules)}
    positions = [position_of[id(rule)] for rule in selected]
    assert positions == sorted(positions)
    assert len(set(positions)) == len(positions)


def test_table_behaves_as_the_list_of_rules():
    dispatch = session.evaluate("Dispatch[{f[1] -> a, f[x_] -> b, x_ -> c}]")
    table = dispatch.table
    assert len(table) == 3
    assert list(table) == dispatch.rules
    assert table[1] is dispatch.rules[1]


def test_unreachable_rules_are_not_returned():
    dispatch = session.evaluate(
        "Dispatch[{f[1] -> a, f[x_] -> b, f[x_, y_] -> c, g[2] -> d, x_ -> e}]"
    )
    table = dispatch.table
    expression = session.evaluate("Hold[f[1]]").elements[0]
    assert len(table.rules_for(expression)) == 3  # f[1], f[x_], x_
    expression = session.evaluate("Hold[f[7, 8]]").elements[0]
    assert len(table.rules_for(expression)) == 2  # f[x_, y_], x_
    expression = session.evaluate("Hold[g[1]]").elements[0]
    assert len(table.rules_for(expression)) == 1  # x_


def test_literal_rules_under_condition_are_indexed():
    """A literal under Condition is in the literal bucket, like any literal."""
    dispatch = session.evaluate("Dispatch[{(f[1] /; True) -> a, f[x_, y_] -> b}]")
    table = dispatch.table
    expression = session.evaluate("Hold[f[2]]").elements[0]
    assert table.rules_for(expression) == []
    expression = session.evaluate("Hold[f[1]]").elements[0]
    assert len(table.rules_for(expression)) == 1


def test_keyed_rules_under_condition_are_indexed():
    dispatch = session.evaluate("Dispatch[{(f[x_] /; x > 1) -> a, g[y_] -> b}]")
    table = dispatch.table
    expression = session.evaluate("Hold[f[1, 2]]").elements[0]
    assert table.rules_for(expression) == []
    expression = session.evaluate("Hold[f[5]]").elements[0]
    assert len(table.rules_for(expression)) == 1


def test_literals_first():
    """With literals_first, a literal rule is tried before the other rules."""
    rules = session.evaluate(
        "Dispatch[{f[x_] -> b, g[y_] -> d, f[1] -> a, (f[1] /; True) -> c}]"
    ).rules
    expression = session.evaluate("Hold[f[1]]").elements[0]

    in_order = RuleTable(rules).rules_for(expression)
    assert [rules.index(rule) for rule in in_order] == [0, 2, 3]

    literals_first = RuleTable(rules, literals_first=True).rules_for(expression)
    assert [rules.index(rule) for rule in literals_first] == [2, 3, 0]

    # Nothing changes for an expression to which no literal rule applies.
    expression = session.evaluate("Hold[f[2]]").elements[0]
    assert RuleTable(rules, literals_first=True).rules_for(expression) == [rules[0]]


def _many_rules(seed):
    """Rules for g with many literal arguments and some typed or generic ones."""
    import random

    rules = [f"g[x_, {i}] -> a{i}" for i in range(12)]
    rules += [f"g[{i}, y_] -> b{i}" for i in range(0, 12, 3)]
    rules += [
        "g[x_Integer, y_] -> int",
        "g[x_String, y_] -> str",
        "g[x_, y_Real] -> real",
        "g[1.5, y_] -> onehalf",
        "g[f[1], y_] -> fone",
        "g[f[x_], y_] -> fany",
        "g[x_?EvenQ, 3] -> even3",
        "g[x_, y_] /; y > 100 -> big",
        "g[x_, y_] -> generic",
        "g[x__] -> anyg",
        "h[x_] -> hx",
    ]
    random.Random(seed).shuffle(rules)
    return "{" + ", ".join(rules) + "}"


MANY_EXPRESSIONS = [
    "g[1, 3]",
    "g[2, 3]",
    "g[3, 5]",
    "g[6, 20]",
    'g["s", 7]',
    "g[1.5, 2.5]",
    "g[1.5, 4]",
    "g[f[1], 1]",
    "g[f[2], 20]",
    "g[f[1, 2], 1]",
    "g[x, 5]",
    "g[x, 500]",
    "g[2, 11]",
    "g[5, 12]",
    "g[9, 9]",
    "g[1, 2, 3]",
    "g[1]",
    "h[1]",
    "{g[1, 1], g[3, 4], g[f[1], 2]}",
]


@pytest.mark.parametrize("seed", range(6))
def test_dispatch_with_many_rules_is_the_same_as_the_list(seed):
    """Groups with many rules are split by argument, but nothing else changes."""
    rules = _many_rules(seed)
    dispatch = session.evaluate(f"Dispatch[{rules}]")
    assert dispatch.table._subindex, "The group should have a subindex"
    for expr in MANY_EXPRESSIONS:
        direct = session.evaluate(f"({expr}) //. {rules}")
        dispatched = session.evaluate(f"({expr}) //. Dispatch[{rules}]")
        assert dispatched.sameQ(direct), (rules, expr)
        direct = session.evaluate(f"({expr}) /. {rules}")
        dispatched = session.evaluate(f"({expr}) /. Dispatch[{rules}]")
        assert dispatched.sameQ(direct), (rules, expr)


def test_subindex_selects_few_rules():
    rules = (
        "{" + ", ".join(f"g[x_, {i}] -> a{i}" for i in range(40)) + ", g[x_, y_] -> z}"
    )
    table = session.evaluate(f"Dispatch[{rules}]").table
    assert table._subindex
    expression = session.evaluate("Hold[g[1, 7]]").elements[0]
    assert len(table.rules_for(expression)) == 2  # g[x_, 7] and g[x_, y_]
    expression = session.evaluate("Hold[g[1, 99]]").elements[0]
    assert len(table.rules_for(expression)) == 1  # g[x_, y_]

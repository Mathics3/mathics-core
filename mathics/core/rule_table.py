"""
A dispatch table for a list of rules.

Applying a list of rules to an expression tries the rules in the order in which
they appear and uses the first one that matches. A ``RuleTable`` keeps that
same order but, for a given expression, only returns the rules that can
possibly match it, much like Wolfram's ``Dispatch``.

The rules of the list are classified once, by their left-hand side:

* *literal* rules: the pattern is a plain value, like ``f[1] -> a`` or
  ``x -> 3``, possibly under ``Condition``, like ``f[1] /; test -> a``. They are
  found through a hash lookup on the structure of the expression, and kept
  only if their left-hand side is ``SameQ`` to it. Several literal rules may
  apply to the same expression, as when they have different conditions: all
  of them are returned, in order.
* *keyed* rules: the pattern is ``h[...]`` where ``h`` is a Symbol without the
  Flat or OneIdentity attributes and with a fixed number ``n`` of arguments
  (no sequence patterns, ``Optional``, ``OptionsPattern``, ...), possibly under
  ``Condition``. They can only match an expression with head ``h`` and ``n``
  arguments.
* everything else (``catch_all``): rules for which no cheap test says that
  they cannot match. These are always candidates, which is always safe.

The only source of truth for the order is the position of each rule in the
list given to the constructor. Whatever the order policy used to build that
list is, the table never looks at pattern precedence: it merely returns a
subsequence of the list, in list order. Two rules that can not match the same
expression (for example, ``A[x_Integer]`` and ``A[x_Integer, y_Real]``) are
never compared with each other.

A ``RuleTable`` is immutable: build a new one when the list of rules changes.
It can be iterated, indexed and measured as the plain list of rules.
"""

from bisect import bisect_left
from typing import Iterable, Iterator, Optional

from mathics.core.attributes import A_FLAT, A_ONE_IDENTITY
from mathics.core.definitions import _has_only_plain_atoms, literal_key
from mathics.core.element import BaseElement
from mathics.core.expression import Expression
from mathics.core.pattern.base import AtomPattern
from mathics.core.pattern.ordered import OrderedExpressionPattern
from mathics.core.symbols import Symbol
from mathics.core.systemsymbols import SymbolCondition


def _pattern_without_condition(rule):
    """
    The pattern of `rule`, with any ``Condition[pattern, test]`` around it
    removed. The test is not lost: it is checked when the rule is applied, and
    a rule whose test fails just lets the next candidate rule be tried.
    """
    pattern = getattr(rule, "pattern", None)
    while True:
        expr = getattr(pattern, "expr", None)
        inner = getattr(pattern, "pattern", None)
        if expr is None or inner is None or not expr.has_form(SymbolCondition, 2):
            return pattern
        pattern = inner


def _literal_lhs(rule) -> Optional[BaseElement]:
    """
    The left-hand side of `rule` if it is a literal value made only of
    Symbols, Integers and Strings that matches exactly the expressions which
    are SameQ to it. Otherwise, None.
    """
    pattern = _pattern_without_condition(rule)
    if isinstance(pattern, AtomPattern):
        if _has_only_plain_atoms(pattern.atom):
            return pattern.atom
        return None
    if (
        type(pattern) is OrderedExpressionPattern
        and pattern.isliteral
        and _has_only_plain_atoms(pattern.expr)
    ):
        return pattern.expr
    return None


def _head_name_and_arity(rule) -> Optional[tuple]:
    """
    ``(head name, number of arguments)`` if `rule` can only match expressions
    with that Symbol as head and exactly that number of arguments.
    Otherwise, None.
    """
    pattern = _pattern_without_condition(rule)
    if type(pattern) is not OrderedExpressionPattern:
        return None
    if pattern.attributes & (A_FLAT | A_ONE_IDENTITY):
        return None
    head = pattern.head
    if not (isinstance(head, AtomPattern) and isinstance(head.atom, Symbol)):
        return None
    for element in pattern.elements:
        if element.get_match_count() != (1, 1):
            return None
    return head.atom.name, len(pattern.elements)


def _merge(first: tuple, second: list) -> tuple:
    """
    Merge two sequences of ``(position, rule)`` pairs into the rules
    of both, in order of position, and the list of their positions.
    `first` is a pair of parallel sequences (rules, positions); `second` is a
    list of ``(position, rule)``.
    """
    rules, positions = first
    merged_rules = list(rules)
    merged_positions = list(positions)
    for position, rule in second:
        at = bisect_left(merged_positions, position)
        merged_positions.insert(at, position)
        merged_rules.insert(at, rule)
    return merged_rules, merged_positions


class RuleTable:
    """
    A list of rules together with an index to find the rules that can match
    an expression. See the module docstring.
    """

    __slots__ = (
        "rules",
        "size",
        "literals_first",
        "_literal",
        "_keyed",
        "_catch_all",
        "_candidates",
    )

    def __init__(
        self, rules: Iterable, literals_first: bool = False, copy: bool = True
    ) -> None:
        """
        `rules` is the list of rules, in the order in which they are tried.

        If `literals_first` is False (the default), the literal rules that
        apply to an expression are tried at their own place in `rules`,
        which is what ``Replace`` does with a list of rules given by the user.
        If it is True, they are tried before every other rule, in their order
        in `rules`. That is right for a list ordered by specificity, as the
        rules of a ``Definition`` are meant to be: a literal rule is at least
        as specific as any other rule that applies to the same expression.

        If `copy` is False and `rules` is a list, the table uses that very list
        instead of a copy of it. Whoever changes the list is then in charge of
        keeping the table up to date (see ``add_literal()``) or of discarding
        it. ``size`` is the number of rules that the table knows about.
        """
        self.rules = list(rules) if copy or not isinstance(rules, list) else rules
        self.size = len(self.rules)
        self.literals_first = literals_first
        # literal_key -> [(position, left-hand side, rule)]
        self._literal: dict = {}
        # (head name, arity) -> [(position, rule)]
        self._keyed: dict = {}
        # [(position, rule)]
        self._catch_all: list = []
        # (head name, arity) or None -> (rules, positions) of the keyed and
        # catch_all rules for that key, in order; built when first needed.
        self._candidates: dict = {}

        for position, rule in enumerate(self.rules):
            lhs = _literal_lhs(rule)
            if lhs is not None:
                key_lhs = literal_key(lhs)
                if key_lhs is not None:
                    self._literal.setdefault(key_lhs, []).append((position, lhs, rule))
                continue
            key = _head_name_and_arity(rule)
            if key is not None:
                self._keyed.setdefault(key, []).append((position, rule))
            else:
                self._catch_all.append((position, rule))

    def __iter__(self) -> Iterator:
        return iter(self.rules)

    def __len__(self) -> int:
        return len(self.rules)

    def __getitem__(self, index):
        return self.rules[index]

    def add_literal(self, rule) -> bool:
        """
        Tell the table about `rule`, a literal rule that was just added at the
        end of the literal rules of ``self.rules`` (a list shared with the
        table, see `copy` in the constructor). It is found from then on with
        the other literal rules.

        This is only possible for a table with ``literals_first``, as the
        position of the rule among the others does not matter then. Returns
        False if it was not possible, and then the table has to be discarded.
        """
        if not self.literals_first:
            return False
        lhs = _literal_lhs(rule)
        if lhs is None:
            return False
        self._literal.setdefault(literal_key(lhs), []).append((-1, lhs, rule))
        self.size = len(self.rules)
        return True

    def _candidates_for(self, key: Optional[tuple]) -> tuple:
        """The keyed rules for `key` and the catch_all rules, in order."""
        candidates = self._candidates.get(key)
        if candidates is None:
            catch_all = self._catch_all
            keyed = self._keyed.get(key, ()) if key is not None else ()
            pairs = sorted(chain_pairs(catch_all, keyed), key=lambda pair: pair[0])
            candidates = (
                [rule for _, rule in pairs],
                [position for position, _ in pairs],
            )
            self._candidates[key] = candidates
        return candidates

    def rules_for(self, expression) -> list:
        """
        The rules of the table that can match `expression`, in the order of
        the list the table was built from.
        """
        if isinstance(expression, Expression) and isinstance(expression.head, Symbol):
            key: Optional[tuple] = (expression.head.name, len(expression.elements))
        else:
            key = None
        candidates = self._candidates_for(key)

        if self._literal:
            bucket = self._literal.get(literal_key(expression))
            if bucket:
                hits = [
                    (position, rule)
                    for position, lhs, rule in bucket
                    if lhs.sameQ(expression)
                ]
                if hits:
                    if self.literals_first:
                        return [rule for _, rule in hits] + candidates[0]
                    return _merge(candidates, hits)[0]
        return candidates[0]


def chain_pairs(first, second):
    """Iterate over the pairs of `first` and then those of `second`."""
    yield from first
    yield from second

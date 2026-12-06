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
  arguments. If there are many of them, they are split further by one of
  their arguments, the one that tells them apart best: a rule for ``h[x_, 5]``
  is only a candidate for expressions whose second argument is 5, and one for
  ``h[x_Integer, y_]``, for those whose first argument has head Integer.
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
from collections.abc import Iterable, Iterator
from typing import Any

from mathics.core.attributes import A_FLAT, A_ONE_IDENTITY
from mathics.core.definitions import _has_only_plain_atoms, literal_key
from mathics.core.element import BaseElement
from mathics.core.expression import Expression
from mathics.core.pattern.base import AtomPattern
from mathics.core.pattern.ordered import OrderedExpressionPattern
from mathics.core.pattern.specificity import signature
from mathics.core.symbols import Symbol

# A group of keyed rules (same head and number of arguments) with fewer rules
# than this is not split by the kind of one of its arguments.
SUBINDEX_MIN_RULES = 8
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


def _literal_lhs(rule) -> BaseElement | None:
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


def _head_and_arity(rule) -> tuple[Symbol, int] | None:
    """
    ``(head, number of arguments)`` if `rule` can only match expressions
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
    return head.atom, len(pattern.elements)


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
        "_candidates",
        "_catch_all",
        "_keyed",
        "_literal",
        "_subindex",
        "literals_first",
        "rules",
        "size",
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
        # key -> (rules, positions) of the keyed and catch_all rules that are
        # candidates for the expressions with that key, in order; built when
        # first needed. The key is (head name, arity), or that with what the
        # argument of the subindex is, or None.
        self._candidates: dict = {}

        # [(position, rule)]
        self._catch_all: list = []

        # (head name, arity) -> [(position, rule, discriminators)]
        self._keyed: dict = {}

        # literal_key -> [(position, left-hand side, rule)]
        self._literal: dict = {}

        # (head name, arity) -> (argument, {kind of argument: [(position,
        # rule)]}, [(position, rule) for the others]); for the large groups
        self._subindex: dict = {}

        self.rules = list(rules) if copy or not isinstance(rules, list) else rules
        self.literals_first = literals_first
        self.size = len(self.rules)

        for position, rule in enumerate(self.rules):
            lhs = _literal_lhs(rule)
            if lhs is not None:
                self._literal.setdefault(literal_key(lhs), []).append(
                    (position, lhs, rule)
                )
                continue
            key = _head_and_arity(rule)
            if key is not None:
                sig = signature(rule.pattern)
                kinds = (
                    sig[2] if sig is not None and sig[:2] == key else (None,) * key[1]
                )
                self._keyed.setdefault(key, []).append((position, rule, kinds))
            else:
                self._catch_all.append((position, rule))
        for key, group in self._keyed.items():
            if len(group) >= SUBINDEX_MIN_RULES and key is not None:
                subindex = _split_group(key[1], group)
                if subindex is not None:
                    self._subindex[key] = subindex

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

    def _candidates_for(self, key: tuple[Symbol, int] | None, expression) -> tuple:
        """
        The keyed rules for `key` that may apply to `expression`, and the
        catch_all rules, in order: ``(rules, positions)``.
        """

        _CacheKey = (
            tuple[Symbol, int]
            | None
            | tuple[
                tuple[Symbol, int] | None,
                tuple[str, tuple[Any, ...]] | None,
                tuple[str, Symbol | None] | None,
            ]
        )
        cache_key: _CacheKey
        subindex = self._subindex.get(key) if key is not None else None
        if subindex is None:
            cache_key = key
            pairs = None
        else:
            argument, buckets, rest = subindex
            element = expression.elements[argument]
            by_literal: tuple[str, tuple[Any, ...]] | None = (
                "lit",
                literal_key(element),
            )
            by_head: tuple[str, Symbol | None] | None = ("head", _head(element))
            by_literal = by_literal if by_literal in buckets else None
            by_head = by_head if by_head in buckets else None
            cache_key = (key, by_literal, by_head)
        candidates = self._candidates.get(cache_key)
        if candidates is None:
            if subindex is None:
                keyed = [(p, r) for p, r, _ in self._keyed.get(key, ())] if key else []
            else:
                keyed = list(rest)
                for bucket_key in (by_literal, by_head):
                    if bucket_key is not None:
                        keyed.extend(buckets[bucket_key])
            pairs = sorted(
                chain_pairs(self._catch_all, keyed), key=lambda pair: pair[0]
            )
            candidates = (
                [rule for _, rule in pairs],
                [position for position, _ in pairs],
            )
            self._candidates[cache_key] = candidates
        return candidates

    def rules_for(self, expression) -> list:
        """
        The rules of the table that can match `expression`, in the order of
        the list the table was built from.
        """
        if isinstance(expression, Expression) and isinstance(expression.head, Symbol):
            key: tuple[Symbol, int] | None = (expression.head, len(expression.elements))
        else:
            key = None
        candidates = self._candidates_for(key, expression)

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


def _head(expression) -> Symbol | None:
    """The name of the head of `expression`, if it is a Symbol."""
    head = expression.get_head()
    return head if isinstance(head, Symbol) else None


def _kind_key(kind: tuple | None) -> tuple | None:
    """The key of the bucket for the discriminator `kind` of a rule's argument."""
    if kind is None:
        return None
    if kind[0] == "lit":
        return "lit", kind[1]
    return ("head", kind[2]) if kind[2] is not None else None


def _split_group(arity: int, group: list[tuple[tuple[Any, ...], ...]]) -> tuple | None:
    """
    Split a group of keyed rules by the argument that tells them apart best,
    the one with the most different kinds among them. None if no argument has
    at least two. See ``RuleTable._subindex``.
    """
    best, best_count = None, 1
    for argument in range(arity):
        kinds_candidate = {_kind_key(kinds[argument]) for _, _, kinds in group}
        kinds_candidate.discard(None)
        if len(kinds_candidate) > best_count:
            best, best_count = argument, len(kinds_candidate)
    if best is None:
        return None
    buckets: dict = {}
    rest = []
    for position, rule, kinds in group:
        bucket_key = _kind_key(kinds[best])
        if bucket_key is None:
            rest.append((position, rule))
        else:
            buckets.setdefault(bucket_key, []).append((position, rule))
    return best, buckets, rest


def chain_pairs(first, second):
    """Iterate over the pairs of `first` and then those of `second`."""
    yield from first
    yield from second

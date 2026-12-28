"""
How specific a pattern is, compared with another one.

A pattern ``P`` is *more specific* than a pattern ``Q`` when the expressions
that match ``P`` are only some of those that match ``Q``. As in Mathematica,
a rule with a more specific pattern is tried before one with a less
specific pattern. This relation is only a *partial* order: for example,
``A[x_Integer]`` and ``A[x_Integer, y_Real]`` can not be compared, and
neither can ``A[x_] /; x > 0`` and ``A[x_] /; x < 5``.

``compare_patterns()`` conservatively decides the relation in a few cases that are easy to check,
and answers ``INCOMPARABLE`` in others. When the specificity of two rules isn't known, the one defined
first is tried first.

What is decided:

* A literal pattern (made only of atoms, like ``f[1]``) is more specific than a
  pattern that is not literal, even if the latter has conditions. Two different
  literals are not comparable.
* ``Condition[P, test]`` is more specific than ``P``, and more specific than a
  pattern ``Q`` with ``P`` more specific than ``Q`` if ``Q`` has no
  conditions that ``P`` does not have. Two patterns with conditions that
  differ are not comparable (conditions are only compared with ``SameQ``).
  A condition in the right-hand side of a rule, ``f[x_] := value /; test``,
  counts as a condition of its pattern.
* ``Blank[h]`` (``_h``) is more specific than ``Blank[]`` (``_``), and any
  other pattern for a single element (``_?test``, ``_Integer | _Real``,
  ``f[...]``) is more specific than ``_``. An expression pattern like
  ``f[...]`` is also more specific than ``_f``.
* Two expression patterns with the same number of arguments are compared
  element by element (also if the head is Flat, OneIdentity or Orderless),
  where the elements that are a sequence, ``Optional`` or ``OptionsPattern``
  must be the same in both: one is more specific than the
  other if it is more specific, or equal, in every element and more specific
  in at least one.
* An expression pattern ``f[a, b, ...]`` is more specific than ``f[x___]``,
  and than ``f[x__]`` if it has at least one argument, even if some of its
  arguments are ``Optional`` or ``OptionsPattern``. It is more specific than
  ``f[x__h]`` if it has a fixed number of arguments, and each of them is
  ``_h``, a literal of head ``h`` or an expression ``h[...]``. The same goes for ``f[u, v, x___]``, if
  its first arguments are at least as specific as ``u`` and ``v``.

* A pattern with a repeated variable, ``f[x_, x_]``, is more specific than
  the same pattern with different variables, ``f[x_, y_]``: that two arguments
  are the same is one more restriction. If the patterns are not the same, the
  more specific one must also repeat its variables wherever the other does:
  ``f[x_, x_]`` and ``f[x_, y_Integer]`` can not be compared.

Other sequences, ``Optional``,
``Alternatives``, ``PatternTest``, ``Except``, ``Repeated``, Flat, OneIdentity
and other patterns that are not recognized, are compared
only for being the same expression.
"""

from enum import Enum
from typing import Final

from mathics.core.attributes import A_FLAT, A_ONE_IDENTITY
from mathics.core.pattern.base import AtomPattern, ExpressionPattern
from mathics.core.pattern.deferred import DeferredExpressionPattern
from mathics.core.pattern.ordered import OrderedExpressionPattern
from mathics.core.pattern.orderless import OrderlessExpressionPattern
from mathics.core.symbols import Symbol
from mathics.core.systemsymbols import (
    SymbolComplex,
    SymbolCondition,
    SymbolInteger,
    SymbolIntegerQ,
    SymbolList,
    SymbolListQ,
    SymbolNumberQ,
    SymbolPatternTest,
    SymbolRational,
    SymbolReal,
    SymbolString,
    SymbolStringQ,
)


class Specificity(Enum):
    """The result of ``compare_patterns(a, b)``."""

    # They are the same pattern, up to the names of the variables.
    EQUAL = "equal"
    # The relation is not known, or there is not any.
    INCOMPARABLE = "incomparable"
    # The expressions that match `b` are only some of those that match `a`.
    LESS_SPECIFIC = "less specific"
    # The expressions that match `a` are only some of those that match `b`.
    MORE_SPECIFIC = "more specific"

    def reverse(self) -> "Specificity":
        """The result of comparing the patterns in the opposite order."""
        if self is Specificity.MORE_SPECIFIC:
            return Specificity.LESS_SPECIFIC
        if self is Specificity.LESS_SPECIFIC:
            return Specificity.MORE_SPECIFIC
        return self


EQUAL: Final[Specificity] = Specificity.EQUAL
INCOMPARABLE: Final[Specificity] = Specificity.INCOMPARABLE
LESS_SPECIFIC: Final[Specificity] = Specificity.LESS_SPECIFIC
MORE_SPECIFIC: Final[Specificity] = Specificity.MORE_SPECIFIC

# The heads whose expressions are known to satisfy a function used in a
# PatternTest: ``_Complex`` is more specific than ``_?NumberQ``.
_KNOWN_PATTERN_TESTS: Final[dict[Symbol | None, tuple[Symbol, ...] | None]] = {
    None: None,
    SymbolIntegerQ: (SymbolInteger,),
    SymbolListQ: (SymbolList,),
    SymbolNumberQ: (SymbolComplex, SymbolInteger, SymbolRational, SymbolReal),
    SymbolStringQ: (SymbolString,),
}


class _Restriction:
    """
    A restriction that a pattern imposes, apart from its structure: the test
    of a ``Condition`` or the function of a ``PatternTest``.
    """

    __slots__ = ("expr", "kind")

    def __init__(self, kind: Symbol, expr) -> None:
        self.expr = expr
        self.kind = kind

    @property
    def head_symbol(self) -> Symbol | None:
        return self.expr if isinstance(self.expr, Symbol) else None

    def sameQ(self, other: "_Restriction") -> bool:
        return self.kind is other.kind and self.expr.sameQ(other.expr)


def _combine_conditions(
    core: Specificity, tests_a: tuple, tests_b: tuple, core_a=None, core_b=None
):
    """
    The relation of two patterns, given the relation of their patterns
    without conditions and the restrictions of each. The more specific pattern matches anyway, since
    ``NumberQ`` for ``_Complex``, do not count.
    """
    if core is INCOMPARABLE:
        return INCOMPARABLE
    if core is MORE_SPECIFIC and core_a is not None:
        tests_b = tuple(t for t in tests_b if not _is_implied_by(t, core_a))
    elif core is LESS_SPECIFIC and core_b is not None:
        tests_a = tuple(t for t in tests_a if not _is_implied_by(t, core_b))
    a_has_b = all(any(test.sameQ(other) for other in tests_a) for test in tests_b)
    b_has_a = all(any(test.sameQ(other) for other in tests_b) for test in tests_a)
    if core is EQUAL:
        if a_has_b and b_has_a:
            return EQUAL
        if a_has_b:
            return MORE_SPECIFIC
        if b_has_a:
            return LESS_SPECIFIC
        return INCOMPARABLE
    if core is MORE_SPECIFIC:
        return MORE_SPECIFIC if a_has_b else INCOMPARABLE
    return LESS_SPECIFIC if b_has_a else INCOMPARABLE


def _combine_relations(relations: list) -> Specificity:
    """The relation of two patterns, given that of each of their arguments."""
    if INCOMPARABLE in relations:
        return INCOMPARABLE
    more = MORE_SPECIFIC in relations
    less = LESS_SPECIFIC in relations
    if more and less:
        return INCOMPARABLE
    if more:
        return MORE_SPECIFIC
    if less:
        return LESS_SPECIFIC
    return EQUAL


def _compare(a, b, extra_tests_a: tuple = (), extra_tests_b: tuple = ()) -> Specificity:
    core_a, tests_a = strip_conditions(a)
    core_b, tests_b = strip_conditions(b)
    relation, absolute = _compare_without_conditions(core_a, core_b)
    if absolute:
        return relation
    return _combine_conditions(
        relation,
        tests_a + extra_tests_a,
        tests_b + extra_tests_b,
        core_a,
        core_b,
    )


def _compare_blank_with_expression(blank, expression) -> Specificity:
    """
    The specificity of `expression` (an expression pattern) with respect to
    `blank`: it is more specific than ``_``, and than ``_h`` if its head is h.
    """
    target = blank.target_head
    if target is None:
        return MORE_SPECIFIC
    head = expression.head
    if isinstance(head, AtomPattern) and head.atom is target:
        return MORE_SPECIFIC
    return INCOMPARABLE


def _compare_element_pair(x, y) -> Specificity:
    """
    Compare the arguments `x` and `y` that are in the same place in two
    patterns. Two single elements are compared as patterns. The others (a
    sequence, ``Optional``, ``OptionsPattern``, ...) can take different
    numbers of arguments, so they are only accepted if they are the same
    pattern, which makes the arguments around them line up.
    """
    count_x, count_y = x.get_match_count(), y.get_match_count()
    if count_x == (1, 1) and count_y == (1, 1):
        return _compare(x, y)
    core_x, tests_x = strip_conditions(x)
    core_y, tests_y = strip_conditions(y)
    if (
        count_x == count_y
        and core_x.expr.sameQ(core_y.expr)
        and _combine_conditions(EQUAL, tests_x, tests_y) is EQUAL
    ):
        return EQUAL
    return INCOMPARABLE


def _compare_elements(a, b) -> Specificity:
    """
    Compare two expression patterns with the same number of arguments, argument
    by argument.
    """
    relations = [_compare(a.head, b.head)]
    relations.extend(
        _compare_element_pair(x, y) for x, y in zip(a.elements, b.elements)
    )
    return _combine_relations(relations)


def _compare_two_sequences(a, trailing_a, b, trailing_b) -> Specificity:
    """
    Two patterns that end in a sequence. If the sequences are the same,
    compare the head and the arguments before them. Otherwise, one is more
    specific if every list of arguments that it accepts is accepted by the
    other one (see ``_compare_with_sequence()``).
    """
    prefix_a, minimum_a, target_a = trailing_a
    prefix_b, minimum_b, target_b = trailing_b
    if len(prefix_a) == len(prefix_b) and (minimum_a, target_a) == (
        minimum_b,
        target_b,
    ):
        relations = [_compare(a.head, b.head)]
        relations.extend(_compare(x, y) for x, y in zip(prefix_a, prefix_b))
        return _combine_relations(relations)

    a_in_b = _compare_with_sequence(a, b, trailing_b) is MORE_SPECIFIC
    b_in_a = _compare_with_sequence(b, a, trailing_a) is MORE_SPECIFIC
    if a_in_b and not b_in_a:
        return MORE_SPECIFIC
    if b_in_a and not a_in_b:
        return LESS_SPECIFIC
    return INCOMPARABLE


def _compare_with_sequence(expression, sequence, trailing) -> Specificity:
    """
    The specificity of the expression pattern `expression` with respect to
    `sequence`, a pattern with a sequence at the end, like ``f[x_, y___]``
    (`trailing` is ``_trailing_sequence(sequence)``): it is more specific if
    they have the same head, their first arguments are as specific as those of
    `sequence`, and the rest of them are accepted by its sequence.

    The rest are accepted if `sequence` has no head restriction and they have
    at least as many arguments as the sequence needs, even with ``Optional``
    or ``OptionsPattern`` arguments; or, with a head restriction
    (``f[x__Integer]``), if they are a fixed number of ``_Integer`` or
    integers.
    """
    prefix, minimum, target = trailing
    if _compare(expression.head, sequence.head) is not EQUAL:
        return INCOMPARABLE
    elements = expression.elements
    if len(elements) < len(prefix):
        return INCOMPARABLE
    for mine, theirs in zip(elements, prefix):
        if mine.get_match_count() != (1, 1):
            return INCOMPARABLE
        if _compare(mine, theirs) not in (MORE_SPECIFIC, EQUAL):
            return INCOMPARABLE
    rest = elements[len(prefix) :]
    if target is None:
        needed = _minimum_arguments(rest)
        if needed is not None and needed >= minimum:
            return MORE_SPECIFIC
        return INCOMPARABLE
    if all(element.get_match_count() == (1, 1) for element in rest) and _fits_sequence(
        rest, minimum, target
    ):
        return MORE_SPECIFIC
    return INCOMPARABLE


def _compare_without_conditions(a, b) -> tuple:
    """
    Compare two patterns, without conditions around them. The second value is
    True if the answer holds whatever conditions there are in the elements,
    as for a literal and a pattern that is not literal.
    """
    a_literal, b_literal = _is_literal(a), _is_literal(b)
    if a_literal and b_literal:
        return (EQUAL if a.expr.sameQ(b.expr) else INCOMPARABLE), False
    if a_literal:
        return MORE_SPECIFIC, True
    if b_literal:
        return LESS_SPECIFIC, True

    if _is_blank(a) and _is_blank(b):
        head_a, head_b = a.target_head, b.target_head
        if head_a is head_b:
            return EQUAL, False
        if head_b is None:
            return MORE_SPECIFIC, False
        if head_a is None:
            return LESS_SPECIFIC, False
        return INCOMPARABLE, False

    # ``_`` accepts anything, so a pattern for a single element that is not
    # itself a blank (``_?test``, ``_Integer | _Real``, ``f[_]``, ...) is
    # more specific than it.
    if _is_untyped_blank(a) and _is_single_non_blank(b):
        return LESS_SPECIFIC, False
    if _is_untyped_blank(b) and _is_single_non_blank(a):
        return MORE_SPECIFIC, False

    if _is_blank(a) and isinstance(b, ExpressionPattern):
        return _compare_blank_with_expression(a, b).reverse(), False
    if _is_blank(b) and isinstance(a, ExpressionPattern):
        return _compare_blank_with_expression(b, a), False

    sequence_a, sequence_b = _trailing_sequence(a), _trailing_sequence(b)
    if sequence_a is not None and sequence_b is not None:
        return _compare_two_sequences(a, sequence_a, b, sequence_b), False
    if _plain_expression(a) and sequence_b is not None:
        return _compare_with_sequence(a, b, sequence_b), False
    if _plain_expression(b) and sequence_a is not None:
        return _compare_with_sequence(b, a, sequence_a).reverse(), False

    if _plain_expression(a) and _plain_expression(b):
        if len(a.elements) != len(b.elements):
            return INCOMPARABLE, False
        return _compare_elements(a, b), False

    if a.expr.sameQ(b.expr):
        return EQUAL, False
    return INCOMPARABLE, False


def _discriminators_compatible(a: tuple | None, b: tuple | None) -> bool:
    if a is None or b is None:
        return True
    kind_a, key_a, head_a = a
    kind_b, key_b, head_b = b
    if kind_a == "lit" and kind_b == "lit":
        return key_a == key_b
    if head_a is None or head_b is None:
        return True
    return head_a == head_b


def _fits_sequence(elements, minimum: int, target) -> bool:
    """
    True if every list of arguments matched by the single elements `elements`
    is matched by a sequence of at least `minimum` elements of head `target`
    (anything if it is None).
    """
    if len(elements) < minimum:
        return False
    if target is None:
        return True
    for element in elements:
        core, _ = strip_conditions(element)
        if _is_blank(core) and core.target_head is target:
            continue
        if isinstance(core, AtomPattern) and core.atom.get_head() is target:
            continue
        # An expression with head `target`: f[...] for `__f`.
        if (
            isinstance(core, ExpressionPattern)
            and isinstance(core.head, AtomPattern)
            and core.head.atom is target
        ):
            continue
        return False
    return True


def _fixed_arity_core(pattern) -> bool:
    """A `_plain_expression` all of whose arguments are single elements."""
    if not _plain_expression(pattern):
        return False
    for element in pattern.elements:
        core, _ = strip_conditions(element)
        if element.get_match_count() != (1, 1) or core.get_match_count() != (1, 1):
            return False
    return True


def _fixed_arity_expression(pattern) -> bool:
    """
    True for an ordered expression pattern whose arguments are all single
    elements, and whose head is neither Flat nor OneIdentity.
    """
    if type(pattern) is not OrderedExpressionPattern:
        return False
    if pattern.attributes & (A_FLAT | A_ONE_IDENTITY):
        return False
    for element in pattern.elements:
        core, _ = strip_conditions(element)
        if element.get_match_count() != (1, 1) or core.get_match_count() != (1, 1):
            return False
    return True


def repeats_variables(pattern) -> bool:
    """``_has_repeated_variables()``, kept in the pattern."""
    try:
        return pattern._specificity_repeated
    except AttributeError:
        pass
    result = _has_repeated_variables(pattern)
    try:
        pattern._specificity_repeated = result
    except AttributeError:
        pass
    return result


def _has_repeated_variables(pattern) -> bool:
    """True if some variable name occurs more than once in `pattern`."""
    names: list = []

    def walk(sub):
        if _is_named(sub):
            names.append(sub.varname)
            walk(sub.pattern)
        elif _is_condition(sub):
            walk(sub.pattern)
        elif isinstance(sub, ExpressionPattern) or _plain_expression(sub):
            walk(sub.head)
            for element in sub.elements:
                walk(element)
        else:
            # Other patterns may contain variables too (Alternatives,
            # Optional, ...). What they hold may be in several attributes
            # that share the same parts: use the first one found.
            inner = getattr(sub, "pattern", None)
            if inner is not None:
                walk(inner)
                return
            for attribute in ("alternatives", "elements"):
                children = getattr(sub, attribute, None)
                if children:
                    for child in children:
                        walk(child)
                    return

    walk(pattern)
    return len(names) != len(set(names))


# FIXME: remove this. Callers should be using Symbol, not str.
def _head_name(head) -> str | None:
    return head.name if isinstance(head, Symbol) else None


def _implies_repetitions(groups: list, others: list) -> bool:
    """
    True if the arguments that must be the same according to `others` must also
    be the same according to `groups` (see ``_repeated_positions()``).
    """
    return all(any(other <= group for group in groups) for other in others)


def _is_blank(pattern) -> bool:
    from mathics.builtin.patterns.basic import Blank

    return type(pattern) is Blank


def _is_condition(pattern) -> bool:
    expr = getattr(pattern, "expr", None)
    return (
        expr is not None
        and getattr(pattern, "test", None) is not None
        and getattr(pattern, "pattern", None) is not None
        and expr.has_form(SymbolCondition, 2)
    )


def _is_implied_by(restriction: _Restriction, core) -> bool:
    """True if every expression matched by `core` passes `restriction`."""
    if restriction.kind is not SymbolPatternTest or not isinstance(
        restriction.expr, Symbol
    ):
        return False
    heads = _KNOWN_PATTERN_TESTS.get(restriction.head_symbol)
    if heads is None or not _is_blank(core):
        return False
    target = core.target_head
    return target is not None and target in heads


def _is_literal(pattern) -> bool:
    if isinstance(pattern, AtomPattern):
        return True
    return type(pattern) is OrderedExpressionPattern and pattern.isliteral


def _is_named(pattern) -> bool:
    """True for ``Pattern[name, p]``, the pattern ``name_...``"""
    return hasattr(pattern, "varname") and getattr(pattern, "pattern", None) is not None


def _is_pattern_test(pattern) -> bool:
    expr = getattr(pattern, "expr", None)
    return (
        expr is not None
        and getattr(pattern, "test", None) is not None
        and getattr(pattern, "pattern", None) is not None
        and expr.get_head() is SymbolPatternTest
    )


def _is_single_non_blank(pattern) -> bool:
    return not _is_blank(pattern) and pattern.get_match_count() == (1, 1)


def _is_untyped_blank(pattern) -> bool:
    return _is_blank(pattern) and pattern.target_head is None


def _minimum_arguments(elements) -> int | None:
    """The least number of arguments of a list of element patterns."""
    total = 0
    for element in elements:
        count = element.get_match_count()
        if not isinstance(count, tuple) or not isinstance(count[0], int):
            return None
        total += count[0]
    return total


def _plain_expression(pattern) -> bool:
    """
    An ordered, orderless or deferred expression pattern, whatever the
    attributes of its head. Two patterns with the same head have the same attributes, so
    comparing what they accept argument by argument is right for both.
    """
    return type(pattern) in (
        OrderedExpressionPattern,
        OrderlessExpressionPattern,
        # Built before the attributes of the head were known, as the patterns
        # of the builtin rules; they are compared by their structure.
        DeferredExpressionPattern,
    )


def _repeated_positions(pattern) -> list | None:
    """
    For each variable that is repeated in `pattern`, the set of the positions
    where it is; ``[{(0,), (1, 0)}]`` for ``f[x_, g[x_]]``. None if a repeated
    variable is inside a pattern whose parts do not have a fixed position in
    the expression, like ``Alternatives`` or ``Optional``.
    """
    positions: dict = {}
    # Variables inside other kinds of patterns.
    unknown: set = set()

    def walk(sub, position: tuple | None) -> None:
        if _is_named(sub):
            if position is None:
                unknown.add(sub.varname)
            positions.setdefault(sub.varname, []).append(position)
            walk(sub.pattern, position)
        elif _is_condition(sub) or _is_pattern_test(sub):
            walk(sub.pattern, position)
        elif isinstance(sub, ExpressionPattern) or _plain_expression(sub):
            for index, element in enumerate((sub.head, *sub.elements)):
                walk(element, None if position is None else position + (index - 1,))
        else:
            inner = getattr(sub, "pattern", None)
            if inner is not None:
                walk(inner, None)
                return
            for attribute in ("alternatives", "elements"):
                children = getattr(sub, attribute, None)
                if children:
                    for child in children:
                        walk(child, None)
                    return

    walk(pattern, ())
    repeated = {name: found for name, found in positions.items() if len(found) > 1}
    if unknown & repeated.keys():
        return None
    return [frozenset(found) for found in repeated.values()]


def _trailing_sequence(pattern) -> tuple | None:
    """
    If `pattern` is an expression pattern whose last argument is a ``__`` or
    ``___`` (possibly with a head, as in ``__h``) and the other ones are
    single elements, return ``(the other arguments, minimum number of elements
    of the sequence, head of the sequence or None)``. Otherwise, None.
    """
    from mathics.builtin.patterns.basic import BlankNullSequence, BlankSequence

    if not _plain_expression(pattern) or not pattern.elements:
        return None
    *prefix, last = pattern.elements
    core, _ = strip_conditions(last)
    if not isinstance(core, (BlankSequence, BlankNullSequence)):
        return None
    for element in prefix:
        if element.get_match_count() != (1, 1):
            return None
    return prefix, core.get_match_count()[0], core.target_head


def compare_patterns(a, b, extra_tests_a: tuple = (), extra_tests_b: tuple = ()):
    """
    Compare the specificity of the patterns `a` and `b` (``BasePattern``
    objects): ``MORE_SPECIFIC`` if `a` is more specific than `b`,
    ``LESS_SPECIFIC`` if it is less specific, ``EQUAL`` if they are the same up
    to the names of their variables, and ``INCOMPARABLE`` otherwise,
    including when it is not known. See the module docstring.

    `extra_tests_a` and `extra_tests_b` are conditions that are imposed on `a`
    and `b` from outside the patterns (see ``rhs_tests()``).
    """
    relation = _compare(a, b, extra_tests_a, extra_tests_b)
    if relation is INCOMPARABLE or not (repeats_variables(a) or repeats_variables(b)):
        return relation
    if is_literal_pattern(a) or is_literal_pattern(b) or a.expr.sameQ(b.expr):
        return relation

    groups_a, groups_b = _repeated_positions(a), _repeated_positions(b)
    if groups_a is None or groups_b is None:
        return INCOMPARABLE
    a_has_b = _implies_repetitions(groups_a, groups_b)
    b_has_a = _implies_repetitions(groups_b, groups_a)
    if relation is EQUAL:
        if a_has_b and b_has_a:
            return EQUAL
        if a_has_b:
            return MORE_SPECIFIC
        return LESS_SPECIFIC if b_has_a else INCOMPARABLE
    if relation is MORE_SPECIFIC:
        return MORE_SPECIFIC if a_has_b else INCOMPARABLE
    return LESS_SPECIFIC if b_has_a else INCOMPARABLE


def compatible(a: tuple | None, b: tuple | None) -> bool:
    """
    False if the signatures `a` and `b` (see ``signature()``) show that no
    expression matches both patterns.
    """
    if a is None or b is None:
        return True
    if a[0] != b[0] or a[1] != b[1]:
        return False
    return all(_discriminators_compatible(x, y) for x, y in zip(a[2], b[2]))


def element_discriminator(element) -> tuple | None:
    """
    What a pattern for one argument says about the arguments that it matches,
    in a way that is cheap to compare: ``("lit", key, head name)`` if it only
    matches the literal with that ``literal_key``, ``("head", None, head name)``
    if it only matches expressions with that head, and None if nothing is
    known (``_``, ``f[x_]`` with an unknown head, ``Alternatives``, ...).
    Restrictions (``Condition``, ``PatternTest``) only narrow what matches, so
    they are ignored.
    """
    from mathics.core.definitions import literal_key

    core, _ = strip_conditions(element)
    if isinstance(core, AtomPattern):
        return "lit", literal_key(core.atom), _head_name(core.atom.get_head())
    if type(core) is OrderedExpressionPattern:
        if core.isliteral:
            return "lit", literal_key(core.expr), _head_name(core.expr.get_head())
        head = core.head
        if (
            not core.attributes & (A_FLAT | A_ONE_IDENTITY)
            and isinstance(head, AtomPattern)
            and isinstance(head.atom, Symbol)
        ):
            return "head", None, head.atom.name
        return None
    if _is_blank(core) and core.target_head is not None:
        return "head", None, core.target_head.name
    return None


class SignatureIndex:
    """
    The rules whose signatures (see ``signature()``) have the same head and
    number of arguments, indexed by the discriminators of their arguments, to
    find the ones that are ``compatible()`` with a signature without looking at
    all of them.

    For each argument it keeps the rules that only match that literal, those
    that only match expressions with a head, the literals by the head they
    have, and the rules for which nothing is known about that argument.
    """

    __slots__ = ("rules", "arguments")

    def __init__(self, arity: int) -> None:
        self.rules: list = []
        # For each argument: (literals by key, heads by name, literals by
        # head name, unknown).
        self.arguments: list[tuple[dict, dict, dict, list]] = [
            ({}, {}, {}, []) for _ in range(arity)
        ]

    @staticmethod
    def _discard(bucket: list | None, rule) -> None:
        if bucket is None:
            return
        for position, existing in enumerate(bucket):
            if existing is rule:
                del bucket[position]
                return

    def add(self, rule, kinds: tuple) -> None:
        self.rules.append(rule)
        for (literals, heads, literals_by_head, unknown), kind in zip(
            self.arguments, kinds
        ):
            if kind is None or (kind[0] == "lit" and kind[2] is None):
                unknown.append(rule)
            elif kind[0] == "lit":
                literals.setdefault(kind[1], []).append(rule)
                literals_by_head.setdefault(kind[2], []).append(rule)
            else:
                heads.setdefault(kind[2], []).append(rule)

    def remove(self, rule, kinds: tuple) -> None:
        self._discard(self.rules, rule)
        for (literals, heads, literals_by_head, unknown), kind in zip(
            self.arguments, kinds
        ):
            if kind is None or (kind[0] == "lit" and kind[2] is None):
                self._discard(unknown, rule)
            elif kind[0] == "lit":
                self._discard(literals.get(kind[1]), rule)
                self._discard(literals_by_head.get(kind[2]), rule)
            else:
                self._discard(heads.get(kind[2]), rule)

    def candidates(self, kinds: tuple) -> list:
        """
        The rules that may be compatible with a signature that has the
        discriminators `kinds`: all of the compatible ones and maybe more.
        It is made with the argument that leaves the fewest. Do not change it.
        """
        best, best_size = None, len(self.rules)
        for argument, kind in enumerate(kinds):
            if kind is None or kind[2] is None:
                continue
            literals, heads, literals_by_head, unknown = self.arguments[argument]
            if kind[0] == "lit":
                parts = (literals.get(kind[1]), heads.get(kind[2]), unknown)
            else:
                parts = (heads.get(kind[2]), literals_by_head.get(kind[2]), unknown)
            size = sum(len(part) for part in parts if part)
            if size < best_size:
                best, best_size = parts, size
        if best is None:
            return self.rules
        return [rule for part in best if part for rule in part]


def is_literal_pattern(pattern) -> bool:
    """True if `pattern`, without its conditions, is a literal."""
    core, _ = strip_conditions(pattern)
    return _is_literal(core)


def overlap_key(pattern) -> tuple | None:
    """
    A hashable key such that patterns with different keys, none of them None,
    can not match the same expression. None means that nothing is known:
    the pattern may overlap with any other.
    """
    core, _ = strip_conditions(pattern)
    if isinstance(core, AtomPattern):
        return ("atom",)
    if _fixed_arity_expression(core):
        head = core.head
        if isinstance(head, AtomPattern) and isinstance(head.atom, Symbol):
            return head.atom.name, len(core.elements)
    return None


def rhs_tests(rule) -> tuple:
    """
    The tests of the ``Condition``s in the right-hand side of `rule`, as in
    ``f[x_] := value /; test``. For the specificity of a rule they count as
    conditions of its pattern.
    """
    replace = getattr(rule, "replace", None)
    if replace is None:
        return ()
    from mathics.core.definitions import rhs_conditions

    return tuple(
        _Restriction(SymbolCondition, test) for test in rhs_conditions(replace)
    )


def signature(pattern) -> tuple | None:
    """
    ``(head name, number of arguments, discriminators)`` for a pattern that
    only matches expressions with that Symbol as head, that number of
    arguments, and arguments as the discriminators (see
    ``element_discriminator()``) say. None for other patterns.
    Patterns with a different signature that is not ``compatible()`` can not
    match the same expression. The result is kept in the pattern.
    """
    try:
        return pattern._specificity_signature
    except AttributeError:
        pass
    key = overlap_key(pattern)
    result = None
    if key is not None and key != ("atom",):
        core, _ = strip_conditions(pattern)
        result = (
            key[0],
            key[1],
            tuple(element_discriminator(element) for element in core.elements),
        )
    try:
        pattern._specificity_signature = result
    except AttributeError:
        pass
    return result


def strip_conditions(pattern) -> tuple:
    """
    The pattern without the ``Condition``s and ``PatternTest``s around it, and
    their restrictions as a tuple.
    """
    try:
        return pattern._specificity_stripped
    except AttributeError:
        pass
    original = pattern
    tests = []
    while True:
        if _is_condition(pattern):
            tests.append(_Restriction(SymbolCondition, pattern.test))
            pattern = pattern.pattern
        elif _is_pattern_test(pattern):
            tests.append(_Restriction(SymbolPatternTest, pattern.test))
            pattern = pattern.pattern
        elif _is_named(pattern):
            pattern = pattern.pattern
        else:
            result = pattern, tuple(tests)
            break
    # Patterns do not change, and they are compared many times.
    try:
        original._specificity_stripped = result
    except AttributeError:
        pass
    return result

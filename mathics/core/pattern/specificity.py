"""
How specific a pattern is, compared with another one.

A pattern ``P`` is *more specific* than a pattern ``Q`` when the expressions
that match ``P`` are only some of those that match ``Q``. As in Mathematica,
a rule with a more specific pattern is tried before one with a less
specific pattern. This relation is only a *partial* order: for example,
``A[x_Integer]`` and ``A[x_Integer, y_Real]`` can not be compared, and
neither can ``A[x_] /; x > 0`` and ``A[x_] /; x < 5``.

``compare_patterns()`` decides the relation in a few cases that are easy to
check, and answers ``INCOMPARABLE`` in every other one. That is the safe answer:
when the specificity of two rules is not known, the one defined first
is tried first.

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

Patterns with a variable repeated (``f[x_, x_]``), other sequences, ``Optional``,
``Alternatives``, ``PatternTest``, ``Except``, ``Repeated``, Flat, OneIdentity
and other patterns that are not recognized, are compared
only for being the same expression.
"""

from enum import Enum
from typing import Optional

from mathics.core.attributes import A_FLAT, A_ONE_IDENTITY
from mathics.core.pattern.base import AtomPattern, ExpressionPattern
from mathics.core.pattern.deferred import DeferredExpressionPattern
from mathics.core.pattern.ordered import OrderedExpressionPattern
from mathics.core.pattern.orderless import OrderlessExpressionPattern
from mathics.core.symbols import Symbol
from mathics.core.systemsymbols import SymbolCondition


class Specificity(Enum):
    """The result of ``compare_patterns(a, b)``."""

    # The expressions that match `a` are only some of those that match `b`.
    MORE_SPECIFIC = "more specific"
    # The expressions that match `b` are only some of those that match `a`.
    LESS_SPECIFIC = "less specific"
    # They are the same pattern, up to the names of the variables.
    EQUAL = "equal"
    # The relation is not known, or there is not any.
    INCOMPARABLE = "incomparable"

    def reverse(self) -> "Specificity":
        """The result of comparing the patterns in the opposite order."""
        if self is Specificity.MORE_SPECIFIC:
            return Specificity.LESS_SPECIFIC
        if self is Specificity.LESS_SPECIFIC:
            return Specificity.MORE_SPECIFIC
        return self


MORE_SPECIFIC = Specificity.MORE_SPECIFIC
LESS_SPECIFIC = Specificity.LESS_SPECIFIC
EQUAL = Specificity.EQUAL
INCOMPARABLE = Specificity.INCOMPARABLE


def _is_condition(pattern) -> bool:
    expr = getattr(pattern, "expr", None)
    return (
        expr is not None
        and getattr(pattern, "test", None) is not None
        and getattr(pattern, "pattern", None) is not None
        and expr.has_form(SymbolCondition, 2)
    )


def _is_named(pattern) -> bool:
    """True for ``Pattern[name, p]``, the pattern ``name_...``"""
    return hasattr(pattern, "varname") and getattr(pattern, "pattern", None) is not None


def strip_conditions(pattern) -> tuple:
    """
    The pattern without the ``Condition``s around it, and the tests of those
    conditions as a tuple.
    """
    tests = []
    while True:
        if _is_condition(pattern):
            tests.append(pattern.test)
            pattern = pattern.pattern
        elif _is_named(pattern):
            pattern = pattern.pattern
        else:
            return pattern, tuple(tests)


def _is_blank(pattern) -> bool:
    from mathics.builtin.patterns.basic import Blank

    return type(pattern) is Blank


def _is_untyped_blank(pattern) -> bool:
    return _is_blank(pattern) and pattern.target_head is None


def _is_single_non_blank(pattern) -> bool:
    return not _is_blank(pattern) and pattern.get_match_count() == (1, 1)


def _has_repeated_variables(pattern) -> bool:
    """True if some variable name occurs more than once in `pattern`."""
    names: list = []

    def walk(sub):
        if _is_named(sub):
            names.append(sub.varname)
            walk(sub.pattern)
        elif _is_condition(sub):
            walk(sub.pattern)
        elif isinstance(sub, ExpressionPattern):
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


def _is_literal(pattern) -> bool:
    if isinstance(pattern, AtomPattern):
        return True
    return type(pattern) is OrderedExpressionPattern and pattern.isliteral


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


def overlap_key(pattern) -> Optional[tuple]:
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


def is_literal_pattern(pattern) -> bool:
    """True if `pattern`, without its conditions, is a literal."""
    core, _ = strip_conditions(pattern)
    return _is_literal(core)


def _combine_conditions(core: Specificity, tests_a: tuple, tests_b: tuple):
    """
    The relation of two patterns, given the relation of their patterns
    without conditions and the conditions of each.
    """
    if core is INCOMPARABLE:
        return INCOMPARABLE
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


def _trailing_sequence(pattern) -> Optional[tuple]:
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


def _minimum_arguments(elements) -> Optional[int]:
    """The least number of arguments of a list of element patterns."""
    total = 0
    for element in elements:
        count = element.get_match_count()
        if not isinstance(count, tuple) or not isinstance(count[0], int):
            return None
        total += count[0]
    return total


def _compare_with_sequence(expression, sequence, trailing) -> Specificity:
    """
    The specificity of the expression pattern `expression` with respect to
    `sequence`, a pattern with a sequence at the end, like ``f[x_, y___]``
    (`trailing` is ``_trailing_sequence(sequence)``): it is more specific if
    they have the same head, its first arguments are as specific as those of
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


def _compare(a, b, extra_tests_a: tuple = (), extra_tests_b: tuple = ()) -> Specificity:
    core_a, tests_a = strip_conditions(a)
    core_b, tests_b = strip_conditions(b)
    relation, absolute = _compare_without_conditions(core_a, core_b)
    if absolute:
        return relation
    return _combine_conditions(
        relation, tests_a + extra_tests_a, tests_b + extra_tests_b
    )


def rhs_tests(rule) -> tuple:
    """
    The tests of the ``Condition``s in the right-hand side of `rule`, as in
    ``f[x_] := value /; test``. For the specificity of a rule they count as
    conditions of its pattern.
    """
    tests = []
    replace = getattr(rule, "replace", None)
    while replace is not None and replace.has_form(SymbolCondition, 2):
        tests.append(replace.elements[1])
        replace = replace.elements[0]
    return tuple(tests)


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
    if _has_repeated_variables(a) or _has_repeated_variables(b):
        return EQUAL if a.expr.sameQ(b.expr) else INCOMPARABLE
    return _compare(a, b, extra_tests_a, extra_tests_b)

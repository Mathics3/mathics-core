# cython: language_level=3
# cython: profile=False
# -*- coding: utf-8 -*-
"""
Non-Orderless ExpressionPatterns

Specialized ExpressionPatterns for the case of expressions with a head
that do not have the Orderless attribute.

"""

from typing import Callable, Optional, Tuple, Union

from mathics.core.attributes import A_FLAT, A_ONE_IDENTITY, A_ORDERLESS
from mathics.core.element import BaseElement
from mathics.core.evaluation import Evaluation
from mathics.core.expression import Expression
from mathics.core.interrupt import TimeoutInterrupt
from mathics.core.util import subranges

from .base import (
    NOT_SIMPLE,
    BasePattern,
    ExpressionPattern,
    StopGenerator_ExpressionPattern_match,
    SymbolPattern,
)
from .common import match_expression_with_one_identity


def _is_association(expression) -> bool:
    """
    True if `expression` is an Association. mathics.core.atoms.associations
    can not be imported at the top of this module (circular import), so
    it is imported when first needed.
    """
    global _Association
    if _Association is None:
        from mathics.core.atoms.associations import Association

        _Association = Association
    return isinstance(expression, _Association)


_Association: type | None = None


def basic_match_expression(
    self: ExpressionPattern, expression: Expression, parms: dict
):
    """
    Try to match a pattern with an expression
    """
    # don't do this here, as self.get_pre_choices changes the
    # ordering of the elements!
    # if self.elements:
    #    next_element = self.elements[0]
    #    next_elements = self.elements[1:]
    yield_func: Callable = parms["yield_func"]
    vars_dict: dict = parms["vars_dict"]
    evaluation: Evaluation = parms["evaluation"]
    attributes: int = parms["attributes"]
    fully: bool = parms["fully"]

    def yield_choice(pre_vars):
        next_element = self.elements[0]
        next_elements = self.elements[1:]

        # "leading_blanks" below handles expressions with leading Blanks H[x_, y_, ...]
        # much more efficiently by not calling get_match_candidates_count() on elements
        # that have already been matched with one of the leading Blanks. this approach
        # is only valid for Expressions that are not Orderless (as with Orderless, the
        # concept of leading items does not exist).
        #
        # simple performance test case:
        #
        # f[x_, {a__, b_}] = 0;
        # f[x_, y_] := y + Total[x];
        # First[Timing[f[Range[5000], 1]]]"
        #
        # without "leading_blanks", Range[5000] will be tested against {a__, b_} in a
        # call to get_match_candidates_count(), which is slow.
        #
        # With Flat, a pattern element whose match count is (1, 1) can still take
        # several elements (x_ in f[x_, z] matches f[x, y] in f[x, y, z]), so the
        # elements can not be paired one by one there either.

        unmatched_elements = expression.elements
        leading_blanks = not (A_ORDERLESS | A_FLAT) & attributes

        for element in self.elements:
            match_count = element.get_match_count()

            if leading_blanks:
                if tuple(match_count) == (
                    1,
                    1,
                ):  # Blank? (i.e. length exactly 1?)
                    if not unmatched_elements:
                        raise StopGenerator_ExpressionPattern_match()
                    if not element.does_match(
                        unmatched_elements[0],
                        {"evaluation": evaluation, "vars_dict": pre_vars},
                    ):
                        raise StopGenerator_ExpressionPattern_match()
                    unmatched_elements = unmatched_elements[1:]
                else:
                    leading_blanks = False

            if not leading_blanks:
                candidates = element.get_match_candidates_count(
                    unmatched_elements,
                    {
                        "expression": expression,
                        "attributes": attributes,
                        "vars_dict": pre_vars,
                        "evaluation": evaluation,
                    },
                )
                if candidates < match_count[0]:
                    raise StopGenerator_ExpressionPattern_match()

        # for new_vars, rest in self.match_element(    # nopep8
        #    self.elements[0], self.elements[1:], ([], expression.elements),
        #    pre_vars, expression, attributes, evaluation, first=True,
        #    fully=fully, element_count=len(self.elements)):
        # def yield_element(new_vars, rest):
        #    yield_func(new_vars, rest)
        self.match_element(
            element=next_element,
            pattern_context={
                "yield_func": yield_func,
                "rest_elements": tuple(next_elements),
                "rest_expression": ([], expression.elements),
                "vars_dict": pre_vars,
                "expression": expression,
                "attributes": attributes,
                "evaluation": evaluation,
                "first": True,
                "fully": fully,
                "element_count": len(self.elements),
                "element_index": 0,
            },
        )

    # for head_vars, _ in self.head.match(expression.get_head(), vars,
    # evaluation):
    def yield_head(head_vars, _):
        if self.elements:
            # pre_choices = self.get_pre_choices(
            #    expression, attributes, head_vars)
            # for pre_vars in pre_choices:

            self.get_pre_choices(
                self,
                expression,
                {
                    "yield_choice": yield_choice,
                    "attributes": attributes,
                    "vars_dict": head_vars,
                    "evaluation": evaluation,
                },
            )
        else:
            if not expression.elements:
                yield_func(head_vars, None)
            else:
                return

    self.head.match(
        expression.get_head(),
        {
            "yield_func": yield_head,
            "vars_dict": vars_dict,
            "evaluation": evaluation,
        },
    )


def _unwrap_unconstrained_blank_sequence(element: "BasePattern"):
    """
    If `element` is an untyped BlankSequence[]/BlankNullSequence[] -- bare
    (___, __) or wrapped in a plain Pattern[name, ...] (a_, a__, a___) with
    no type restriction, no Condition, no PatternTest -- return the inner
    Blank*Sequence* pattern object. Otherwise return None.

    Used by match_element's literal-lookahead fast path (see there): only
    triggers on exactly this narrow, easy-to-verify shape, so anything
    wrapped in additional constraints (a Condition that might depend on
    exactly which elements got captured, a type restriction that might
    reject some candidates, etc.) safely falls through to the regular
    subranges()-based search instead.
    """
    from mathics.builtin.patterns.basic import BlankNullSequence, BlankSequence
    from mathics.builtin.patterns.composite import Pattern

    inner = element.pattern if isinstance(element, Pattern) else element
    if isinstance(inner, (BlankSequence, BlankNullSequence)) and not inner.target_head:
        return inner
    return None


def _leading_literal_split_points(
    element: "BasePattern",
    rest_elements: tuple,
    candidates: tuple,
    set_lengths: Tuple[int, Optional[int]],
    evaluation: Evaluation,
    vars_dict: dict,
):
    """
    Fast path for `match_element`'s non-Orderless branch: when the current
    element is an unconstrained BlankSequence/BlankNullSequence (see
    `_unwrap_unconstrained_blank_sequence`) and it is immediately followed
    by a literal pattern element (a plain value, no wildcards), only ONE
    thing can make any given trial length succeed: the literal must be
    found at the position right after the block ends -- matching any other
    length is guaranteed to fail as soon as the literal element is tried
    next (AtomPattern.match does an exact `sameQ`/identity check against a
    single candidate). The regular subranges()-based search doesn't know
    this and blindly tries every length from `set_lengths[1]` (or the end
    of `candidates`) down to `set_lengths[0]`, which costs O(n) per element
    and, chained across a backtracking search, O(n^2) overall.

    Returns a list of valid block lengths (positions of the literal in
    `candidates`, filtered to respect `set_lengths`), in the same
    trial-order subranges() would have used, or None if the fast path
    doesn't apply here (caller should fall back to subranges()).
    """
    if not rest_elements or not getattr(rest_elements[0], "isliteral", False):
        return None
    if _unwrap_unconstrained_blank_sequence(element) is None:
        return None

    min_len, max_len = set_lengths
    # This fast path only targets the common, unbounded case. A bounded
    # max_len can hit subranges()'s own [0, 1] -> [1, 0] quirk (see
    # util.subranges); rather than replicate that here too, just fall
    # back to the regular search in that case.
    if max_len is not None:
        return None

    literal_element = rest_elements[0]
    pattern_context = {"evaluation": evaluation, "vars_dict": vars_dict}
    positions = [
        i
        for i, candidate in enumerate(candidates)
        if i >= min_len and literal_element.does_match(candidate, pattern_context)
    ]
    return positions


def get_pre_choices_with_order(
    pat: ExpressionPattern, expression: Expression, pattern_context
):
    """
    Yield pre choices for expressions without
    the attribute Orderless.

    In this case, all we have to do is to call
    the parameter `yield_choice` with the collected
    var_dict.
    """
    pattern_context["yield_choice"](pattern_context["vars_dict"])


# --- Ordered/Orderless/Deferred class split ---
#
# ExpressionPattern is a virtual base class for these three subclasses.
# OrderlessExpressionPattern and OrderedExpressionPattern classes
# implement patterns when we have access to the attributes of the Head
# element, and the Orderless attribute is or not set for it.
# This attribute defines the principal branches on how pattern matching
# happends.
# Initially, when the Definitions object is not already populated,
# we do not have access to the Pattern attributes. We handle this case
# using the DeferredExpressionPattern. When the evaluation tries to
# use these patterns to check if they match with an expression, the
# attributes becomes available. Then, DeferredExpressionPattern
# delegates on the right object class (Ordered/Orderless) according
# to the available attribute. After the first evaluation, delegation
# becomes permanent.
class OrderedExpressionPattern(ExpressionPattern):
    """
    ExpressionPattern for a head known NOT to have the Orderless
    attribute. Only constructed via make_expression_pattern() /
    DeferredExpressionPattern, where `attributes` is already known.

    No method overrides needed: ExpressionPattern's own
    `_yield_sequence_wrappings`/`_regular_match_element_sets` already
    implement the non-Orderless behavior (see class-split note above).
    """

    get_pre_choices = staticmethod(get_pre_choices_with_order)

    # Shape used by may_match(), computed when first needed:
    # (head Symbol or None, minimum and maximum number of elements or None,
    # whether each element pattern takes exactly one element).
    _shape: Optional[tuple] = None

    def may_match(self, expression: BaseElement) -> bool:
        """
        See BasePattern.may_match. The head, the number of elements and,
        when every element pattern takes exactly one element, the elements
        themselves are compared.  Patterns with Flat or OneIdentity heads
        and literal patterns are not looked at.
        """
        shape = self._shape
        if shape is None:
            shape = self._shape = self._compute_shape()
        if shape is False:
            return True
        if not isinstance(expression, Expression):
            # An Association is matched through the expression it wraps.
            return type(expression).__name__ == "Association"
        head, min_count, max_count, fixed = shape
        if head is not None and expression.head is not head:
            return False
        elements = expression.elements
        count = len(elements)
        if count < min_count or (max_count is not None and count > max_count):
            return False
        if fixed:
            for pattern, element in zip(self.elements, elements):
                if not pattern.may_match(element):
                    return False
        return True

    # Plan used by simple_match(), computed when first needed: False
    # or (head, ((variable name or None, target head or None, symbol or None),
    # ...)), one item for each element pattern.
    _simple_plan = None

    def _compute_simple_plan(self):
        from mathics.builtin.patterns.basic import Blank
        from mathics.builtin.patterns.composite import Pattern

        if (
            self.isliteral
            or (A_FLAT | A_ONE_IDENTITY | A_ORDERLESS) & self.attributes
            or type(self.head) is not SymbolPattern
        ):
            return False
        plan = []
        for element in self.elements:
            kind = type(element)
            if kind is SymbolPattern:
                plan.append((None, None, element.atom))
                continue
            name = None
            if kind is Pattern:
                name = element.varname
                element = element.pattern
                kind = type(element)
            if kind is not Blank:
                return False
            plan.append((name, element.target_head, None))
        return (self.head.atom, tuple(plan))

    def simple_match(self, expression: BaseElement):
        plan = self._simple_plan
        if plan is None:
            plan = self._simple_plan = self._compute_simple_plan()
        if plan is False:
            return NOT_SIMPLE
        if not isinstance(expression, Expression):
            # An association is matched through the expression it wraps, and
            # the elements of the pattern can also be matched by OneIdentity.
            return NOT_SIMPLE if _is_association(expression) else None
        head, items = plan
        elements = expression.elements
        if expression.head is not head or len(elements) != len(items):
            return None
        bindings: dict = {}
        for (name, target_head, symbol), element in zip(items, elements):
            if symbol is not None:
                if element is not symbol:
                    return None
                continue
            if target_head is not None and element.get_head() is not target_head:
                return None
            if name is not None:
                previous = bindings.get(name)
                if previous is None:
                    bindings[name] = element
                elif not previous.sameQ(element):
                    return None
        return bindings

    def _compute_shape(self):
        if self.isliteral or (A_FLAT | A_ONE_IDENTITY) & self.attributes:
            return False
        head = self.head.atom if type(self.head) is SymbolPattern else None
        counts = [tuple(element.get_match_count()) for element in self.elements]
        min_count = sum(low for low, _ in counts)
        max_count = (
            None
            if any(high is None for _, high in counts)
            else sum(h for _, h in counts)
        )
        fixed = all(count == (1, 1) for count in counts)
        return (head, min_count, max_count, fixed)

    def __init__(
        self,
        expression: Expression,
        attributes: int,
        evaluation: Optional[Evaluation] = None,
    ):
        super().__init__(expression, attributes, evaluation)
        self.attributes = attributes
        if not (A_ONE_IDENTITY + A_FLAT) & attributes:
            self.isliteral = self.head.isliteral and all(
                element.isliteral for element in self.elements
            )
        # self.__set_pattern_attributes__(attributes)

    def _regular_match_element_sets(
        self,
        element: "BasePattern",
        rest_elements: tuple,
        candidates: tuple,
        element_candidates: Union[tuple, set],
        set_lengths: Tuple[int, int],
        less_first: bool,
        pattern_context: dict,
    ):
        """
        Default (non-Orderless) search for match_element's `sets`: the
        literal-lookahead fast path (see `_leading_literal_split_points`)
        when it applies, falling back to the general subranges()-based
        search otherwise. OrderlessExpressionPattern overrides this with
        `expression_pattern_match_element_orderless` instead -- the
        literal fast path assumes a fixed left-to-right element order,
        which Orderless doesn't have.

        This is only ever invoked on a concrete OrderedExpressionPattern
        or OrderlessExpressionPattern instance -- see the module-level
        note on the Ordered/Orderless class split.
        """
        first: bool = pattern_context.get("first", False)
        fully: bool = pattern_context.get("fully", True)
        evaluation: Evaluation = pattern_context["evaluation"]
        vars_dict: dict = pattern_context["vars_dict"]

        if (
            not (first and not fully)
            and (
                literal_split_points := _leading_literal_split_points(
                    element,
                    rest_elements,
                    candidates,
                    set_lengths,
                    evaluation,
                    vars_dict,
                )
            )
            is not None
        ):
            # Fast path: current element is an unconstrained
            # BlankSequence/BlankNullSequence immediately followed by
            # a literal, so only try lengths that place the literal
            # right after the block -- see _leading_literal_split_points
            # for why every other length is guaranteed to fail anyway.
            ordered_points = (
                literal_split_points
                if less_first
                else list(reversed(literal_split_points))
            )
            return ((candidates[:p], ([], candidates[p:])) for p in ordered_points)
        if fully and not rest_elements:
            # The last pattern element of a full match: only the block
            # of all the remaining items can match, any shorter one
            # leaves items over and would be tried in vain.
            min_count, max_count = set_lengths
            count = len(candidates)
            if count < min_count or (max_count is not None and count > max_count):
                return ()
            set_lengths = (count, count)
        # a generator that yields partitions of
        # candidates as [before | block | after ]
        return subranges(
            candidates,
            *set_lengths,
            flexible_start=(first and not fully),
            included=element_candidates,
            less_first=less_first,
        )

    def match(self, expression: BaseElement, pattern_context: dict):
        """Try to match the pattern against an Expression"""
        evaluation = pattern_context["evaluation"]
        yield_func = pattern_context["yield_func"]
        vars_dict = pattern_context["vars_dict"]
        fully = pattern_context.get("fully", True)

        evaluation.check_stopped()
        if self.isliteral:
            if expression.sameQ(self.expr):
                # yield vars, None
                yield_func(vars_dict, None)
            return

        attributes = self.attributes

        if not A_FLAT & attributes:
            fully = True

        # --- use mutation with undo instead of copy ---
        old_fully = pattern_context.get("fully")
        old_attributes = pattern_context.get("attributes")
        old_head = pattern_context.get("head")
        old_element_index = pattern_context.get("element_index")
        old_element_count = pattern_context.get("element_count")
        try:
            pattern_context["fully"] = fully
            pattern_context["attributes"] = attributes
            pattern_context["head"] = None
            pattern_context["element_index"] = None
            pattern_context["element_count"] = None

            if not isinstance(expression, Expression) and _is_association(expression):
                # FIXME: Provide something like this?
                # try:
                #     basic_match_association(self, expression, parms)
                # except (StopGenerator_ExpressionPattern_match, TimeoutInterrupt):
                #     return
                assert isinstance(expression, ExpressionPattern)
                expression = expression.expr

            if isinstance(expression, Expression):
                try:
                    basic_match_expression(self, expression, pattern_context)
                except (StopGenerator_ExpressionPattern_match, TimeoutInterrupt):
                    return

            if A_ONE_IDENTITY & attributes:
                match_expression_with_one_identity(self, expression, pattern_context)
        finally:
            # restore old values
            if old_fully is not None:
                pattern_context["fully"] = old_fully
            else:
                pattern_context.pop("fully", None)
            if old_attributes is not None:
                pattern_context["attributes"] = old_attributes
            else:
                pattern_context.pop("attributes", None)
            if old_head is not None:
                pattern_context["head"] = old_head
            else:
                pattern_context.pop("head", None)
            if old_element_index is not None:
                pattern_context["element_index"] = old_element_index
            else:
                pattern_context.pop("element_index", None)
            if old_element_count is not None:
                pattern_context["element_count"] = old_element_count
            else:
                pattern_context.pop("element_count", None)

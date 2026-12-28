# -*- coding: utf-8 -*-

"""
Evaluation function for builtins in mathics.builtin.arithfns.basic.

Many of these depend on the evaluation context. Conversions to SymPy are
used just as a last resource.
"""

from typing import Callable, Optional, cast

import sympy

from mathics.core.atoms import (
    Complex,
    Integer,
    Integer0,
    Integer1,
    Integer2,
    IntegerM1,
    Number,
    Rational,
    RationalOneHalf,
    Real,
)
from mathics.core.convert.sympy import (
    from_sympy,
    mathics_to_sympy,
    mathics_to_sympy_singleton,
)
from mathics.core.element import BaseElement, ElementsProperties
from mathics.core.evaluation import Evaluation
from mathics.core.expression import Expression
from mathics.core.symbols import (
    Symbol,
    SymbolNull,
    SymbolPlus,
    SymbolPower,
    SymbolTimes,
)
from mathics.core.systemsymbols import (
    SymbolComplexInfinity,
    SymbolIndeterminate,
    SymbolSequence,
)
from mathics.eval.arithmetic import (
    eval_Power_number,
    segregate_numbers_from_sorted_list,
)
from mathics.eval.nevaluator import eval_N
from mathics.eval.numeric import (
    eval_add_numbers,
    eval_multiply_numbers,
    eval_Power_by_parts,
)

RealM0p5 = Real(-0.5)
RealOne = Real(1.0)


def classify_zero_power(exponent) -> Integer | Symbol:
    """
    Classifies the behavior of 0**exponent for a Complex exponent.
    Returns SymbolComplexInfinity, SymbolIndeterminate, or Integer0.
    """
    # Extract the real part of the exponent.
    # For mysterious reasons, mypy will complain if we don't cast.
    sympy_real_part = cast(sympy.Expr, sympy.re(exponent))

    if sympy_real_part.is_zero:
        # Oscillates cleanly on a unit circle radius of 1. Never settles.
        return SymbolIndeterminate
    elif sympy_real_part.is_negative:
        # The real part forces the magnitude to explode to infinity as base -> 0.
        return SymbolComplexInfinity
    else:
        # Real part > 0 forces the expression to cleanly collapse to 0.
        return Integer0


def eval_Plus(*items: BaseElement) -> BaseElement:
    "evaluate Plus for general elements"
    numbers, items_tuple = segregate_numbers_from_sorted_list(*items)
    elements = []
    last_item = last_count = None
    number = eval_add_numbers(*numbers) if numbers else Integer0

    # This reduces common factors
    # TODO: Check if it is possible to avoid the conversions back and forth to sympy.
    def append_last():
        if last_item is not None:
            if last_count == 1:
                elements.append(last_item)
            else:
                if last_item.has_form(SymbolTimes, None):
                    elements.append(
                        Expression(
                            SymbolTimes, from_sympy(last_count), *last_item.elements
                        )
                    )
                else:
                    elements.append(
                        Expression(SymbolTimes, from_sympy(last_count), last_item)
                    )

    for item in items_tuple:
        if item is SymbolIndeterminate:
            return item
        count = rest = None
        if item.has_form(SymbolTimes, None):
            for element in item.elements:
                if isinstance(element, Number):
                    count = element.to_sympy()
                    rest = item.get_mutable_elements()
                    rest.remove(element)
                    if len(rest) == 1:
                        rest = rest[0]
                    else:
                        rest.sort()
                        rest = Expression(SymbolTimes, *rest)
                    break
        if count is None:
            count = sympy.Integer(1)
            rest = item
        if last_item is not None and last_item == rest:
            last_count = last_count + count
        else:
            append_last()
            last_item = rest
            last_count = count
    append_last()

    # "elements" now contains the symbolic terms that can not be simplified.
    # by collecting common symbolic factors.
    if not elements:
        return number

    if number is not Integer0:
        elements.insert(0, number)
    elif len(elements) == 1:
        return elements[0]

    elements.sort()
    return Expression(
        SymbolPlus,
        *elements,
        elements_properties=ElementsProperties(False, False, True),
    )


def _is_plain_sympy_symbol(element):
    """True for a symbol which does not have an special meaning in sympy (like I, Pi, E, etc)."""
    if not isinstance(element, Symbol):
        return False
    if element in mathics_to_sympy_singleton:
        return False
    builtin = mathics_to_sympy.get(element.name)
    return builtin is None or not builtin.sympy_name or not builtin.is_constant()


def _power_is_unchanged(base: BaseElement, exponent: BaseElement) -> bool:
    """
    True if ``Power[base, exponent]`` is certainly left unchanged by
    SymPy, so there is no need to ask. It is a conservative check: for any
    other case, this returns False and SymPy is asked.
    """
    if isinstance(exponent, Integer):
        # 0 and 1 are evaluated; for a product, SymPy distributes the exponent.
        if exponent == Integer0 or exponent == Integer1:
            return False
        return _is_plain_sympy_symbol(base) or (
            isinstance(base, Expression) and base.head is SymbolPlus
        )
    if isinstance(exponent, Rational) or _is_plain_sympy_symbol(exponent):
        return _is_plain_sympy_symbol(base) or (
            isinstance(base, Expression) and base.head is SymbolPlus
        )
    return False


def eval_Power(base, exponent, power_fn_eval: Callable, evaluation: Evaluation):
    if isinstance(base, Number) and base.is_zero:
        if isinstance(exponent, Number):
            n_exponent = exponent
        else:
            n_exponent = eval_N(exponent, evaluation)
        if isinstance(n_exponent, Number):
            if (n_exponent_float := n_exponent.round_to_float()) is not None:
                if n_exponent_float > 0.0:
                    return base
                elif n_exponent_float == 0.0 or isinstance(n_exponent, Complex):
                    evaluation.message(
                        "Power", "indet", Expression(SymbolPower, base, n_exponent)
                    )
                    return SymbolIndeterminate
                elif n_exponent_float < 0.0:
                    evaluation.message(
                        "Power", "infy", Expression(SymbolPower, base, n_exponent)
                    )
                    return SymbolComplexInfinity
            elif isinstance(n_exponent, Complex):
                result = classify_zero_power(exponent.to_sympy())
                expr = Expression(SymbolPower, Integer0, n_exponent)
                if result is SymbolIndeterminate:
                    evaluation.message("Power", "indet", expr)
                elif result is SymbolComplexInfinity:
                    evaluation.message("Power", "infy", expr)
                elif result is Integer0:
                    pass
                return result

    if isinstance(base, Number) and isinstance(exponent, Number):
        result = eval_Power_by_parts(base, exponent)
        if result is not None:
            return result

    if isinstance(base, Complex) and base.real.is_zero:
        yhalf = Expression(SymbolTimes, exponent, RationalOneHalf)
        factor = power_fn_eval(
            Expression(SymbolSequence, base.imag, exponent), evaluation
        )
        return Expression(
            SymbolTimes, factor, Expression(SymbolPower, IntegerM1, yhalf)
        )

    # A user symbol, or a sum, raised to an exact exponent which is a
    # rational or a user symbol is left as it is: avoid the round trip
    # through SymPy to find that out.
    if _power_is_unchanged(base, exponent):
        return None

    result = power_fn_eval(Expression(SymbolSequence, base, exponent), evaluation)
    if result is SymbolIndeterminate:
        evaluation.message("Power", "indet", Expression(SymbolPower, base, exponent))
    if result is None or result is not SymbolNull:
        return result


def eval_Times(*items: BaseElement) -> Optional[BaseElement]:
    elements = []
    numbers = []
    # find numbers and simplify Times -> Power
    numbers, symbolic_items = segregate_numbers_from_sorted_list(*(items))
    # This loop handles factors representing infinite quantities,
    # and factors which are powers of the same basis.

    for item in symbolic_items:
        if item is SymbolIndeterminate:
            return item
        # Process powers
        if elements:
            previous_elem = elements[-1]
            if item == previous_elem:
                elements[-1] = Expression(SymbolPower, previous_elem, Integer2)
                continue
            elif item.has_form(SymbolPower, 2):
                base, exp = item.elements
                if previous_elem.has_form(SymbolPower, 2) and base.sameQ(
                    previous_elem.elements[0]
                ):
                    exp = eval_Plus(exp, previous_elem.elements[1])
                    elements[-1] = Expression(
                        SymbolPower,
                        base,
                        exp,
                    )
                    continue
                if base.sameQ(previous_elem):
                    exp = eval_Plus(Integer1, exp)
                    elements[-1] = Expression(
                        SymbolPower,
                        base,
                        exp,
                    )
                    continue
            elif previous_elem.has_form(SymbolPower, 2) and previous_elem.elements[
                0
            ].sameQ(item):
                exp = eval_Plus(Integer1, previous_elem.elements[1])
                elements[-1] = Expression(
                    SymbolPower,
                    item,
                    exp,
                )
                continue

        # Otherwise, just append the element...
        elements.append(item)

    number = eval_multiply_numbers(*numbers) if numbers else Integer1

    if len(elements) == 0 or number is Integer0:
        return number

    if number is IntegerM1 and elements and elements[0].has_form(SymbolPlus, None):
        elements[0] = Expression(
            elements[0].get_head(),
            *[
                Expression(SymbolTimes, IntegerM1, element)
                for element in elements[0].elements
            ],
        )
        number = Integer1

    if number is not Integer1:
        elements.insert(0, number)

    if len(elements) == 1:
        return elements[0]

    elements = sorted(elements)
    items_elements = items
    if len(elements) == len(items_elements) and all(
        elem.sameQ(item) for elem, item in zip(elements, items_elements)
    ):
        return None

    return Expression(
        SymbolTimes,
        *elements,
        elements_properties=ElementsProperties(False, False, True),
    )


def eval_inverse_number(n: Number) -> Number:
    """
    Eval 1/n
    """
    if isinstance(n, Integer):
        n_value = n.value
        if n_value == 1 or n_value == -1:
            return n
        return Rational(-1, -n_value) if n_value < 0 else Rational(1, n_value)
    if isinstance(n, Rational):
        n_num, n_den = n.value.as_numer_denom()
        if n_num < 0:
            n_num, n_den = -n_num, -n_den
        if n_num == 1:
            return Integer(n_den)
        return Rational(n_den, n_num)
    # Otherwise, use power....
    return eval_Power_number(n, IntegerM1)

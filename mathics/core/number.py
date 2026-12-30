# cython: language_level=3
"""
Numeric functions for atoms.
"""

import string
from math import ceil, log
from sys import float_info
from typing import Final, Optional

import mpmath
import sympy

from mathics.core.element import BaseElement
from mathics.core.symbols import (
    SymbolMachinePrecision,
    SymbolMaxPrecision,
    SymbolMinPrecision,
)
from mathics.core.systemsymbols import SymbolDirectedInfinity

LOG2_10 = mpmath.log(10.0, 2.0)  # ~ 3.3219280948873626

# Number of digits in the mantisa of a normalized floating-point number.
# In Python as of 2023, almost all machines and platform map
# Python floats to IEEEE-754 "double precision", which contains exactly
# 53 bits of precision.
# (See https://docs.python.org/3/tutorial/floatingpoint.html)
FP_MANTISA_BINARY_DIGITS: Final[int] = float_info.mant_dig

# The (integer) number of decimal digits in a normalized floating-point number.
MACHINE_DIGITS: Final[int] = float_info.dig  # ~15

# The difference between 1.0 and the next representable floating-point number:
MACHINE_EPSILON: Final[float] = float_info.epsilon
# the number of accurate decimal digits hold by a normalized floating point number.
MACHINE_PRECISION_VALUE = float_info.mant_dig / LOG2_10


#  Maximum normalized float
MAX_MACHINE_NUMBER: Final[float] = float_info.max

#  Minimum positive normalized float
MIN_MACHINE_NUMBER: Final[float] = float_info.min

# the accuracy associated with 0.`
ZERO_MACHINE_ACCURACY = -mpmath.log(MIN_MACHINE_NUMBER, 10.0) + MACHINE_PRECISION_VALUE

# the (integer) number of decimal digits needed to reconstruct a floating-point number.
RECONSTRUCT_MACHINE_PRECISION_DIGITS = int(ceil(float_info.mant_dig / LOG2_10) + 1)


class PrecisionValueError(Exception):
    pass


class SpecialValueError(Exception):
    def __init__(self, name) -> None:
        self.name = name


def get_float_inf(value, evaluation) -> Optional[float]:
    evaluated_value = value.evaluate(evaluation)
    if evaluated_value.has_form(SymbolDirectedInfinity, 1):
        if evaluated_value.elements[0].int_value == 1:
            return float("inf")
        if evaluated_value.elements[0].int_value == -1:
            return float("-inf")
        return None
    return evaluated_value.round_to_float(evaluation)


# algorithm based on
# http://stackoverflow.com/questions/5110177/how-to-convert-floating-point-number-to-base-3-in-python       # nopep8


def convert_base(x, base, precision=10) -> str:
    sign = -1 if x < 0 else 1
    x *= sign

    length_of_int = 0 if x == 0 else int(log(x, base))
    iexps = list(range(length_of_int, -1, -1))
    digits = string.digits + string.ascii_lowercase

    if base > len(digits):
        raise ValueError

    def convert(x, base, exponents):
        out = []
        for e in exponents:
            d = int(x / (base**e))
            x -= d * (base**e)
            out.append(digits[d])
            if x == 0 and e < 0:
                break
        return out

    int_part = convert(int(x), base, iexps)
    if sign == -1:
        int_part.insert(0, "-")

    if isinstance(x, (float, sympy.Float)):
        fexps = list(range(-1, -int(precision + 1), -1))
        real_part = convert(sympy.Add(x, -int(x)), base, fexps)

        return f"{''.join(int_part)}.{''.join(real_part)}"
    if isinstance(x, int):
        return "".join(int_part)
    raise TypeError(x)


def convert_int_to_digit_list(x, base) -> list[int]:
    if x == 0:
        return [0]

    x = abs(x)

    length_of_int = int(log(x, base)) + 1
    iexps = list(range(length_of_int, -1, -1))

    def convert(x, base, exponents):
        out = []
        for e in exponents:
            d = int(x // (base**e))
            x -= d * (base**e)
            if out or d != 0:  # drop any leading zeroes
                out.append(d)
            if x == 0 and e < 0:
                break
        return out

    return convert(x, base, iexps)


def dps(precision) -> int:
    return max(1, int(round(int(precision) / LOG2_10 - 1)))


def get_closest_precision(
    value: BaseElement, evaluation, show_messages: bool = True
) -> int | None:
    """
    Returns the integer precision in the interval [``$MinPrecision``, ``$MaxPrecision``] closest
    to ``value``.

    If ``value`` does not belongs to that interval, and
    ``show_messages`` is True, a Message warning is shown.

    If ``value`` fails to be evaluated as a number, returns None.

    """
    if value is SymbolMachinePrecision:
        return None
    if hasattr(value, "round_to_float"):
        from mathics.core.atoms.numerics import MachineReal

        dmin = get_float_inf(SymbolMinPrecision, evaluation)
        dmax = get_float_inf(SymbolMaxPrecision, evaluation)
        d = value.round_to_float(evaluation)
        assert dmin is not None and dmax is not None
        if d is None:
            if show_messages:
                evaluation.message("N", "precbd", value)
        elif d < dmin:
            dmin = int(dmin)
            if show_messages:
                evaluation.message("N", "precsm", value, MachineReal(dmin))
            return dmin
        elif d > dmax:
            dmax = int(dmax)
            if show_messages:
                evaluation.message("N", "preclg", value, MachineReal(dmax))
            return dmax
        else:
            return d
        raise PrecisionValueError()
    return None


def get_int_value(element) -> Optional[int]:
    """
    Return the integer value of "element" if it can be interpreted as a Python int.

    Otherwise, return None.
    """
    return element.int_value if hasattr(element, "int_value") else None


def get_numeric_type(value) -> Optional[str]:
    """
    Returns a one-letter code indicating the kind of
    SymPy or mpmath numeric type that "value" belongs to.
    The codes are:
      z: sympy.Integer
      q: sympy.Rational
      f: sympy.Float or mpmath.mpf
      c: sympy.Expr and is a number but not real, or mpmath.mpc
    """
    if isinstance(value, sympy.Integer):
        return "z"
    if isinstance(value, sympy.Rational):
        return "q"
    if isinstance(value, (sympy.Float, mpmath.mpf)):
        return "f"
    if (
        isinstance(value, sympy.Expr) and value.is_number and not value.is_real
    ) or isinstance(value, mpmath.mpc):
        return "c"
    return None


def get_precision(element) -> Optional[int]:
    """Returns the default specification for precision in N and other
    numerical functions.

    If None is returned, element is not something that it makes sense to have
    a precision.
    """
    return element.precision if hasattr(element, "precision") else None


def is_inexact(element: BaseElement) -> bool:
    """Return True if expr is has an exact numeric value or False if not.

    For objects like strings where exactness and inexactness make
    no sense, we report True.
    """
    # FIXME: this is really screwy! We are reporting inexactness on objects
    # where exactness and inexactness make no sense.
    return get_precision(element) is not None


def is_machine_precision(element: BaseElement) -> Optional[bool]:
    """Returns True if `element` is numeric type that is approximate, False if not,
    and None if element is not a number.
    """
    return (
        element.is_machine_precision
        if hasattr(element, "is_machine_precision")
        else None
    )


def is_numeric(element: BaseElement, evaluation=None) -> Optional[bool]:
    """Returns True if `element` is numeric type, False if not,
    and None if element is not a number.
    """
    # used by NumericQ and expression ordering
    return element.is_numeric(evaluation) if hasattr(element, "is_numeric") else None


def is_zero(element: BaseElement) -> Optional[bool]:
    """
    If element is some sort of numeric type, Return True is "element" is zero, and False otherwise.
    If it is not a numeric type, return None.
    """
    return element.is_zero if hasattr(element, "is_zero") else None


def min_prec(*args) -> Optional[int]:
    """
    Returns the precision of the expression with the minimum precision.
    If all the expressions are exact or non numeric, return None.

    If one of the expressions is an inexact value with zero
    nominal value, then its accuracy is used instead. For example,
    ```min_prec(1, 0.``4) ``` returns 4.

    Notice that this behavior is different that the one obtained
    using mathics.core.numbers.eval_Precision.
    """
    args_prec = (get_precision(arg) for arg in args)
    return min(
        (arg_prec for arg_prec in args_prec if arg_prec is not None), default=None
    )


# As in WMA, a number of low precision keeps at least this many bits of
# its value: 1.4`2 is 1.39999999999999999998, not 1.400390625. The
# precision is not changed by it.
MIN_STORED_BITS: Final[int] = 64
# The decimal digits that give MIN_STORED_BITS bits, and some more.
EXTENDED_DIGITS: Final[int] = 22


def pickle_mp(value):
    return (get_numeric_type(value), str(value))


def prec(working_precision) -> int:
    return max(1, int(round((int(working_precision) + 1) * LOG2_10)))


def sameQ(v1, v2) -> bool:
    """Mathics3 SameQ"""
    return get_numeric_type(v1) == get_numeric_type(v2) and v1 == v2


def unpickle_mp(value):
    _type, value = value
    if _type == "z":
        return sympy.Integer(value)
    if _type == "q":
        return sympy.Rational(value)
    if _type == "f":
        return sympy.Float(value)
    return value

"""
Conversions between Mathics3 expressions and NumPy arrays.
"""

from typing import Optional

import numpy

from mathics.core.atoms import Complex, Integer, Rational, Real
from mathics.core.element import BaseElement
from mathics.core.expression import Expression
from mathics.core.symbols import SymbolList


def to_ndarray(m: BaseElement) -> Optional[numpy.ndarray]:
    """
    Convert a non-empty rectangular Mathics3 matrix of numbers into a
    two-dimensional NumPy array.

    The array has a real dtype when no entry has a nonzero imaginary
    part, and a complex dtype otherwise. None is returned when ``m`` is
    not such a matrix: when it is not a list of lists, its rows differ
    in length, it is empty, or an entry is not a number.
    """
    if (
        not isinstance(m, Expression)
        or not m.has_form(SymbolList, None)
        or len(m.elements) == 0
    ):
        return None
    rows = []
    for row in m.elements:
        if not isinstance(row, Expression) or not row.has_form(SymbolList, None):
            return None
        values = []
        for element in row.elements:
            if not isinstance(element, (Integer, Rational, Real, Complex)):
                return None
            values.append(complex(element.to_python()))
        rows.append(values)
    if len({len(row) for row in rows}) != 1 or len(rows[0]) == 0:
        return None
    result: numpy.ndarray = numpy.array(rows)
    if not result.imag.any():
        result = result.real
    return result

"""
Tests for mathics.core.convert.numpy.
"""

import numpy

from mathics.core.atoms import Complex, Integer, Rational, Real
from mathics.core.convert.numpy import to_ndarray
from mathics.core.list import ListExpression
from mathics.core.symbols import Symbol


def matrix(*rows):
    return ListExpression(*[ListExpression(*row) for row in rows])


def test_real_matrix():
    m = matrix([Integer(1), Rational(1, 2)], [Real(2.5), Integer(-3)])
    a = to_ndarray(m)
    assert a.dtype == numpy.float64
    assert numpy.array_equal(a, numpy.array([[1.0, 0.5], [2.5, -3.0]]))


def test_complex_matrix():
    m = matrix([Complex(Integer(1), Integer(2)), Integer(0)])
    a = to_ndarray(m)
    assert numpy.iscomplexobj(a)
    assert a[0, 0] == 1 + 2j


def test_not_a_numeric_matrix():
    x = Symbol("Global`x")
    assert to_ndarray(matrix([Integer(1), x])) is None
    assert to_ndarray(matrix([Integer(1)], [Integer(1), Integer(2)])) is None
    assert to_ndarray(ListExpression()) is None
    assert to_ndarray(matrix([])) is None
    assert to_ndarray(ListExpression(Integer(1), Integer(2))) is None

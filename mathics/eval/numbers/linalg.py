"""
Evaluation functions for linear algebra builtins that are computed numerically.
"""

from typing import Optional

import numpy
import scipy.linalg

from mathics.core.atoms import Complex, Real
from mathics.core.convert.numpy import to_ndarray
from mathics.core.element import BaseElement
from mathics.core.evaluation import Evaluation
from mathics.core.list import ListExpression
from mathics.eval.numbers.numbers import matrix_has_inexact


def eval_DiscreteRiccatiSolve(
    ab: BaseElement, qr: BaseElement, evaluation: Evaluation
) -> Optional[BaseElement]:
    """
    DiscreteRiccatiSolve[{a, b}, {q, r}] and DiscreteRiccatiSolve[{a, b}, {q, r, p}]:
    the stabilizing solution x of
      a^T x a - x - (a^T x b + p) (r + b^T x b)^-1 (b^T x a + p^T) + q == 0.

    Only numerical matrices with an inexact entry are solved; exact ones, for which
    WMA gives algebraic numbers, are left unevaluated.
    """
    if len(ab.elements) != 2 or len(qr.elements) not in (2, 3):
        return None
    exprs = list(ab.elements) + list(qr.elements)
    matrices = [to_ndarray(m) for m in exprs]
    if any(m is None for m in matrices):
        return None
    if not any(matrix_has_inexact(m) for m in exprs):
        return None
    a, b, q, r = matrices[:4]
    p = matrices[4] if len(matrices) == 5 else None
    n, m = b.shape
    if a.shape != (n, n) or q.shape != (n, n) or r.shape != (m, m):
        return None
    if p is not None and p.shape != (n, m):
        return None
    try:
        x = scipy.linalg.solve_discrete_are(a, b, q, r, s=p)
    except (numpy.linalg.LinAlgError, ValueError):
        evaluation.message("DiscreteRiccatiSolve", "nosol")
        return None
    if not numpy.all(numpy.isfinite(x)):
        evaluation.message("DiscreteRiccatiSolve", "nosol")
        return None
    if numpy.iscomplexobj(x):
        values = [[Complex(Real(v.real), Real(v.imag)) for v in row] for row in x]
    else:
        values = [[Real(float(v)) for v in row] for row in x]
    return ListExpression(*[ListExpression(*row) for row in values])

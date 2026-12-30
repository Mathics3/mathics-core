"""
Numerical Properties
"""

from abc import ABC
from itertools import combinations

import sympy

from mathics.core.atoms import Integer, Integer0, Number
from mathics.core.attributes import A_LISTABLE, A_NUMERIC_FUNCTION, A_PROTECTED
from mathics.core.builtin import Builtin, SympyFunction, Test
from mathics.core.convert.python import from_bool, from_python
from mathics.core.evaluation import Evaluation
from mathics.core.expression import Expression
from mathics.core.number import get_int_value, is_machine_precision, is_numeric
from mathics.core.symbols import BooleanType, SymbolFalse, SymbolTrue
from mathics.core.systemsymbols import SymbolExpandAll, SymbolSimplify
from mathics.eval.arithmetic import test_zero_arithmetic_expr
from mathics.eval.nevaluator import eval_N
from mathics.eval.numerify import numerify
from mathics.eval.testing_expressions import do_cmp


class _SignTest(Builtin, ABC):
    """
    A class for the built-in functions that test the sign of a number:
    Negative, NonNegative, NonPositive and Positive.

    The number is compared with 0 here, and not with Less, Greater, etc.:
    these give a message for a number that is not real, while a sign test
    just gives False.
    """

    attributes = A_LISTABLE | A_PROTECTED

    # The results of comparing the number with 0 for which the test is True.
    wanted: tuple[int, ...] = ()

    def eval(self, x, evaluation: Evaluation) -> BooleanType:
        "%(name)s[x_?NumericQ]"
        return from_bool(do_cmp(numerify(x, evaluation), Integer0) in self.wanted)


class CoprimeQ(Builtin):
    """
    <url>
    :WMA link:
    https://reference.wolfram.com/language/ref/CoprimeQ.html</url>

    <dl>
      <dt>'CoprimeQ'[$x$, $y$]
      <dd>tests whether $x$ and $y$ are coprime by computing their greatest \
          common divisor.
    </dl>

    >> CoprimeQ[7, 9]
     = True

    >> CoprimeQ[-4, 9]
     = True

    >> CoprimeQ[12, 15]
     = False

    ##
    ## CoprimeQ also works for complex numbers
    ## >> CoprimeQ[1+2I, 1-I]
    ## = True

    ## This test case is commented out because the result produced by sympy is wrong:
    ## In this case, both numbers can be factorized as 2 (2 + I)  and 3 (2 + I):
    ## >> CoprimeQ[4+2I, 6+3I]
    ## = False

    For more than two arguments, CoprimeQ checks if any pair or arguments are coprime:

    >> CoprimeQ[2, 3, 5]
     = True

    In this case, since 2 divides 4, the result is False:
    >> CoprimeQ[2, 4, 5]
     = False
    """

    attributes = A_LISTABLE | A_PROTECTED
    summary_text = "test whether elements are coprime"

    def eval(self, args, evaluation: Evaluation):
        "CoprimeQ[args__]"

        py_args = [arg.to_python() for arg in args.get_sequence()]
        if not all(isinstance(i, int) or isinstance(i, complex) for i in py_args):
            return SymbolFalse

        if all(sympy.gcd(n, m) == 1 for n, m in combinations(py_args, 2)):
            return SymbolTrue
        else:
            return SymbolFalse


class EvenQ(Test):
    """
    <url>
    :WMA link:
    https://reference.wolfram.com/language/ref/EvenQ.html</url>

    <dl>
      <dt>'EvenQ'[$x$]
      <dd>returns 'True' if $x$ is even, and 'False' otherwise.
    </dl>

    >> EvenQ[4]
     = True
    >> EvenQ[-3]
     = False
    >> EvenQ[n]
     = False
    """

    attributes = A_LISTABLE | A_PROTECTED
    summary_text = "test whether elements are even numbers"

    def test(self, n) -> bool:
        value = get_int_value(n)
        return value is not None and value % 2 == 0


class ExactNumberQ(Test):
    """
    <url>:WMA link:
    https://reference.wolfram.com/language/ref/ExactNumberQ.html</url>

    <dl>
      <dt>'ExactNumberQ'[$expr$]
      <dd>returns 'True' if $expr$ is an exact real or complex number, and returns
          'False' otherwise.
    </dl>

    >> ExactNumberQ[10]
     = True

    'ExactNumber[]' of a Real or MachineReal is 'False'
    >> ExactNumberQ[10.0]
     = False

    'ExactNumberQ' for complex numbers:
    >> ExactNumberQ[I]
     = True

    >> ExactNumberQ[1 + I]
     = True

    but not when composed with a Real:
    >> ExactNumberQ[1. + I]
     = False


    'ExactNumber[]' is 'True' for Rational numbers:
    >> ExactNumberQ[5/6]
     = True

    >> ExactNumberQ[4 * I + 5/6]
     = True

    """

    attributes = A_PROTECTED

    summary_text = "test if an expression is an exact real or complex number"

    def test(self, expr) -> bool:
        """
        This function is the eval() function for a Test subclass.
        It is called by Test.eval().
        Note that this function must return a bool, not a BaseExpression.
        """
        return isinstance(expr, Number) and not expr.is_inexact


class InexactNumberQ(Test):
    """
    <url>:WMA link:
    https://reference.wolfram.com/language/ref/InexactNumberQ.html</url>

    <dl>
      <dt>'InexactNumberQ'[$expr$]
      <dd>returns 'True' if $expr$ is not an exact real or complex number
          number, and 'False' otherwise.
    </dl>

    >> InexactNumberQ[a]
     = False
    >> InexactNumberQ[3.0]
     = True
    >> InexactNumberQ[2/3]
     = False

    'InexactNumberQ' is 'True' for complex numbers:

    >> InexactNumberQ[4.0+I]
     = True
    """

    summary_text = "test if an expression is an not exact real or complex number"

    def test(self, expr) -> bool:
        """
        This function is the eval() function for a Test subclass.
        It is called by Test.eval().
        Note that this function must return a bool, not a BaseExpression.
        """
        return isinstance(expr, Number) and expr.is_inexact


class IntegerQ(Test):
    """
    <url>
    :WMA link:
    https://reference.wolfram.com/language/ref/IntegerQ.html</url>

    <dl>
      <dt>'IntegerQ'[$expr$]
      <dd>returns 'True' if $expr$ is an integer, and 'False' otherwise.
    </dl>

    >> IntegerQ[3]
     = True
    >> IntegerQ[Pi]
     = False
    """

    summary_text = "test whether an expression is an integer"

    def test(self, expr):
        return isinstance(expr, Integer)


class MachineNumberQ(Test):
    """
    <url>
    :WMA link:
    https://reference.wolfram.com/language/ref/MachineNumberQ.html</url>

    <dl>
      <dt>'MachineNumberQ'[$expr$]
      <dd>returns 'True' if $expr$ is a machine-precision real or complex number.
    </dl>

     = True
    >> MachineNumberQ[3.14159265358979324]
     = False
    >> MachineNumberQ[1.5 + 2.3 I]
     = True
    >> MachineNumberQ[2.71828182845904524 + 3.14159265358979324 I]
     = False
    """

    summary_text = "test if expression is a machine precision real or complex number"

    def test(self, expr) -> bool:
        return is_machine_precision(expr)


class Negative(_SignTest):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/Negative.html</url>

    <dl>
      <dt>'Negative'[$x$]
      <dd>returns 'True' if $x$ is a negative real number.
    </dl>

    >> Negative[0]
     = False
    >> Negative[-3]
     = True
    >> Negative[10/7]
     = False
    >> Negative[1+2I]
     = False
    >> Negative[a + b]
     = Negative[a + b]
    >> {Negative[Infinity], Negative[-Infinity]}
     = {False, True}
    """

    rules = {
        "Negative[DirectedInfinity[x_?NumericQ]]": "Negative[x]",
    }
    summary_text = "test whether an expression is a negative number"
    wanted = (-1,)


class NonNegative(_SignTest):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/NonNegative.html</url>

    <dl>
      <dt>'NonNegative'[$x$]
      <dd>returns 'True' if $x$ is a positive real number or zero.
    </dl>

    >> {Positive[0], NonNegative[0]}
     = {False, True}
    """

    rules = {
        "NonNegative[DirectedInfinity[x_?NumericQ]]": "NonNegative[x]",
    }
    summary_text = "test whether an expression is a non-negative number"
    wanted = (0, 1)


class NonPositive(_SignTest):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/NonPositive.html</url>

    <dl>
      <dt>'NonPositive'[$x$]
      <dd>returns 'True' if $x$ is a negative real number or zero.
    </dl>

    >> {Negative[0], NonPositive[0]}
     = {False, True}
    """

    rules = {
        "NonPositive[DirectedInfinity[x_?NumericQ]]": "NonPositive[x]",
    }
    summary_text = "test whether an expression is a non-positive number"
    wanted = (-1, 0)


class NumberQ(Test):
    """
    <url>
    :WMA link:
    https://reference.wolfram.com/language/ref/NumberQ.html</url>

    <dl>
      <dt>'NumberQ'[$expr$]
      <dd>returns 'True' if $expr$ is an explicit number, and 'False' \
          otherwise.
    </dl>

    >> NumberQ[3+I]
     = True
    >> NumberQ[5!]
     = True
    >> NumberQ[Pi]
     = False
    """

    summary_text = "test whether an expression is a number"

    def test(self, expr) -> bool:
        return isinstance(expr, Number)


class NumericQ(Builtin):
    """
    <url>:WMA link:
    https://reference.wolfram.com/language/ref/NumericQ.html</url>

    <dl>
      <dt>'NumericQ'[$expr$]
      <dd>tests whether $expr$ represents a numeric quantity.
    </dl>

    >> NumericQ[2]
     = True
    >> NumericQ[Sqrt[Pi]]
     = True
    >> NumberQ[Sqrt[Pi]]
     = False

    It is possible to set that a symbol is numeric or not by assign a boolean value
    to ``NumericQ``
    >> NumericQ[a]=True
     = True
    >> NumericQ[a]
     = True
    >> NumericQ[Sin[a]]
     = True

    Clear and ClearAll do not restore the default value.

    >> Clear[a]; NumericQ[a]
     = True
    >> ClearAll[a]; NumericQ[a]
     = True
    >> NumericQ[a]=False; NumericQ[a]
     = False
    NumericQ can only set to True or False
    >> NumericQ[a] = 37
     : Cannot set NumericQ[a] to 37; the lhs argument must be a symbol and the rhs must be True or False.
     = 37
    """

    messages = {
        "argx": "NumericQ called with `1` arguments; 1 argument is expected.",
        "set": "Cannot set `1` to `2`; the lhs argument must be a symbol and the rhs must be True or False.",
    }
    summary_text = "test whether an expression is a number"

    def eval(self, expr, evaluation):
        "NumericQ[expr_]"
        return from_bool(bool(is_numeric(expr, evaluation)))


class OddQ(Test):
    """
    <url>
    :WMA link:
    https://reference.wolfram.com/language/ref/OddQ.html</url>

    <dl>
      <dt>'OddQ'[$x$]
      <dd>returns 'True' if $x$ is odd, and 'False' otherwise.
    </dl>

    >> OddQ[-3]
     = True
    >> OddQ[0]
     = False
    """

    attributes = A_LISTABLE | A_PROTECTED
    summary_text = "test whether elements are odd numbers"

    def test(self, n) -> bool:
        value = get_int_value(n)
        return value is not None and value % 2 != 0


class PossibleZeroQ(SympyFunction):
    """
    <url>
    :WMA link:
    https://reference.wolfram.com/language/ref/PossibleZeroQ.html</url>

    <dl>
      <dt>'PossibleZeroQ'[$expr$]
      <dd>returns 'True' if basic symbolic and numerical methods suggest that \
          expr has value zero, and 'False' otherwise.
    </dl>

    Test whether a numeric expression is zero:
    >> PossibleZeroQ[E^(I Pi/4) - (-1)^(1/4)]
     = True

    The determination is approximate.

    Test whether a symbolic expression is likely to be identically zero:
    >> PossibleZeroQ[(x + 1) (x - 1) - x^2 + 1]
     = True


    >> PossibleZeroQ[(E + Pi)^2 - E^2 - Pi^2 - 2 E Pi]
     = True

    Show that a numeric expression is nonzero:
    >> PossibleZeroQ[E^Pi - Pi^E]
     = False

    >> PossibleZeroQ[1/x + 1/y - (x + y)/(x y)]
     = True

    Decide that a numeric expression is zero, based on approximate computations:
    >> PossibleZeroQ[2^(2 I) - 2^(-2 I) - 2 I Sin[Log[4]]]
     = True

    >> PossibleZeroQ[Sqrt[x^2] - x]
     = False
    """

    summary_text = "test whether an expression is estimated to be zero"
    attributes = A_LISTABLE | A_NUMERIC_FUNCTION | A_PROTECTED

    sympy_name = "_iszero"

    def eval(self, expr, evaluation):
        "%(name)s[expr_]"
        from sympy.matrices.utilities import _iszero

        # This handles most of the arithmetic cases
        if test_zero_arithmetic_expr(expr):
            return SymbolTrue

        sympy_expr = expr.to_sympy()
        result = _iszero(sympy_expr)
        if result is None:
            # try expanding the expression
            exprexp = Expression(SymbolExpandAll, expr).evaluate(evaluation)
            exprexp = exprexp.to_sympy()
            result = _iszero(exprexp)
        if result is None:
            # Can't get exact answer, so try approximate equal
            numeric_val = eval_N(expr, evaluation)
            if numeric_val and hasattr(numeric_val, "is_approx_zero"):
                result = numeric_val.is_approx_zero
            elif not numeric_val.is_numeric(evaluation):
                return (
                    SymbolTrue
                    if Expression(SymbolSimplify, expr).evaluate(evaluation) == Integer0
                    else SymbolFalse
                )

        return from_python(result)


class Positive(_SignTest):
    """
    <url>
    :WMA link:
    https://reference.wolfram.com/language/ref/Positive.html</url>

    <dl>
      <dt>'Positive'[$x$]
      <dd>returns 'True' if $x$ is a positive real number.
    </dl>

    >> Positive[1]
     = True

    'Positive' returns 'False' if $x$ is zero or a complex number:
    >> Positive[0]
     = False
    >> Positive[1 + 2 I]
     = False
    """

    rules = {
        "Positive[DirectedInfinity[x_?NumericQ]]": "Positive[x]",
    }
    summary_text = "test whether an expression is a positive number"
    wanted = (1,)


class PrimeQ(SympyFunction):
    """
    <url>
    :WMA link:
    https://reference.wolfram.com/language/ref/PrimeQ.html</url>

    <dl>
      <dt>'PrimeQ'[$n$]
      <dd>returns 'True' if $n$ is a prime number.
    </dl>

    For very large numbers, 'PrimeQ' uses probabilistic prime testing, so it might be wrong sometimes
    (a number might be composite even though 'PrimeQ' says it is prime).
    The algorithm might be changed in the future.

    >> PrimeQ[2]
     = True
    >> PrimeQ[-3]
     = True
    >> PrimeQ[137]
     = True
    >> PrimeQ[2 ^ 127 - 1]
     = True

    All prime numbers between 1 and 100:
    >> Select[Range[100], PrimeQ]
     = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97}

    'PrimeQ' has attribute 'Listable':
    >> PrimeQ[Range[20]]
     = {False, True, True, False, True, False, True, False, False, False, True, False, True, False, False, False, True, False, True, False}
    """

    attributes = A_LISTABLE | A_NUMERIC_FUNCTION | A_PROTECTED
    sympy_name = "isprime"
    summary_text = "test whether elements are prime numbers"

    def eval(self, n, evaluation: Evaluation) -> BooleanType:
        "PrimeQ[n_]"

        n = get_int_value(n)
        if n is None:
            return SymbolFalse

        n = abs(n)
        return SymbolTrue if sympy.isprime(n) else SymbolFalse

# -*- coding: utf-8 -*-
"""
Calculus

Originally called infinitesimal calculus or "the calculus of infinitesimals", \
is the mathematical study of continuous change, in the same way that geometry \
is the study of shape and algebra is the study of generalizations of \
arithmetic operations.
"""

from itertools import product
from typing import Callable, Optional

import numpy as np
import sympy

import mathics.eval.tracing as tracing
from mathics.builtin.scoping import dynamic_scoping
from mathics.core.atoms import (
    Integer,
    Integer0,
    Integer1,
    Integer10,
    IntegerM1,
    Number,
    PrecisionReal,
    Rational,
    Real,
    String,
)
from mathics.core.attributes import (
    A_CONSTANT,
    A_HOLD_ALL,
    A_LISTABLE,
    A_N_HOLD_ALL,
    A_PROTECTED,
    A_READ_PROTECTED,
)
from mathics.core.builtin import Builtin, PostfixOperator, SympyFunction
from mathics.core.convert.expression import to_expression, to_mathics_list
from mathics.core.convert.function import expression_to_callable_and_args
from mathics.core.convert.python import from_python
from mathics.core.convert.sympy import SymbolRootSum, SympyExpression, from_sympy
from mathics.core.evaluation import Evaluation
from mathics.core.expression import Expression
from mathics.core.list import ListExpression
from mathics.core.number import (
    MACHINE_EPSILON,
    dps,
    get_precision,
    is_numeric,
    is_zero as number_is_zero,
)
from mathics.core.rules import BasePattern
from mathics.core.symbols import (
    Atom,
    BaseElement,
    Symbol,
    SymbolFalse,
    SymbolPlus,
    SymbolPower,
    SymbolTimes,
    SymbolTrue,
    sympy_name,
)
from mathics.core.systemsymbols import (
    SymbolAnd,
    SymbolAutomatic,
    SymbolConditionalExpression,
    SymbolD,
    SymbolDerivative,
    SymbolEqual,
    SymbolFunction,
    SymbolIndeterminate,
    SymbolInfinity,
    SymbolIntegrate,
    SymbolList,
    SymbolLog,
    SymbolNIntegrate,
    SymbolRoot,
    SymbolRule,
    SymbolSequence,
    SymbolSeries,
    SymbolSeriesData,
    SymbolSimplify,
    SymbolSlot,
    SymbolUndefined,
)
from mathics.eval.nevaluator import eval_N
from mathics.eval.numbers.calculus.integrators import (
    _fubini,
    _internal_adaptative_simpsons_rule,
    decompose_domain,
    eval_D_to_Integral,
)
from mathics.eval.numbers.calculus.projective_integrator import (
    eval_contour_integrate_projective,
    eval_exp_to_trig_projective,
    eval_inverse_laplace_transform_projective,
    eval_laplace_transform_projective,
    eval_pade_approximant,
    eval_projective_constant,
    eval_projective_contour_winding,
    eval_projective_integrate,
    eval_projective_isotropic_stencil,
    eval_projective_quadratic_sum,
    eval_projective_ring_point,
    eval_residue_projective,
    eval_stieltjes_pade_resolvent,
    eval_trig_expand_projective,
    eval_trig_factor_projective,
    eval_trig_reduce_projective,
    eval_trig_to_exp_projective,
)
from mathics.eval.numbers.calculus.series import (
    build_series,
    series_derivative,
    series_plus_series,
    series_times_series,
)
from mathics.format.form_rule.calculus import format_series


# Maybe this class should be in a module "mathics.builtin.domains" or something like that
class Complexes(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/Complexes.html</url>

    <dl>
    <dt>'Complexes'
        <dd>the domain of complex numbers, as in $x$ in Complexes.
    </dl>
    """

    summary_text = "the domain complex numbers"


class D(SympyFunction):
    """
    <url>:Derivative:https://en.wikipedia.org/wiki/Derivative</url>\
    (<url>:WMA:https://reference.wolfram.com/language/ref/D.html</url>)

    <dl>
      <dt>'D'[$f$, $x$]
      <dd>gives the partial derivative of $f$ with respect to $x$.

      <dt>'D'[$f$, $x$, $y$, ...]
      <dd>differentiates successively with respect to $x$, $y$, etc.

      <dt>'D'[$f$, {$x$, $n$}]
      <dd>gives the multiple derivative of order $n$.

      <dt>'D'[$f$, {{$x_1$, $x_2$, ...}}]
      <dd>gives the vector derivative of $f$ with respect to $x_1$, $x_2$, etc.
    </dl>

    First-order derivative of a polynomial:
    >> D[x^3 + x^2, x]
     = 2 x + 3 x ^ 2
    Second-order derivative:
    >> D[x^3 + x^2, {x, 2}]
     = 2 + 6 x

    Trigonometric derivatives:
    >> D[Sin[Cos[x]], x]
     = -Cos[Cos[x]] Sin[x]
    >> D[Sin[x], {x, 2}]
     = -Sin[x]
    >> D[Cos[t], {t, 2}]
     = -Cos[t]

    Unknown variables are treated as constants:
    >> D[y, x]
     = 0
    >> D[x, x]
     = 1
    >> D[x + y, x]
     = 1

    Derivatives of unknown functions are represented using 'Derivative':
    >> D[f[x], x]
     = f'[x]
    >> D[f[x, x], x]
     = Derivative[0, 1][f][x, x] + Derivative[1, 0][f][x, x]
    >> D[f[x, x], x] // InputForm
     = Derivative[0, 1][f][x, x] + Derivative[1, 0][f][x, x]

    Chain rule:
    >> D[f[2x+1, 2y, x+y], x]
     = Derivative[0, 0, 1][f][1 + 2 x, 2 y, x + y] + 2 Derivative[1, 0, 0][f][1 + 2 x, 2 y, x + y]
    >> D[f[x^2, x, 2y], {x,2}, y] // Expand
     = 2 Derivative[0, 2, 1][f][x ^ 2, x, 2 y] + 4 Derivative[1, 0, 1][f][x ^ 2, x, 2 y] + 8 x Derivative[1, 1, 1][f][x ^ 2, x, 2 y] + 8 x ^ 2 Derivative[2, 0, 1][f][x ^ 2, x, 2 y]

    Compute the gradient vector of a function:
    >> D[x ^ 3 * Cos[y], {{x, y}}]
     = {3 x ^ 2 Cos[y], -x ^ 3 Sin[y]}
    Hesse matrix:
    >> D[Sin[x] * Cos[y], {{x,y}, 2}]
     = {{-Cos[y] Sin[x], -Cos[x] Sin[y]}, {-Cos[x] Sin[y], -Cos[y] Sin[x]}}
    """

    # TODO
    """
    >> D[2x, 2x]
     = 0
    """
    messages = {
        "dvar": (
            "Multiple derivative specifier `1` does not have the form "
            "{variable, n}, where n is a non-negative machine integer."
        ),
    }

    rules = {
        # Basic rules (implemented in apply):
        #   "D[f_ + g_, x_?NotListQ]": "D[f, x] + D[g, x]",
        #   "D[f_ * g_, x_?NotListQ]": "D[f, x] * g + f * D[g, x]",
        #   "D[f_ ^ r_, x_?NotListQ] /; FreeQ[r, x]": "r * f ^ (r-1) * D[f, x]",
        #   "D[E ^ f_, x_?NotListQ]": "E ^ f * D[f, x]",
        #   "D[f_ ^ g_, x_?NotListQ]": "D[E ^ (Log[f] * g), x]",
        # Hacky: better implement them in apply
        # "D[f_, x_?NotListQ] /; FreeQ[f, x]": "0",
        #  "D[f_[left___, x_, right___], x_?NotListQ] /; FreeQ[{left, right}, x]":
        #  "Derivative[Sequence @@ UnitVector["
        #  "  Length[{left, x, right}], Length[{left, x}]]][f][left, x, right]",
        #  'D[f_[args___], x_?NotListQ]':
        #  'Plus @@ MapIndexed[(D[f[Sequence@@ReplacePart[{args}, #2->t]], t] '
        #  '/. t->#) * D[#, x]&, {args}]',
        "D[{items___}, x_?NotListQ]": (
            "Function[{System`Private`item}, D[System`Private`item, x]]" " /@ {items}"
        ),
        # Handling iterated and vectorized derivative variables
        "D[f_, {list_List}]": "D[f, #]& /@ list",
        "D[f_, {list_List, n_Integer?Positive}]": (
            "D[f, Sequence @@ ConstantArray[{list}, n]]"
        ),
        "D[f_, x_, rest__]": "D[D[f, x], rest]",
        "D[expr_, {x_, n_Integer?NonNegative}]": (
            "Nest[Function[{t}, D[t, x]], expr, n]"
        ),
    }
    summary_text = "partial derivatives of scalar or vector functions"
    sympy_name = "Derivative"

    def eval(self, f, x, evaluation: Evaluation):  # type: ignore[override]
        "D[f_, x_?NotListQ]"

        # Handle partial derivative special cases:
        #   (dx / dx) == 1 and
        #   dx / d(expression not containing x) == 0

        if f == x:
            return Integer1

        x_pattern = BasePattern.create(x, evaluation=evaluation)
        if f.is_free(x_pattern, evaluation):
            return Integer0

        # f is neither x nor does it not contain x

        head = f.get_head()
        if head is SymbolPlus:
            terms = [
                Expression(SymbolD, term, x)
                for term in f.elements
                if not term.is_free(x_pattern, evaluation)
            ]
            if len(terms) == 0:
                return Integer0
            return Expression(SymbolPlus, *terms)
        elif head is SymbolTimes:
            terms = []
            for i, factor in enumerate(f.elements):
                if factor.is_free(x_pattern, evaluation):
                    continue
                factors = [element for j, element in enumerate(f.elements) if j != i]
                factors.append(Expression(SymbolD, factor, x))
                terms.append(Expression(SymbolTimes, *factors))
            if len(terms) != 0:
                return Expression(SymbolPlus, *terms)
            else:
                return Integer0
        elif head is SymbolPower and len(f.elements) == 2:
            base, exp = f.elements
            terms = []
            if not base.is_free(x_pattern, evaluation):
                terms.append(
                    Expression(
                        SymbolTimes,
                        exp,
                        Expression(
                            SymbolPower,
                            base,
                            Expression(SymbolPlus, exp, IntegerM1),
                        ),
                        Expression(SymbolD, base, x),
                    )
                )
            if not exp.is_free(x_pattern, evaluation):
                if isinstance(base, Atom) and base.get_name() == "System`E":
                    terms.append(
                        Expression(SymbolTimes, f, Expression(SymbolD, exp, x))
                    )
                else:
                    terms.append(
                        Expression(
                            SymbolTimes,
                            f,
                            Expression(SymbolLog, base),
                            Expression(SymbolD, exp, x),
                        )
                    )

            if len(terms) == 0:
                return Integer0
            elif len(terms) == 1:
                return terms[0]
            else:
                return Expression(SymbolPlus, *terms)
        elif len(f.elements) == 1:
            if f.elements[0] == x:
                return Expression(
                    Expression(Expression(SymbolDerivative, Integer1), f.head), x
                )
            else:
                g = f.elements[0]
                return Expression(
                    SymbolTimes,
                    Expression(SymbolD, Expression(f.head, g), g),
                    Expression(SymbolD, g, x),
                )
        else:  # many elements

            def summand(element, index):
                result = Expression(
                    Expression(
                        Expression(
                            SymbolDerivative,
                            *(
                                [Integer0] * (index)
                                + [Integer1]
                                + [Integer0] * (len(f.elements) - index - 1)
                            ),
                        ),
                        f.head,
                    ),
                    *f.elements,
                )
                if element.sameQ(x):
                    return result
                else:
                    return Expression(
                        SymbolTimes, result, Expression(SymbolD, element, x)
                    )

            result = [
                summand(element, index)
                for index, element in enumerate(f.elements)
                if not element.is_free(x_pattern, evaluation)
            ]

            if len(result) == 1:
                return result[0]
            elif len(result) == 0:
                return Integer0
            else:
                return Expression(SymbolPlus, *result)

    def eval_wrong(self, expr, x, other, evaluation: Evaluation):
        "D[expr_, {x_, other___}]"

        arg = ListExpression(x, *other.get_sequence())
        evaluation.message("D", "dvar", arg)
        return Expression(SymbolD, expr, arg)


class Derivative(PostfixOperator, SympyFunction):
    r"""
    <url>:WMA link:
    https://reference.wolfram.com/language/ref/Derivative.html</url>

    <dl>
      <dt>$f$'\''[$x$,...]
      <dd>represents the derivative of $f$ with respect to the first \
          argument $x$.

      <dt>$f$'\'\''[$x$,...]
      <dd>represents the 2nd derivative of $f$ with respect to $x$.

      <dt>'Derivative'[$n$][$f$]
      <dd>represents the $n$th derivative of the function $f$.

      <dt>'Derivative'[$n_1$, $n_2$, ...][$f$]
      <dd>represents a multivariate derivative.
    </dl>

    >> Derivative[1][Sin]
     = Cos[#1]&
    >> Derivative[3][Sin]
     = -Cos[#1]&
    >> Derivative[2][# ^ 3&]
     = 6 #1&

    'Derivative' can be entered using '\\'':
    >> Sin'[x]
     = Cos[x]
    >> (# ^ 4&)''
     = 12 #1 ^ 2&
    >> f'[x] // InputForm
     = Derivative[1][f][x]

    >> Derivative[1][#2 Sin[#1]+Cos[#2]&]
     = Cos[#1] #2&
    >> Derivative[1,2][#2^3 Sin[#1]+Cos[#2]&]
     = 6 Cos[#1] #2&
    Deriving with respect to an unknown parameter yields 0:
    >> Derivative[1,2,1][#2^3 Sin[#1]+Cos[#2]&]
     = 0&
    The 0th derivative of any expression is the expression itself:
    >> Derivative[0,0,0][a+b+c]
     = a + b + c

    You can calculate the derivative of custom functions:
    >> f[x_] := x ^ 2
    >> f'[x]
     = 2 x

    Unknown derivatives:
    >> Derivative[2, 1][h]
     = Derivative[2, 1][h]
    >> Derivative[2, 0, 1, 0][h[g]]
     = Derivative[2, 0, 1, 0][h[g]]
    """

    attributes = A_N_HOLD_ALL
    default_formats = False
    rules = {
        "MakeBoxes[Derivative[n__Integer][f_], "
        "  form:StandardForm|TraditionalForm]": (
            r"SuperscriptBox[MakeBoxes[f, form], If[{n} === {2}, "
            r'  "\[Prime]\[Prime]", If[{n} === {1}, "\[Prime]", '
            r'    RowBox[{"(", Sequence @@ Riffle[{n}, ","], ")"}]]]]'
        ),
        # The following rules should be applied in the eval method, instead of relying on the pattern matching
        # mechanism.
        "Derivative[0...][f_]": "f",
        "Derivative[n__Integer][Derivative[m__Integer][f_]] /; Length[{m}] "
        "== Length[{n}]": "Derivative[Sequence @@ ({n} + {m})][f]",
        "Derivative[n__Integer][_Integer|_Rational|_Real|_Complex]": "0 &",
        # The following rule tries to evaluate a derivative of a pure function by applying it to a list
        # of symbolic elements and uses the rules in `D`.
        # The rule just applies if f is not a locked symbol, and it does not have a previous definition
        # for its `Derivative`.
        # The main drawback of this implementation is that it requires computing the derivative twice,
        # just because of the way in which the evaluation loop works, and the lack of a working `Unevaluated`
        # symbol. In our current implementation, a better way to implement this would be through a built-in
        # rule (i.e., an eval_ method).
        """Derivative[n__Integer][f_Symbol] /; Module[{t=Sequence@@Slot/@Range[Length[{n}]], result, nothing, ft=f[t]},
            If[
            (*If the head of ft is f, and it does not have a previous definition of derivative, and the context is `System,
              the rule fails:
            *)
            Head[ft] === f
            && FreeQ[Join[UpValues[f], DownValues[f], SubValues[f]], Derivative|D]
            && Context[f] != "System`",
                False,
                (* else, evaluate ft, set the order n derivative of f to "nothing" and try to evaluate it *)
                ft = f[t];
                Block[{f},
                    (*
                      The idea of the test is to set `Derivative[n][f]` to `nothing`. Then, the derivative is
                      evaluated. If it is not possible to find an explicit expression for the derivative,
                      then their occurrences are replaced by `nothing`. Therefore, if the resulting expression
                      is free of `nothing`, then we can use the result. Otherwise, the rule does not work.

                      Unlike `True` and  `False`, `List` does not produce an infinite recurrence,
                      but since it is a protected symbol, the following test produces error messages.
                      Let's put this inside Quiet to avoid the warnings.
                     *)
                    Quiet[Unprotect[f];
                     Derivative[n][f] ^= nothing;
                     Derivative[n][nothing] ^= nothing;
                    ];
                    result = D[ft, Sequence@@Table[{Slot[i], {n}[[i]]}, {i, Length[{n}]}]];
                ];
                (*The rule applies if `nothing` disappeared in the result*)
                FreeQ[result, nothing]
            ]
            ]""": """
                (*
                 Provided the assumptions, the derivative of F[#1,#2,...] is evaluated,
                 and returns an anonymous function.
                *)
                Module[{t=Sequence@@Slot/@Range[Length[{n}]], result, nothing, ft},
                ft = f[t];
                Block[{f},
                    Quiet[
                       Unprotect[f];
                       Derivative[n][f] ^= nothing;
                       Derivative[n][nothing] ^= nothing;
                    ];
                    result = D[ft, Sequence@@Table[{Slot[i], {n}[[i]]}, {i, Length[{n}]}]];
                ];
                Function @@ {result}
            ]""",
        "Derivative[n__Integer][f_Function]": """Evaluate[D[
            Quiet[f[Sequence @@ Table[Slot[i], {i, 1, Length[{n}]}]],
                Function::slotn],
            Sequence @@ Table[{Slot[i], {n}[[i]]}, {i, 1, Length[{n}]}]]]&""",
    }

    summary_text = "symbolic and numerical derivative functions"

    def __init__(self, *args, **kwargs):
        super(Derivative, self).__init__(*args, **kwargs)

    def eval_locked_symbols(self, n, **kwargs):
        """Derivative[n__Integer][True|False|Symbol|TooBig|$Aborted|Removed|Locked|$PrintLiteral|$Off]/; True"""
        # Conditionals always come first...
        # Prevents the evaluation for True, False, and other Locked symbols
        # as function names. This produces a recursion error in the evaluation rule for Derivative.
        # See
        # https://github.com/Mathics3/mathics-core/issues/971#issuecomment-1902814462
        # in issue #971
        # An alternative would be to reformulate the long rule.
        # TODO: Add other locked symbols producing the same error.
        return

    def to_sympy(self, expr, **kwargs):
        inner = expr
        exprs = [inner]
        try:
            while True:
                inner = inner.head
                exprs.append(inner)
        except AttributeError:
            pass

        if len(exprs) != 4 or not all(len(exp.elements) >= 1 for exp in exprs[:3]):
            return

        if len(exprs[0].elements) != len(exprs[2].elements):
            return

        sym_args = [element.to_sympy() for element in exprs[0].elements]
        if None in sym_args:
            return

        func = exprs[1].elements[0]
        sym_func = sympy.Function(sympy_name(func))(*sym_args)

        counts = [element.int_value for element in exprs[2].elements]
        if None in counts:
            return

        # sympy expects e.g. Derivative(f(x, y), x, 2, y, 5)
        sym_d_args = []
        for sym_arg, count in zip(sym_args, counts):
            sym_d_args.append(sym_arg)
            sym_d_args.append(count)

        try:
            return tracing.run_sympy(sympy.Derivative, sym_func, *sym_d_args)
        except ValueError:
            return


class DiscreteLimit(Builtin):
    """
    <url>:WMA link:
    https://reference.wolfram.com/language/ref/DiscreteLimit.html</url>

    <dl>
      <dt>'DiscreteLimit'[$f$, $k$->Infinity]
      <dd>gives the limit of the sequence $f$ as $k$ tends to infinity.
    </dl>

    >> DiscreteLimit[n/(n + 1), n -> Infinity]
     = 1

    >> DiscreteLimit[f[n], n -> Infinity]
     = f[Infinity]
    """

    # TODO: Make this work
    """
    >> DiscreteLimit[(n/(n + 2)) E^(-m/(m + 1)), {m -> Infinity, n -> Infinity}]
     = 1 / E
    """
    attributes = A_LISTABLE | A_PROTECTED

    messages = {
        "dltrials": "The value of Trials should be a positive integer",
    }
    options = {
        "Trials": "5",
    }
    summary_text = "limits of sequences including recurrence and number theory"

    def eval(self, f, n, n0, evaluation: Evaluation, options: dict = {}):
        "DiscreteLimit[f_, n_->n0_, OptionsPattern[DiscreteLimit]]"

        sympy_f = f.to_sympy(convert_all_global_functions=True)
        if sympy_f is None:
            return None

        sympy_n = n.to_sympy()

        if sympy_f is None:
            return None

        sympy_n0 = n0.to_sympy()

        if sympy_n0 != sympy.oo:
            return

        trials = options["System`Trials"].int_value

        if trials is None or trials <= 0:
            evaluation.message("DiscreteLimit", "dltrials")
            trials = 5

        try:
            result = sympy.limit_seq(sympy_f, sympy_n, trials)
        except Exception:
            return None

        # Think about: should we put more tests on result above
        # sympy.Limit? The code before this (implicitly) did not.
        if isinstance(result, sympy.Limit):
            return f.replace_vars({str(n): n0})
        return from_sympy(result)


class _BaseFinder(Builtin):
    """
    This class is the base class for FindRoot, FindMinimum and FindMaximum.
    """

    attributes = A_HOLD_ALL | A_PROTECTED
    methods: dict[
        str,
        Callable[
            [Expression, BaseElement, Expression, dict, Evaluation],
            tuple[BaseElement, bool],
        ],
    ] = {}
    messages = {
        "snum": "Value `1` is not a number.",
        "nnum": "The function value is not a number at `1` = `2`.",
        "dsing": "Encountered a singular derivative at the point `1` = `2`.",
        "bdmthd": "Value option Method->`1` is not `2`",
        "maxiter": (
            "The maximum number of iterations was exceeded. "
            "The result might be inaccurate."
        ),
        "fmgz": (
            "Encountered a gradient that is effectively zero. "
            "The result returned may not be a `1`; "
            "it may be a `2` or a saddle point."
        ),
    }

    options = {
        "MaxIterations": "100",
        "Method": "Automatic",
        "AccuracyGoal": "Automatic",
        "PrecisionGoal": "Automatic",
        "StepMonitor": "None",
        "EvaluationMonitor": "None",
        "Jacobian": "Automatic",
    }

    def eval(self, f, x, x0, evaluation: Evaluation, options: dict):
        "%(name)s[f_, {x_, x0_}, OptionsPattern[]]"
        # This is needed to get the right messages
        options["_isfindmaximum"] = self.__class__ is FindMaximum
        # First, determine x0 and x
        x0 = eval_N(x0, evaluation)
        # deal with non 1D problems.
        if isinstance(x0, Expression) and x0._head is SymbolList:
            options["_x0"] = x0.elements
            x0 = x0.elements[0]
        if not isinstance(x0, Number):
            evaluation.message(self.get_name(), "snum", x0)
            return
        x_name = x.get_name()
        if not x_name:
            evaluation.message(self.get_name(), "sym", x, 2)
            return

        # Now, get the explicit form of f, depending of x
        # keeping x without evaluation (Like inside a "Block[{x},f])
        f = dynamic_scoping(lambda ev: f.evaluate(ev), {x_name: None}, evaluation)
        # If after evaluation, we get an "Equal" expression,
        # convert it in a function by subtracting both
        # members. Again, ensure the scope in the evaluation
        if f.get_head_name() == "System`Equal":
            f = Expression(
                SymbolPlus,
                f.elements[0],
                Expression(SymbolTimes, IntegerM1, f.elements[1]),
            )
            f = dynamic_scoping(lambda ev: f.evaluate(ev), {x_name: None}, evaluation)

        # Determine the method
        method = options["System`Method"]
        if isinstance(method, Expression):
            if method.get_head() is SymbolList:
                method = method.elements[0]
        if isinstance(method, Symbol):
            method = method.get_name().split("`")[-1]
        elif isinstance(method, String):
            method = method.value
        if not isinstance(method, str):
            evaluation.message(
                self.get_name(),
                "bdmthd",
                method,
                [String(m) for m in self.methods.keys()],
            )
            return

        # Determine the "jacobian"s
        if (
            method in ("Newton", "Automatic")
            and options["System`Jacobian"] is SymbolAutomatic
        ):

            def diff(evaluation):
                return Expression(SymbolD, f, x).evaluate(evaluation)

            d = dynamic_scoping(diff, {x_name: None}, evaluation)
            options["System`Jacobian"] = d

        method_caller = self.methods.get(method, None)
        if method_caller is None:
            evaluation.message(
                self.get_name(),
                "bdmthd",
                method,
                [String(m) for m in self.methods.keys()],
            )
            return
        try:
            x0, success = method_caller(f, x0, x, options, evaluation)
        except ValueError:
            # Non-numerical evaluation
            return evaluation.current_expression

        if isinstance(x0, tuple):
            return ListExpression(
                x0[1],
                ListExpression(Expression(SymbolRule, x, x0[0])),
            )
        else:
            return ListExpression(Expression(SymbolRule, x, x0))

    def eval_with_x_tuple(self, f, xtuple, evaluation: Evaluation, options: dict):
        "%(name)s[f_, xtuple_, OptionsPattern[]]"
        f_val = f.evaluate(evaluation)
        if f_val.has_form(SymbolEqual, 2):
            f = Expression(SymbolPlus, f_val.elements[0], f_val.elements[1])

        xtuple_value = xtuple.evaluate(evaluation)
        if xtuple_value.has_form(SymbolList, None):
            nelements = len(xtuple_value.elements)
            if nelements == 2:
                x, x0 = xtuple.evaluate(evaluation).elements
            elif nelements == 3:
                x, x0, x1 = xtuple.evaluate(evaluation).elements
                options["$$Region"] = (x0, x1)
            else:
                return
            return self.eval(f, x, x0, evaluation, options)
        return


class FindMaximum(_BaseFinder):
    r"""
    <url>:WMA link:https://reference.wolfram.com/language/ref/FindMaximum.html</url>

    <dl>
    <dt>'FindMaximum'[$f$, {$x$, $x_0$}]
        <dd>searches for a numerical maximum of $f$, starting from '$x$=$x_0$'.
    </dl>

    'FindMaximum' by default uses Newton\'s method, so the function of \
    interest should have a first derivative.

    >> FindMaximum[-(x-3)^2+2., {x, 1}]
     : Encountered a gradient that is effectively zero. The result returned may not be a maximum; it may be a minimum or a saddle point.
     = {2., {x ⇾ 3.}}
    >> FindMaximum[-10*^-30 *(x-3)^2+2., {x, 1}]
     : Encountered a gradient that is effectively zero. The result returned may not be a maximum; it may be a minimum or a saddle point.
     = {2., {x ⇾ 3.}}
    >> FindMaximum[Sin[x], {x, 1}]
     = {1., {x ⇾ 1.5708}}
    >> phi[x_?NumberQ]:=NIntegrate[u, {u, 0., x}, Method->"Internal"];
    >> Quiet[FindMaximum[-phi[x] + x, {x, 1.2}, Method->"Newton"]]
     = {0.5, {x ⇾ 1.00001}}
    >> Clear[phi];
    For a not-so-well-behaved function, the result can be less accurate:
    >> FindMaximum[-Exp[-1/x^2]+1., {x,1.2}, MaxIterations->2]
     : The maximum number of iterations was exceeded. The result might be inaccurate.
     = ...
    """

    methods = {}
    messages = _BaseFinder.messages.copy()
    summary_text = "local maximum optimization"
    try:
        from mathics.eval.numbers.calculus.optimizers import (
            native_local_optimizer_methods,
        )

        methods.update(native_local_optimizer_methods)
    except Exception:
        pass
    try:
        from mathics.builtin.scipy_utils.optimizers import scipy_optimizer_methods

        methods.update(scipy_optimizer_methods)
    except Exception:
        pass


class FindMinimum(_BaseFinder):
    r"""
    <url>:WMA link:
    https://reference.wolfram.com/language/ref/FindMinimum.html</url>

    <dl>
    <dt>'FindMinimum'[$f$, {$x$, $x_0$}]
        <dd>searches for a numerical minimum of $f$, starting from '$x$=$x_0$'.
    </dl>

    'FindMinimum' by default uses Newton\'s method, so the function of \
    interest should have a first derivative.


    >> FindMinimum[(x-3)^2+2., {x, 1}]
     : Encountered a gradient that is effectively zero. The result returned may not be a minimum; it may be a maximum or a saddle point.
     = {2., {x ⇾ 3.}}
    >> FindMinimum[10*^-30 *(x-3)^2+2., {x, 1}]
     : Encountered a gradient that is effectively zero. The result returned may not be a minimum; it may be a maximum or a saddle point.
     = {2., {x ⇾ 3.}}
    >> FindMinimum[Sin[x], {x, 1}]
     = {-1., {x ⇾ -1.5708}}
    >> phi[x_?NumberQ]:=NIntegrate[u,{u,0,x}, Method->"Internal"];
    >> Quiet[FindMinimum[phi[x]-x,{x, 1.2}, Method->"Newton"]]
     = {-0.5, {x ⇾ 1.00001}}
    >> Clear[phi];
    For a not-so-well-behaved function, the result can be less accurate:
    >> FindMinimum[Exp[-1/x^2]+1., {x,1.2}, MaxIterations->2]
     : The maximum number of iterations was exceeded. The result might be inaccurate.
     =  ...
    """

    methods = {}
    messages = _BaseFinder.messages.copy()
    summary_text = "local minimum optimization"
    try:
        from mathics.eval.numbers.calculus.optimizers import (
            native_local_optimizer_methods,
            native_optimizer_messages,
        )

        methods.update(native_local_optimizer_methods)
        messages.update(native_optimizer_messages)
    except Exception:
        pass
    try:
        from mathics.builtin.scipy_utils.optimizers import scipy_optimizer_methods

        methods.update(scipy_optimizer_methods)
    except Exception:
        pass


class FindRoot(_BaseFinder):
    r"""
    <url>:WMA link:https://reference.wolfram.com/language/ref/FindRoot.html</url>

    <dl>
      <dt>'FindRoot'[$f$, {$x$, $x_0$}]
      <dd>searches for a numerical root of $f$, starting from '$x$=$x_0$'.

      <dt>'FindRoot'[$lhs$ == $rhs$, {$x$, $x_0$}]
      <dd>tries to solve the equation '$lhs$ == $rhs$'.
    </dl>

    'FindRoot' by default uses Newton\'s method, so the function of interest \
    should have a first derivative.

    >> FindRoot[Cos[x], {x, 1}]
     = {x ⇾ 1.5708}
    >> FindRoot[Sin[x] + Exp[x],{x, 0}]
     = {x ⇾ -0.588533}

    >> FindRoot[Sin[x] + Exp[x] == Pi,{x, 0}]
     = {x ⇾ 0.866815}

    'FindRoot' has attribute 'HoldAll' and effectively uses 'Block' to localize $x$.
    However, in the result, $x$ will eventually still be replaced by its value.
    >> x = "I am the result!";
    >> FindRoot[Tan[x] + Sin[x] == Pi, {x, 1}]
     = {I am the result! ⇾ 1.14911}
    >> Clear[x]

    'FindRoot' stops after 100 iterations:
    >> FindRoot[x^2 + x + 1, {x, 1}]
     : The maximum number of iterations was exceeded. The result might be inaccurate.
     = {x ⇾ -1.}

    Find complex roots:
    >> FindRoot[x ^ 2 + x + 1, {x, -I}]
     = {x ⇾ -0.5 - 0.866025 I}

    The function has to return numerical values:
    >> FindRoot[f[x] == 0, {x, 0}]
     : The function value is not a number at x = 0..
     = FindRoot[f[x] - 0, {x, 0}]

    The derivative must not be 0:
    >> FindRoot[Sin[x] == x, {x, 0}]
     : Encountered a singular derivative at the point x = 0..
     = ...


    >> FindRoot[x^2 - 2, {x, 1,3}, Method->"Secant"]
     = {x ⇾ 1.41421}
    """

    rules = {
        "FindRoot[lhs_ == rhs_, {x_, xs_}, opt:OptionsPattern[]]": "FindRoot[lhs-rhs, {x, xs}, opt]",
        "FindRoot[lhs_ == rhs_, x__, opt:OptionsPattern[]]": "FindRoot[lhs-rhs, x, opt]",
    }
    messages = _BaseFinder.messages.copy()
    methods = {}
    summary_text = "look for a root of an equation or a zero of a numerical expression."

    try:
        from mathics.eval.numbers.calculus.optimizers import (
            native_findroot_messages,
            native_findroot_methods,
        )
    except Exception:
        pass
    else:
        methods.update(native_findroot_methods)
        messages.update(native_findroot_messages)

    try:
        from mathics.builtin.scipy_utils.optimizers import (
            scipy_findroot_methods,
            update_findroot_messages,
        )

    except Exception:
        pass
    else:
        methods.update(scipy_findroot_methods)
        messages = _BaseFinder.messages.copy()
        update_findroot_messages(messages)


# Move to mathics.builtin.domains...
class Integers(Builtin):
    """

    <url>:WMA link:https://reference.wolfram.com/language/ref/Integers.html</url>

    <dl>
      <dt>'Integers'
      <dd>the domain of integer numbers, as in $x$ in Integers.
    </dl>

    Limit a solution to integer numbers:
    >> Solve[-4 - 4 x + x^4 + x^5 == 0, x, Integers]
     = {{x ⇾ -1}}
    >> Solve[x^4 == 4, x, Integers]
     = {}
    """

    summary_text = "the domain integers numbers"


class Integrate(SympyFunction):
    r"""
    <url>:Integral:https://en.wikipedia.org/wiki/Integral</url> (<url>:SymPy:
    https://docs.sympy.org/latest/modules/integrals/integrals.html</url>, \
    <url>:WMA:
    https://reference.wolfram.com/language/ref/Integrate.html</url>)

    <dl>
      <dt>'Integrate'[$f$, $x$]
      <dd>integrates $f$ with respect to $x$. The result does not contain the \
      additive integration constant.

      <dt>'Integrate'[$f$, {$x$, $a$, $b$}]
      <dd>computes the definite integral of $f$ with respect to $x$ from $a$ to $b$.
    </dl>

    Integrate a polynomial:
    >> Integrate[6 x ^ 2 + 3 x ^ 2 - 4 x + 10, x]
     = x (10 - 2 x + 3 x ^ 2)

    Integrate trigonometric functions:
    >> Integrate[Sin[x] ^ 5, x]
     = Cos[x] (-1 + 2 Cos[x] ^ 2 / 3 - Cos[x] ^ 4 / 5)

    Definite integrals:
    >> Integrate[x ^ 2 + x, {x, 1, 3}]
     = 38 / 3
    >> Integrate[Sin[x], {x, 0, Pi/2}]
     = 1

    Some other integrals:
    >> Integrate[1 / (1 - 4 x + x^2), x]
     = Sqrt[3] (-Log[-2 + Sqrt[3] + x] + Log[-2 - Sqrt[3] + x]) / 6
    >> Integrate[4 Sin[x] Cos[x], x]
     = 2 Sin[x] ^ 2

    >> Integrate[-Infinity, {x, 0, Infinity}]
     = -Infinity

    Integrating something ill-defined returns the expression untouched:

    >> Integrate[1, {x, Infinity, 0}]
     = Integrate[1, {x, Infinity, 0}]

    Here how is an example of converting integral equation to TeX:
    >> Integrate[f[x^2], {x, a, b}] // TeXForm
     = \int_a^b f\left(x^2\right) \, dx

    Sometimes there is a loss of precision during integration.
    You can check the precision of your result with the following sequence \
    of commands.
    >> Integrate[Abs[Sin[phi]], {phi, 0, 2Pi}] // N
     = 4.
     >> % // Precision
     = MachinePrecision

    >> Integrate[ArcSin[x / 3], x]
     = Sqrt[9 - x ^ 2] + x ArcSin[x / 3]

    >> Integrate[f'[x], {x, a, b}]
     = -f[a] + f[b]
    and,
    >> D[Integrate[f[u, x],{u, a[x], b[x]}], x]
     = Integrate[Derivative[0, 1][f][u, x], {u, a[x], b[x]}] - f[a[x], x] a'[x] + f[b[x], x] b'[x]
    >> N[Integrate[Sin[Exp[-x^2 /2 ]],{x,1,2}]]
     = 0.330804
    """

    # Reinstate as a unit test or describe why it should be an example and fix.
    # >> Integrate[x/Exp[x^2/t], {x, 0, Infinity}]
    # = ConditionalExpression[t / 2, Abs[Arg[t]] < Pi / 2]
    # This should work after merging the more sophisticated predicate_evaluation routine
    # be merged...
    # >> Assuming[Abs[Arg[t]] < Pi / 2, Integrate[x/Exp[x^2/t], {x, 0, Infinity}]]
    # = t / 2
    attributes = A_PROTECTED | A_READ_PROTECTED

    options = {
        "Assumptions": "$Assumptions",
        "GenerateConditions": "Automatic",
        "PrincipalValue": "False",
    }

    messages = {
        "idiv": "Integral of `1` does not converge on `2`.",
        "ilim": "Invalid integration variable or limit(s).",
        "iconstraints": "Additional constraints needed: `1`",
    }

    rules = {
        "N[Integrate[f_, x__List]]": "NIntegrate[f, x]",
        "Integrate[list_List, x_]": "Integrate[#, x]& /@ list",
        "MakeBoxes[Integrate[f_, x_], form:StandardForm|TraditionalForm]": r"""RowBox[{"\[Integral]","\[InvisibleTimes]", MakeBoxes[f, form], "\[InvisibleTimes]",
                RowBox[{"\[DifferentialD]", MakeBoxes[x, form]}]}]""",
        "MakeBoxes[Integrate[f_, {x_, a_, b_}], "
        "form:StandardForm|TraditionalForm]": r"""RowBox[{SubsuperscriptBox["\[Integral]", MakeBoxes[a, form],
                MakeBoxes[b, form]], "\[InvisibleTimes]" , MakeBoxes[f, form], "\[InvisibleTimes]",
                RowBox[{"\[DifferentialD]", MakeBoxes[x, form]}]}]""",
    }

    summary_text = "symbolic integrals in one or more dimensions"
    sympy_name = "Integral"

    def prepare_sympy(self, elements):
        if len(elements) == 2:
            x = elements[1]
            if x.has_form(SymbolList, 3):
                return [elements[0]] + x.elements
        return elements

    def from_sympy(self, elements: tuple[BaseElement, ...]) -> Expression:
        args = []
        for element in elements[1:]:
            if element.has_form(SymbolList, 1):
                # {x} -> x
                args.append(element.elements[0])
            else:
                args.append(element)
        new_elements = [elements[0]] + args
        return Expression(Symbol(self.get_name()), *new_elements)

    def eval(self, f, xs, evaluation: Evaluation, options: dict):  # type: ignore[override]
        "Integrate[f_, xs__, OptionsPattern[]]"
        f_sympy = f.to_sympy()
        if f_sympy is None or isinstance(f_sympy, SympyExpression):
            return

        if f_sympy.is_infinite:
            return Expression(SymbolIntegrate, Integer1, xs).evaluate(evaluation) * f
        xs = xs.get_sequence()
        vars = []
        prec = None
        for x in xs:
            if x.has_form(SymbolList, 3):
                x, a, b = x.elements
                prec_a = get_precision(a)
                prec_b = get_precision(b)
                if prec_a is not None and prec_b is not None:
                    prec_new = min(prec_a, prec_b)
                    if prec is None or prec_new < prec:
                        prec = prec_new
                a = a.to_sympy()
                b = b.to_sympy()
                if a is None or b is None:
                    return
            else:
                a = b = None
            if not x.get_name():
                evaluation.message("Integrate", "ilim")
                return
            x = x.to_sympy()
            if x is None:
                return
            if a is None or b is None:
                vars.append(x)
            else:
                vars.append((x, a, b))
        try:
            proj_result = eval_projective_integrate(f_sympy, vars)
            if proj_result is not None:
                return from_sympy(proj_result)
            sympy_result = tracing.run_sympy(sympy.integrate, f_sympy, *vars)
        except sympy.PolynomialError:
            return
        except ValueError:
            # e.g. ValueError: can't raise polynomial to a negative power
            return
        except NotImplementedError:
            # e.g. NotImplementedError: Result depends on the sign of
            # -sign(_u`j)*sign(_u`w)
            return
        except TypeError:
            # SymPy can give this. For example:
            # Integrate[-Infinity, {x, 0, Infinity}]
            return
        if prec is not None and isinstance(sympy_result, sympy.Integral):
            # TODO MaxExtraPrecision -> maxn
            sympy_result = sympy_result.evalf(dps(prec))

        result: Optional[BaseElement] = from_sympy(sympy_result)
        # If we obtain an atom (number or symbol)
        # just return...
        if isinstance(result, Atom):
            return result
        # If the result is defined as a Piecewise expression,
        # use ConditionalExpression.
        # This does not work now because the form sympy returns the values

        local_assumptions = options.get("System`Assumptions", None)
        old_assumptions = None
        if local_assumptions and local_assumptions is not Symbol("$Assumptions"):
            old_assumptions = evaluation.definitions.get_ownvalues(
                "System`$Assumptions"
            )
            assuming = local_assumptions.evaluate(evaluation)
            evaluation.definitions.set_ownvalue("System`$Assumptions", assuming)
        # Set the $Assumptions

        if (
            result is not None
            and result.get_head_name() == "System`Piecewise"
            and isinstance(result, Expression)
        ):
            cases = result.elements[0].elements
            if len(result.elements) == 1:
                if cases[-1].elements[1] is SymbolTrue:
                    default = cases[-1].elements[0]
                    cases = result.elements[0].elements[:-1]
                else:
                    default = SymbolUndefined
            else:
                cases = result.elements[0].elements
                default = result.elements[1]
            if default.has_form(SymbolIntegrate, None):
                if default.elements[0] == f:
                    default = SymbolUndefined
            simplified_cases = []
            for case in cases:
                # TODO: if something like 0^n or 1/expr appears,
                # put the condition n!=0 or expr!=0 accordingly in the list of
                # conditions...
                cond = Expression(SymbolSimplify, case.elements[1]).evaluate(evaluation)
                resif = Expression(SymbolSimplify, case.elements[0]).evaluate(
                    evaluation
                )
                if cond is SymbolTrue:
                    if old_assumptions:
                        evaluation.definitions.set_ownvalue(
                            "System`$Assumptions", old_assumptions
                        )
                    return resif
                if (
                    isinstance(resif, Expression)
                    and resif.has_form(SymbolConditionalExpression, 2)
                    and cond is not None
                ):
                    cond = Expression(SymbolAnd, resif.elements[1], cond)
                    cond = Expression(SymbolSimplify, cond).evaluate(evaluation)
                    resif = resif.elements[0]
                simplified_cases.append(ListExpression(resif, cond))
            cases = simplified_cases
            if default is SymbolUndefined and len(cases) == 1:
                cases = cases[0]
                result = Expression(SymbolConditionalExpression, *(cases.elements))
            elif isinstance(result._head, Symbol):
                # FIXME: there is a bug in from_sympy which is leaving an integer
                # untranslated. Fix this and we can use Expression()
                result = to_expression(result._head, cases, default)
            else:
                raise NotImplementedError
        else:
            if (
                isinstance(result, Expression)
                and result.get_head() is SymbolIntegrate
                and result.elements[0].evaluate(evaluation).sameQ(f)
            ):
                # Sympy returned the same expression, so it can't be evaluated.
                if old_assumptions:
                    evaluation.definitions.set_ownvalue(
                        "System`$Assumptions", old_assumptions
                    )
                return
            if result is not None:
                result = Expression(SymbolSimplify, result)
                result = result.evaluate(evaluation)

        if old_assumptions:
            evaluation.definitions.set_ownvalue("System`$Assumptions", old_assumptions)
        return result

    def eval_D(self, func, domain, var, evaluation: Evaluation, options: dict):
        """D[%(name)s[func_, domain__, OptionsPattern[%(name)s]], var_Symbol]"""
        return eval_D_to_Integral(
            func, domain, var, evaluation, options, SymbolIntegrate
        )


# FIXME: Limit has changed a bit, so that it now can return
# Intervals which we do not support. See also SymPy conversion
# of SymPy's AccumulationBounds in mathics.core.convert.sympy
class Limit(Builtin):
    """

    <url>:Limit:
    https://en.wikipedia.org/wiki/Limit_(mathematics)</url> (<url>
    :WMA link:https://reference.wolfram.com/language/ref/Limit.html</url>)

    <dl>
      <dt>'Limit'[$expr$, $x$->$x_0$]
      <dd>gives the limit of $expr$ as $x$ approaches $x_0$.

      <dt>'Limit'[$expr$, $x$->$x_0$, Direction->1]
      <dd>approaches $x_0$ from smaller values.

      <dt>'Limit'[$expr$, $x$->$x_0$, Direction->-1]
      <dd>approaches $x_0$ from larger values.
    </dl>

    >> Limit[x, x->2]
     = 2

    >> Limit[Sin[x] / x, x->0]
     = 1

    The limit value can change depending on which direction the \
    limit is approached from.

    Consider this inverse $x$ function:

    >> Plot[1/x, {x, -10, +10}]
     = -Graphics-

    When coming to zero from positive values:
    >> Limit[1/x, x->0, Direction->-1]
     = Infinity

    But when coming to zero from negative values:
    >> Limit[1/x, x->0, Direction->1]
     = -Infinity

    A limit can be <url>:Indeterminate:
    /doc/reference-of-built-in-symbols/integer-and-number-theoretical-functions/mathematical-constants/indeterminate/</url>:
    >> Limit[Tan[x], x->Infinity]
     = Indeterminate
    """

    attributes = A_LISTABLE | A_PROTECTED

    eval_error = Builtin.generic_argument_error
    expected_args = (2, 3)

    messages = {
        "ldir": "Value of Direction -> `1` should be -1 or 1.",
    }
    options = {
        "Direction": "1",
    }

    summary_text = "directed and undirected limits"

    def eval(self, expr, x, x0, evaluation: Evaluation, options={}):
        "Limit[expr_, x_->x0_, OptionsPattern[Limit]]"

        expr = expr.to_sympy()
        x = x.to_sympy()
        x0 = x0.to_sympy()

        if expr is None or x is None or x0 is None:
            return

        direction = self.get_option(options, "Direction", evaluation)
        value = direction.int_value
        if value == -1:
            dir_sympy = "+"
        elif value == 1:
            dir_sympy = "-"
        else:
            evaluation.message("Limit", "ldir", direction)
            return

        try:
            result = tracing.run_sympy(sympy.limit, expr, x, x0, dir_sympy)
        except sympy.PoleError:
            pass
        except RuntimeError:
            # Bug in SymPy: RuntimeError: maximum recursion depth exceeded
            # while calling a Python object
            pass
        except NotImplementedError:
            pass
        except TypeError:
            # Unknown SymPy0.7.6 bug
            pass
        else:
            return from_sympy(result)


class NIntegrate(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/NIntegrate.html</url>

    <dl>
       <dt>'NIntegrate'[$expr$, $interval$]
       <dd>returns a numeric approximation to the definite integral of $expr$ with \
           limits $interval$ and with a precision of $prec$ digits.

        <dt>'NIntegrate'[$expr$, $interval_1$, $interval_2$, ...]
        <dd>returns a numeric approximation to the multiple integral of $expr$ with \
            limits $interval_1$, $interval_2$ and with a precision of $prec$ digits.
    </dl>

    >> NIntegrate[Exp[-x],{x,0,Infinity},Tolerance->1*^-6, Method->"Internal"]
     = 1.
    >> NIntegrate[Exp[x],{x,-Infinity, 0},Tolerance->1*^-6, Method->"Internal"]
     = 1.
    >> NIntegrate[Exp[-x^2/2.],{x,-Infinity, Infinity},Tolerance->1*^-6, Method->"Internal"]
     = 2.5066...

    """

    # ## The Following tests fails if sympy is not installed.
    # >> Table[1./NIntegrate[x^k,{x,0,1},Tolerance->1*^-6], {k,0,6}]
    # : The specified method failed to return a number. Falling back into the internal evaluator.
    # = {1., 2., 3., 4., 5., 6., 7.}

    # >> NIntegrate[1 / z, {z, -1 - I, 1 - I, 1 + I, -1 + I, -1 - I}, Tolerance->1.*^-4]
    # ## = 6.2832 I

    # Integrate singularities with weak divergences:
    # >> Table[ NIntegrate[x^(1./k-1.), {x,0,1.}, Tolerance->1*^-6], {k,1,7.}]
    # = {1., 2., 3., 4., 5., 6., 7.}

    # Multiple Integrals :
    # >> NIntegrate[x * y,{x, 0, 1}, {y, 0, 1}]
    # = 0.25

    messages = {
        "bdmtd": "The Method option should be a built-in method name.",
        "inumr": (
            "The integrand `1` has evaluated to non-numerical "
            + "values for all sampling points in the region "
            + "with boundaries `2`"
        ),
        "nlim": "`1` = `2` is not a valid limit of integration.",
        "ilim": "Invalid integration variable or limit(s) in `1`.",
        "mtdfail": (
            "The specified method failed to return a "
            + "number. Falling back into the internal "
            + "evaluator."
        ),
        "cmpint": ("Integration over a complex domain is not " + "implemented yet"),
    }

    methods = {
        "Automatic": (None, False),
    }
    options = {
        "Method": '"Automatic"',
        "Tolerance": "1*^-10",
        "Accuracy": "1*^-10",
        "MaxRecursion": "10",
    }

    summary_text = "numerical integration in one or several variables"

    try:
        # builtin integrators
        from mathics.eval.numbers.calculus.integrators import (
            integrator_messages,
            integrator_methods,
        )

        methods.update(integrator_methods)
        messages.update(integrator_messages)
    except Exception:
        pass

    try:
        # scipy integrators
        from mathics.builtin.scipy_utils.integrators import (
            scipy_nintegrate_messages,
            scipy_nintegrate_methods,
        )

        methods.update(scipy_nintegrate_methods)
        messages.update(scipy_nintegrate_messages)
    except Exception:
        pass

    messages.update(
        {
            "bdmtd": "The Method option should be a "
            + r"built-in method name in {\`"
            + r"\`, \`".join(list(methods))
            + r"\`}. Using \`Automatic\`."
        }
    )

    def eval_with_func_domain(
        self, func, domain, evaluation: Evaluation, options: dict
    ):
        "%(name)s[func_, domain__, OptionsPattern[%(name)s]]"
        if number_is_zero(func):
            return Integer0
        method = options["System`Method"].evaluate(evaluation)
        method_options = {}
        if method.has_form(SymbolList, 2):
            method = method.elements[0]
            method_options.update(method.elements[1].get_option_values())
        if isinstance(method, String):
            method = method.value
        elif isinstance(method, Symbol):
            method = method.get_name()
            # strip context
            method = method[method.rindex("`") + 1 :]
        else:
            evaluation.message("NIntegrate", "bdmtd", method)
            return
        tolerance = options["System`Tolerance"].evaluate(evaluation)
        tolerance = float(tolerance.value)
        accuracy = options["System`Accuracy"].evaluate(evaluation)
        accuracy = accuracy.value
        maxrecursion = options["System`MaxRecursion"].evaluate(evaluation)
        maxrecursion = maxrecursion.value
        nintegrate_method = self.methods.get(method, None)
        if nintegrate_method is None:
            evaluation.message("NIntegrate", "bdmtd", method)
            nintegrate_method = self.methods.get("Automatic")
        if type(nintegrate_method) is tuple:
            nintegrate_method, is_multidimensional = nintegrate_method
        else:
            is_multidimensional = False

        domain = decompose_domain(domain, evaluation)
        if not domain:
            return
        if not isinstance(domain, list):
            domain = [domain]

        coords = [axis[0] for axis in domain]
        # If any of the points in the integration domain is complex,
        # stop the evaluation...
        if any(c.get_head_name() == "System`List" for c in coords):
            evaluation.message("NIntegrate", "cmpint")
            return

        integrand, cargs = expression_to_callable_and_args(func, coords, evaluation)

        if integrand is None:
            evaluation.message("inumer", func, domain)
            return
        results = []
        for subdomain in product(*[axis[1] for axis in domain]):
            # On each subdomain, check if the region is bounded.
            # If not, implement a coordinate map
            func2 = integrand
            subdomain2 = []
            coordtransform = []
            nulldomain = False
            for i, r in enumerate(subdomain):
                a = r[0].evaluate(evaluation)
                b = r[1].evaluate(evaluation)
                if a == b:
                    nulldomain = True
                    break
                elif a.get_head_name() == "System`DirectedInfinity":
                    if b.get_head_name() == "System`DirectedInfinity":
                        a = a.to_python()
                        b = b.to_python()
                        le = 1 - MACHINE_EPSILON
                        if a == b:
                            nulldomain = True
                            break
                        elif a < b:
                            subdomain2.append([-le, le])
                        else:
                            subdomain2.append([le, -le])
                        coordtransform.append(
                            (np.arctanh, lambda u: 1.0 / (1.0 - u**2))
                        )
                    else:
                        if not is_numeric(b, evaluation):
                            evaluation.message("nlim", coords[i], b)
                            return
                        z = a.elements[0].value
                        b = b.value
                        subdomain2.append([MACHINE_EPSILON, 1.0])
                        coordtransform.append(
                            (lambda u: b - z + z / u, lambda u: -z * u ** (-2.0))
                        )
                elif b.get_head_name() == "System`DirectedInfinity":
                    if not is_numeric(a, evaluation):
                        evaluation.message("nlim", coords[i], a)
                        return
                    a = a.value
                    z = b.elements[0].value
                    subdomain2.append([MACHINE_EPSILON, 1.0])
                    coordtransform.append(
                        (lambda u: a - z + z / u, lambda u: z * u ** (-2.0))
                    )
                elif is_numeric(a, evaluation) and is_numeric(b, evaluation):
                    a = eval_N(a, evaluation).value
                    b = eval_N(b, evaluation).value
                    subdomain2.append([a, b])
                    coordtransform.append(None)
                else:
                    for x in (a, b):
                        if not is_numeric(x, evaluation):
                            evaluation.message("nlim", coords[i], x)
                    return

            if nulldomain:
                continue
            if any(coordtransform):

                def func2_(*u):
                    x_u = (
                        x[0](u[i]) if x else u[i] for i, x in enumerate(coordtransform)
                    )
                    punctual_value = integrand(*x_u)
                    jac_factors = tuple(
                        jac[1](u[i]) for i, jac in enumerate(coordtransform) if jac
                    )
                    val_jac = np.prod(jac_factors)
                    return punctual_value * val_jac

                func2 = func2_
            opts = {
                "acur": accuracy,
                "tol": tolerance,
                "maxrec": maxrecursion,
            }
            opts.update(method_options)
            try:
                if len(subdomain2) > 1:
                    if is_multidimensional:
                        nintegrate_method(func2, subdomain2, **opts)
                    else:
                        val = _fubini(
                            func2, subdomain2, integrator=nintegrate_method, **opts
                        )
                else:
                    val = nintegrate_method(func2, *(subdomain2[0]), **opts)
            except Exception:
                val = None

            if val is None:
                evaluation.message("NIntegrate", "mtdfail")
                if len(subdomain2) > 1:
                    val = _fubini(
                        func2,
                        subdomain2,
                        integrator=_internal_adaptative_simpsons_rule,
                        **opts,
                    )
                else:
                    try:
                        val = _internal_adaptative_simpsons_rule(
                            func2, *(subdomain2[0]), **opts
                        )
                    except Exception:
                        return None
            results.append(val)

        result = sum([r[0] for r in results])
        # error = sum([r[1] for r in results]) -> use it when accuracy
        #                                         be implemented...
        return from_python(result)

    def eval_D(self, func, domain, var, evaluation: Evaluation, options: dict):
        """D[%(name)s[func_, domain__, OptionsPattern[%(name)s]], var_Symbol]"""
        return eval_D_to_Integral(
            func, domain, var, evaluation, options, SymbolNIntegrate
        )


class O_(Builtin):
    """

    <url>:WMA link:https://reference.wolfram.com/language/ref/O.html</url>

    <dl>
      <dt>'O[$x$]^n'
      <dd> Represents a term of order $x^n$.
      <dd> O[x]^n is generated to represent omitted higher-order terms in \
           power series.
    </dl>

    >> Series[1/(1-x),{x,0,2}]
     = 1 + x + x ^ 2 + O[x] ^ 3

    When called alone, a `SeriesData` expression is built:
    >> O[x] // FullForm
     = SeriesData[x, 0, {}, 1, 1, 1]

    """

    name = "O"
    rules = {
        "O[x_Symbol]": "SeriesData[x, 0, {}, 1, 1, 1]",
    }
    summary_text = "symbolic representation of a higher-order series term"


class Reals(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/Reals.html</url>

    <dl>
    <dt>'Reals'
        <dd>is the domain real numbers, as in $x$ in Reals.
    </dl>

    Limit a solution to real numbers:
    >> Solve[x^3 == 1, x, Reals]
     = {{x ⇾ 1}}
    """

    summary_text = "the domain of the Real numbers"


class Root(SympyFunction):
    """

    <url>:WMA link:https://reference.wolfram.com/language/ref/Root.html</url>

    <dl>
      <dt>'Root'[$f$, $i$]
      <dd>represents the i-th complex root of the polynomial $f$.
    </dl>

    >> Root[#1 ^ 2 - 1&, 1]
     = -1
    >> Root[#1 ^ 2 - 1&, 2]
     = 1

    Roots that can't be represented by radicals:
    >> Root[#1 ^ 5 + 2 #1 + 1&, 2]
     = Root[1 + 2 #1 + #1 ^ 5&, 2]
    """

    messages = {
        "nuni": "Argument `1` at position 1 is not a univariate polynomial function",
        "nint": "Argument `1` at position 2 is not an integer",
        "iidx": "Argument `1` at position 2 is out of bounds",
    }

    summary_text = "compute the i-th root of a polynomial."
    sympy_name = "CRootOf"

    def eval(self, f, i, evaluation: Evaluation):
        "Root[f_, i_]"

        try:
            if not f.has_form(SymbolFunction, 1):
                raise sympy.PolynomialError

            body = f.elements[0]
            poly = body.replace_slots([f, Symbol("_1")], evaluation)
            idx = i.to_sympy() - 1

            # Check for negative indices (they are not allowed in Mathematica)
            if idx < 0:
                evaluation.message("Root", "iidx", i)
                return

            r = tracing.run_sympy(sympy.CRootOf, poly.to_sympy(), idx)
        except sympy.PolynomialError:
            evaluation.message("Root", "nuni", f)
            return
        except TypeError:
            evaluation.message("Root", "nint", i)
            return
        except IndexError:
            evaluation.message("Root", "iidx", i)
            return

        return from_sympy(r)

    def to_sympy(self, expr, **kwargs):
        try:
            if not expr.has_form(SymbolRoot, 2):
                return None

            f = expr.elements[0]

            if not f.has_form(SymbolFunction, 1):
                return None

            body = f.elements[0].replace_slots([f, Symbol("_1")], None)
            poly = body.to_sympy(**kwargs)

            i = expr.elements[1].get_int_value(**kwargs) - 1

            if i is None:
                return None

            return tracing.run_sympy(sympy.CRootOf, poly, i)
        except Exception:
            return None


class RootSum(SympyFunction):
    """
     <url>:WMA link: https://reference.wolfram.com/language/ref/RootSum.html</url>

     <dl>
       <dt>'RootSum'[$f$, $form$]
       <dd>sums $form$[$x$] for all roots of the polynomial $f$[$x$].
     </dl>

    Integrating a rational function of any order:
     >> Integrate[1/(x^5 + 11 x + 1), {x, 1, 3}]
      = -RootSum[-1 - 165 #1 - 9680 #1 ^ 2 - 212960 #1 ^ 3 + 41232181 #1 ^ 5&, (-4 Log[5] + Log[3748721 + 453522741 #1 + 16326568676 #1 ^ 2 + 79825502416 #1 ^ 3 - 3512322106304 #1 ^ 4]) #1&] + RootSum[-1 - 165 #1 - 9680 #1 ^ 2 - 212960 #1 ^ 3 + 41232181 #1 ^ 5&, (-4 Log[5] + Log[3749971 + 453522741 #1 + 16326568676 #1 ^ 2 + 79825502416 #1 ^ 3 - 3512322106304 #1 ^ 4]) #1&]
     >> N[%, 50]
      = 0.051278805184286949884270940103072421286139857553407

     Simplification of 'RootSum' expression
     >> RootSum[#^5 - 11 # + 1 &, (#^2 - 1)/(#^3 - 2 # + c) &]
      = (538 - 88 c + 396 c ^ 2 + 5 c ^ 3 - 5 c ^ 4) / (97 - 529 c - 53 c ^ 2 + 88 c ^ 3 + c ^ 5)

     >> RootSum[#^5 - 3 # - 7 &, Sin] //N//Chop
      = 0.292188

     Use 'Normal' to expand 'RootSum':
     >> RootSum[1+#+#^2+#^3+#^4 &, Log[x + #] &]
      = RootSum[1 + #1 + #1 ^ 2 + #1 ^ 3 + #1 ^ 4&, Log[x + #1]&]
     >> %//Normal
      = Log[-1 / 4 - Sqrt[5] / 4 - I Sqrt[5 / 8 - Sqrt[5] / 8] + x] + Log[-1 / 4 - Sqrt[5] / 4 + I Sqrt[5 / 8 - Sqrt[5] / 8] + x] + Log[-1 / 4 - I Sqrt[5 / 8 + Sqrt[5] / 8] + Sqrt[5] / 4 + x] + Log[-1 / 4 + I Sqrt[5 / 8 + Sqrt[5] / 8] + Sqrt[5] / 4 + x]
    """

    summary_text = "sum polynomial roots"

    def eval(self, f, form, evaluation: Evaluation):  # type: ignore[override]
        "RootSum[f_, form_]"
        return from_sympy(Expression(SymbolRootSum, f, form).to_sympy())

    def to_sympy(self, expr: Expression, **kwargs):
        func = expr.elements[1]
        if not isinstance(func.to_sympy(), sympy.Lambda):
            # eta conversion
            func = Expression(
                SymbolFunction, Expression(func, Expression(SymbolSlot, Integer1))
            )

        poly = expr.elements[0].to_sympy()
        poly_x = sympy.Symbol("poly_x")
        return sympy.RootSum(poly(poly_x), func.to_sympy(), x=poly_x)


class Series(Builtin):
    """
     <url>:WMA link:https://reference.wolfram.com/language/ref/Series.html</url>

     <dl>
       <dt>'Series'[$f$, {$x$, $x_0$, $n$}]
       <dd>Represents the series expansion around '$x$=$x_0$' up to order $n$.
     </dl>

     For elementary expressions, 'Series' returns the explicit power series as a 'SeriesData' expression:
     >> series = Series[Exp[x^2], {x,0,2}]
      = 1 + x ^ 2 + O[x] ^ 3

     The expression created is a 'SeriesData' object:
     >> series // FullForm
      = SeriesData[x, 0, {1, 0, 1}, 0, 3, 1]

     Replacing $x$ with a value produces another 'SeriesData' object:
     >> series /. x->4
      = 1 + 4 ^ 2 + O[4] ^ 3

     'Normal' transforms a 'SeriesData' expression into a polynomial:
     >> series // Normal
      = 1 + x ^ 2
     >> (series // Normal) /. x-> 4
      = 17
     >> Clear[series];

     We can also expand over multiple variables:
     >> Series[Exp[x-y], {x, 0, 2}, {y, 0, 2}]
      = 1 - y + y ^ 2 / 2 + O[y] ^ 3 + (1 - y + y ^ 2 / 2 + O[y] ^ 3) x + (1 / 2 - y / 2 + y ^ 2 / 4 + O[y] ^ 3) x ^ 2 + O[x] ^ 3

    See also <url>
     :'SeriesCoefficient':
     /doc/reference-of-built-in-symbols/integer-and-number-theoretical-functions/calculus/seriescoefficient/</url> and <url>
     :'SeriesData':
     /doc/reference-of-built-in-symbols/integer-and-number-theoretical-functions/calculus/seriesdata/</url>.

    """

    messages = {
        "icm": "Series in `1` to be combined have unequal expansion points `2` and `3`.",
        "serlim": "Series order specification `1` is not a machine-sized integer.",
        "sspec": "Series specification `1` is not a list with three elements.",
    }

    summary_text = "compute power series and asymptotic expansions"

    def eval_series(self, f, x, x0, n, evaluation: Evaluation):
        """Series[f_, {x_Symbol, x0_, n_Integer}]"""
        return build_series(f, x, x0, n, evaluation)

    def eval_multivariate_series(self, f, varspec, evaluation: Evaluation):
        """Series[f_,varspec__List]"""
        lastvar = varspec.elements[-1]
        if not lastvar.has_form(SymbolList, 3):
            return None
        # inner = build_series(f, *(lastvar.elements), evaluation)
        inner = Expression(SymbolSeries, f, lastvar).evaluate(evaluation)
        if inner:
            if len(varspec.elements) == 1:
                return inner
            remain_vars = Expression(SymbolSequence, *varspec.elements[:-1])
            result = self.eval_multivariate_series(inner, remain_vars, evaluation)
            return result
        return None


class SeriesCoefficient(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/SeriesCoefficient.html</url>

    <dl>
      <dt>'SeriesCoefficient'[$series$, $n$]
      <dd>Find the $n$th coefficient in the given $series$.

      <dt>'SeriesCoefficient'[$f$, {$x$, $x_0$, $n$}]
      <dd>Find the ($x$-$x_0$)^n in the expansion of $f$ about the point $x$=$x_0$.
    </dl>

    First we list 5 terms of a series:
    >> Series[Exp[Sin[x]], {x, 0, 5}]
     = 1 + x + x ^ 2 / 2 - x ^ 4 / 8 - x ^ 5 / 15 + O[x] ^ 6

    Now get the $x$^4 coefficient:
    >> SeriesCoefficient[%, 4]
     = -1 / 8

    Do the same thing, but without calling 'Series' first:
    >> SeriesCoefficient[Exp[Sin[x]], {x, 0, 4}]
     = -1 / 8

    >> SeriesCoefficient[2x, {x, 0, 2}]
     = 0

    >> SeriesCoefficient[SeriesData[x, c, Table[i^2, {i, 10}], 7, 17, 3], 14/3]
     = 64
    >> SeriesCoefficient[SeriesData[x, c, Table[i^2, {i, 10}], 7, 17, 3], 6/3]
     = 0
    >> SeriesCoefficient[SeriesData[x, c, Table[i^2, {i, 10}], 7, 17, 3], 17/3]
     = Indeterminate

    See also <url>
    :'Series':
    /doc/reference-of-built-in-symbols/integer-and-number-theoretical-functions/calculus/series/</url> and <url>
    :'SeriesData':
    /doc/reference-of-built-in-symbols/integer-and-number-theoretical-functions/calculus/seriesdata/</url>.
    """

    attributes = A_PROTECTED
    rules = {
        "SeriesCoefficient[f_, {x_Symbol, x0_, n_Integer}]": "SeriesCoefficient[Series[f, {x, x0, n}], n]"
    }
    summary_text = "compute power series coefficient"

    def eval(self, series: Expression, n: Rational, evaluation: Evaluation):
        """SeriesCoefficient[series_SeriesData, n_]"""
        coeffs: ListExpression
        nmin: Integer
        nmax: Integer
        den: Integer
        coeffs, nmin, nmax, den = series.elements[2:]
        index = n.value * den.value - nmin.value
        if index >= nmax.value - nmin.value:
            return SymbolIndeterminate
        if index < 0 or index >= len(coeffs.elements):
            return Integer0
        return coeffs[index]


class SeriesData(Builtin):
    """

    <url>:WMA link:https://reference.wolfram.com/language/ref/SeriesData.html</url>

    <dl>
      <dt>'SeriesData'[$x$, $x_0$, {$a_0$, $a_1$, ...}, $n_{min}$, $n_{max}$, $den$]
      <dd>produces a power series in the variable $x$ about point $x_0$. The \
      $ai$ are the coefficients of the power series. The powers of ($x$-$x_0$) that appear \
      are $n_{min}$/$den$, ($n_{min}$+1)/$den$, ..., $n_{max}$/$den$.
    </dl>

    'SeriesData' is the 'Head' of expressions generated by 'Series':

    >> series = Series[Cosh[x],{x,0,2}]
     = 1 + x ^ 2 / 2 + O[x] ^ 3

    >> Head[series]
     = SeriesData

    >> series // FullForm
     = SeriesData[x, 0, {1, 0, Rational[1, 2]}, 0, 3, 1]

    You can apply certain mathematical operations to 'SeriesData' objects to get \
    new 'SeriesData' objects truncated to the appropriate order.

    >> series + Series[Sinh[x],{x, 0, 3}]
     = 1 + x + x ^ 2 / 2 + O[x] ^ 3

    >> Series[f[x],{x,0,2}] * g[w]
     = f[0] g[w] + g[w] f'[0] x + g[w] f''[0] / 2 x ^ 2 + O[x] ^ 3

    The product of two series in the same neighborhood of the same variable is multiplied:
    >> Series[Exp[-a x],{x,0,2}] * Series[Exp[-b x],{x,0,2}]
     = 1 + (-a - b) x + (a ^ 2 / 2 + a b + b ^ 2 / 2) x ^ 2 + O[x] ^ 3
    >> D[Series[Exp[-a x],{x,0,2}],a]
     = -x + a x ^ 2 + O[x] ^ 3

    See also <url>
    :'Series':
    /doc/reference-of-built-in-symbols/integer-and-number-theoretical-functions/calculus/series/</url> and <url>
    :'SeriesCoefficient':
    /doc/reference-of-built-in-symbols/integer-and-number-theoretical-functions/calculus/seriescoefficient/</url>.
    """

    # TODO: Implement sum, product and composition of series

    summary_text = "compute power series of a variable about a point"

    def eval_reduce(
        self, x, x0, data, nummin: Integer, nummax: Integer, den, evaluation: Evaluation
    ):
        """SeriesData[x_,x0_,data_,nummin_Integer, nummax_Integer, den_Integer]"""
        # This method tries to reduce the series expansion in two ways:
        # if x===x0, evaluates the series
        if x.sameQ(x0):
            nummin_val = nummin.value
            if nummin_val > 0:
                return Integer0
            if nummin_val < 0:
                return SymbolInfinity
            if data.elements:
                return data.elements[0]
            else:
                return Integer0
        # if data has trailing zeros, the method tries to remove them.
        coeffs = data.elements
        len_coeffs = len(coeffs)
        # If the series is trivial, do not do anything:
        if len_coeffs == 0:
            return

        nonzeroidx_left = 0
        nonzeroidx_right = 0
        while nonzeroidx_left < len_coeffs and Integer0.sameQ(coeffs[nonzeroidx_left]):
            nonzeroidx_left = nonzeroidx_left + 1

        len_coeffs = len_coeffs - nonzeroidx_left

        while nonzeroidx_right < len_coeffs and Integer0.sameQ(
            coeffs[-nonzeroidx_right - 1]
        ):
            nonzeroidx_right = nonzeroidx_right + 1

        if nonzeroidx_left == 0 and nonzeroidx_right == 0:
            return
        # if the lower order coeffs vanishes, moves xmin and xmax.
        if nonzeroidx_left:
            nummin = Integer(nummin.int_value + nonzeroidx_left)
        if nonzeroidx_right:
            return Expression(
                SymbolSeriesData,
                x,
                x0,
                from_python(data.elements[nonzeroidx_left:(-nonzeroidx_right)]),
                nummin,
                nummax,
                den,
            )
        else:
            return Expression(
                SymbolSeriesData,
                x,
                x0,
                from_python(data.elements[nonzeroidx_left:]),
                nummin,
                nummax,
                den,
            )

    def eval_plus(
        self,
        x,
        x0,
        data,
        nummin: Integer,
        nummax: Integer,
        den: Integer,
        term,
        evaluation: Evaluation,
    ):
        """Plus[SeriesData[x_, x0_, data_, nummin_Integer, nummax_Integer, den_Integer], term__]"""
        # If the series is null, build a series with the remaining terms
        if all(Integer0.sameQ(element) for element in data.elements):
            if term.get_head() is SymbolSequence:
                term = Expression(SymbolPlus, *term.elements)
            ret = build_series(
                term,
                x,
                x0,
                Integer(nummax.value / den.value),
                evaluation,
            )
            return ret
        series = (
            data,
            nummin.value,
            nummax.value,
            den.value,
        )
        if term.get_head() is SymbolSequence:
            terms = term.elements
        else:
            terms = [term]

        # Tries to convert each term into a series around the same
        # neighbourhood
        incompat_series = []
        max_exponent = Integer(int(series[2] / series[3] + 1))
        for t in terms:
            if Integer0.sameQ(t):
                continue
            # if t.get_head() is not SymbolSeriesData:
            if t.get_head() is SymbolSeriesData:
                y, y0 = t.elements[0:2]
                if y.sameQ(x):
                    if not y0.sameQ(x0):
                        evaluation.message("Series", "icm", x, x0, y0)
                        incompat_series.append(t)
                        continue
                    else:
                        data_y, nmin_y, nmax_y, den_y = t.elements[2:]
                        nmin_val = nmin_y.int_value
                        nmax_val = nmax_y.int_value
                        den_val = den_y.int_value
                        tseries = (data_y, nmin_val, nmax_val, den_val)
                        series_new = series_plus_series(series, tseries)
                        if series_new:
                            series = series_new
                            continue
                        else:
                            incompat_series.append(t)
                            continue
            # If t is not a series or is a series in a different variable,
            # try to convert it into a series in x around x0:
            tnew = build_series(t, x, x0, max_exponent, evaluation)
            tseries = None
            if tnew.get_head() is SymbolSeriesData:
                y, y0, data_y, nmin_y, nmax_y, den_y = tnew.elements
                if y.sameQ(x) and y0.sameQ(x0):
                    nmin_val = nmin_y.int_value
                    nmax_val = nmax_y.int_value
                    den_val = den_y.int_value
                    tseries = (data_y, nmin_val, nmax_val, den_val)

            if tseries is None:
                data_y = ListExpression(t)
                tseries = (data_y, 0, max_exponent.int_value, 1)
            series_new = series_plus_series(series, tseries)
            if series_new:
                series = series_new
            else:
                incompat_series.append(t)

        series_expr = Expression(
            SymbolSeriesData, x, x0, series[0], *[Integer(u) for u in series[1:]]
        )
        if incompat_series:
            series_expr = Expression(SymbolPlus, *incompat_series, series_expr)
        return series_expr

    def eval_times(
        self,
        x,
        x0,
        data: ListExpression,
        nummin: Integer,
        nummax: Integer,
        den: Integer,
        coeff: BaseElement,
        evaluation: Evaluation,
    ):
        """Times[SeriesData[x_, x0_, data_, nummin_, nummax_, den_], coeff__]"""
        series = (
            data,
            nummin.int_value,
            nummax.int_value,
            den.int_value,
        )
        x_pattern = BasePattern.create(x, evaluation=evaluation)
        incompat_series = []
        max_exponent = Integer(int(series[2] / series[3] + 1))
        if coeff.get_head() is SymbolSequence:
            factors = coeff.elements
        else:
            factors = [coeff]

        for factor in factors:
            if Integer0.sameQ(factor):
                return Integer0
            if Integer1.sameQ(factor):
                continue
            if factor.is_free(x_pattern, evaluation):
                newdata = to_mathics_list(
                    *[factor * element for element in data.elements]
                )
                series = (newdata, *series[1:])
                continue
            if factor.get_head() is SymbolSeriesData:
                y, y0 = factor.elements[0:2]
                if y.sameQ(x):
                    if not y0.sameQ(x0):
                        evaluation.message("Series", "icm", x, x0, y0)
                        incompat_series.append(factor)
                        continue
                    else:
                        data_y, nmin_y, nmax_y, den_y = factor.elements[2:]
                        nmin_val = nmin_y.int_value
                        nmax_val = nmax_y.int_value
                        den_val = den_y.int_value
                        tseries = (data_y, nmin_val, nmax_val, den_val)
                        series_new = series_times_series(series, tseries)
                        if series_new:
                            series = series_new
                            continue
                        else:
                            incompat_series.append(factor)
                            continue

            # If t is not a series or is a series in a different variable,
            # try to convert it into a series in x around x0:
            factor_new = build_series(factor, x, x0, max_exponent, evaluation)
            fseries = None
            if factor_new.get_head() is SymbolSeriesData:
                y, y0, data_y, nmin_y, nmax_y, den_y = factor_new.elements
                if y.sameQ(x) and y0.sameQ(x0):
                    nmin_val = nmin_y.int_value
                    nmax_val = nmax_y.int_value
                    den_val = den_y.int_value
                    fseries = (data_y, nmin_val, nmax_val, den_val)

            if fseries is None:
                data_y = ListExpression(factor)
                fseries = (data_y, 0, max_exponent.int_value, 1)
            series_new = series_times_series(series, fseries)
            if series_new:
                series = series_new
            else:
                incompat_series.append(factor)

        series_expr = Expression(
            SymbolSeriesData, x, x0, series[0], *[Integer(u) for u in series[1:]]
        )
        if incompat_series:
            series_expr = Expression(SymbolTimes, *incompat_series, series_expr)
        return series_expr

    def eval_derivative(
        self, x, x0, data, nummin, nummax, den, y, evaluation: Evaluation
    ):
        """D[SeriesData[x_, x0_, data_, nummin_, nummax_, den_], y_]"""
        series = (
            data,
            nummin.int_value,
            nummax.int_value,
            den.int_value,
        )
        if isinstance(y, Symbol):
            order = 1
        elif y.has_form(SymbolList, 2):
            order = y.elements[1].int_value
            y = y.elements[0]
        else:
            return
        while order:
            series = series_derivative(series, x, x0, y, evaluation)
            if series is None:
                return Integer0
            order = order - 1
        result = Expression(
            SymbolSeriesData,
            x,
            x0,
            series[0],
            Integer(series[1]),
            Integer(series[2]),
            Integer(series[3]),
        )
        return result

    def eval_normal(self, x, x0, data, nummin, nummax, den, evaluation: Evaluation):
        """Normal[SeriesData[x_, x0_, data_, nummin_, nummax_, den_]]"""
        new_data = []
        for element in data.elements:
            if element.has_form(SymbolSeriesData, 6):
                element = self.eval_normal(*(element.elements), evaluation)
                if element is None:
                    return
            new_data.extend([element])
        data = new_data
        return Expression(
            SymbolPlus,
            *[
                a * (x - x0) ** ((nummin + Integer(k)) / den)
                for k, a in enumerate(data)
            ],
        )

    def format_series(self, x, x0, data, nmin, nmax, den, evaluation):
        """(OutputForm,StandardForm,TraditionalForm,):SeriesData[
            x_, x0_, data_List, nmin_Integer, nmax_Integer, den_Integer
        ]
        """
        return format_series(x, x0, data, nmin, nmax, den, evaluation)


class Solve(Builtin):
    """
    <url>:Equation solving:
    https://en.wikipedia.org/wiki/Equation_solving</url> (<url>
    :SymPy:
    https://docs.sympy.org/latest/modules
/solvers/solvers.html#module-sympy.solvers</url>, \
    <url>:WMA:
    https://reference.wolfram.com/language/ref/Solve.html</url>)

    <dl>
      <dt>'Solve'[$equation$, $vars$]
      <dd>attempts to solve $equation$ for the variables $vars$.

      <dt>'Solve'[$equation$, $vars$, $domain$]
      <dd>restricts variables to $domain$, which can be 'Complexes' \
         or 'Reals' or 'Integers'.
    </dl>

    >> Solve[x ^ 2 - 3 x == 4, x]
     = {{x ⇾ -1}, {x ⇾ 4}}
    >> Solve[4 y - 8 == 0, y]
     = {{y ⇾ 2}}

    Apply the solution:
    >> sol = Solve[2 x^2 - 10 x - 12 == 0, x]
     = {{x ⇾ -1}, {x ⇾ 6}}
    >> x /. sol
     = {-1, 6}

    Contradiction:
    >> Solve[x + 1 == x, x]
     = {}

    Tautology:
    >> Solve[x ^ 2 == x ^ 2, x]
     = {{}}

    Rational equations:
    >> Solve[x / (x ^ 2 + 1) == 1, x]
     = {{x ⇾ 1 / 2 - I / 2 Sqrt[3]}, {x ⇾ 1 / 2 + I / 2 Sqrt[3]}}
    >> Solve[(x^2 + 3 x + 2)/(4 x - 2) == 0, x]
     = {{x ⇾ -2}, {x ⇾ -1}}

    Transcendental equations:
    >> Solve[Cos[x] == 0, x]
     = {{x ⇾ Pi / 2}, {x ⇾ 3 Pi / 2}}

    Solve can only solve equations with respect to symbols or functions:

    >> Solve[f[x + y] == 3, f[x + y]]
     = {{f[x + y] ⇾ 3}}
    >> Solve[a + b == 2, a + b]
     : a + b is not a valid variable.
     = Solve[a + b ⩵ 2, a + b]

    This happens when solving with respect to an assigned symbol:
    >> x = 3;
    >> Solve[x == 2, x]
     : 3 is not a valid variable.
     = Solve[False, 3]
    >> Clear[x]
    >> Solve[a < b, a]
     : a < b is not a well-formed equation.
     = Solve[a < b, a]

    Solve a system of equations:
    >> eqs = {3 x ^ 2 - 3 y == 0, 3 y ^ 2 - 3 x == 0};
    >> sol = Solve[eqs, {x, y}] // Simplify
     = {{x ⇾ 0, y ⇾ 0}, {x ⇾ 1, y ⇾ 1}, {x ⇾ -1 / 2 + I / 2 Sqrt[3], y ⇾ -1 / 2 - I / 2 Sqrt[3]}, {x ⇾ -1 / 2 - I / 2 Sqrt[3], y ⇾ -1 / 2 + I / 2 Sqrt[3]}}
    >> eqs /. sol // Simplify
     = {{True, True}, {True, True}, {True, True}, {True, True}}

    Solve when given an underdetermined system:
    >> Solve[x^2 == 1 && z^2 == -1, {x, y, z}]
     : Equations may not give solutions for all "solve" variables.
     = {{x ⇾ -1, z ⇾ -I}, {x ⇾ -1, z ⇾ I}, {x ⇾ 1, z ⇾ -I}, {x ⇾ 1, z ⇾ I}}

    Examples using specifying the Domain in solutions:
    >> Solve[x^2 == -1, x, Reals]
     = {}
    >> Solve[x^2 == 1, x, Reals]
     = {{x ⇾ -1}, {x ⇾ 1}}
    >> Solve[x^2 == -1, x, Complexes]
     = {{x ⇾ -I}, {x ⇾ I}}
    >> Solve[4 - 4 * x^2 - x^4 + x^6 == 0, x, Integers]
     = {{x ⇾ -1}, {x ⇾ 1}}
    """

    messages = {
        "eqf": "`1` is not a well-formed equation.",
        "svars": 'Equations may not give solutions for all "solve" variables.',
    }

    # FIXME: the problem with removing the domain parameter from the outside
    # is that we can't make use of this information inside
    # the evaluation method where it is may be needed.
    rules = {
        "Solve[eqs_, vars_, Complexes]": "Solve[eqs, vars]",
        "Solve[eqs_, vars_, Reals]": (
            "Cases[Solve[eqs, vars], {Rule[x_,y_?RealValuedNumberQ]}]"
        ),
        "Solve[eqs_, vars_, Integers]": (
            "Cases[Solve[eqs, vars], {Rule[x_,y_Integer]}]"
        ),
    }
    summary_text = "find generic solutions for variables"

    def eval(self, eqs, vars, evaluation: Evaluation):
        "Solve[eqs_, vars_]"

        vars_original = vars
        head_name = vars.get_head_name()
        if head_name == "System`List":
            vars = vars.elements
        else:
            vars = [vars]
        for var in vars:
            if (
                (isinstance(var, Atom) and not isinstance(var, Symbol))
                or head_name in ("System`Plus", "System`Times", "System`Power")  # noqa
                or A_CONSTANT & var.get_attributes(evaluation.definitions)
            ):
                evaluation.message("Solve", "ivar", vars_original)
                return
        if eqs.get_head_name() in ("System`List", "System`And"):
            eq_list = eqs.elements
        else:
            eq_list = [eqs]
        sympy_eqs = []
        sympy_denoms = []
        for eq in eq_list:
            if eq is SymbolTrue:
                pass
            elif eq is SymbolFalse:
                return ListExpression()
            elif not eq.has_form(SymbolEqual, 2):
                evaluation.message("Solve", "eqf", eqs)
                return
            else:
                left, right = eq.elements
                left = left.to_sympy()
                right = right.to_sympy()
                if left is None or right is None:
                    return
                eq = left - right
                eq = tracing.run_sympy(sympy.together, eq)
                eq = tracing.run_sympy(sympy.cancel, eq)
                sympy_eqs.append(eq)
                _, denom = eq.as_numer_denom()
                sympy_denoms.append(denom)

        vars_sympy = [var.to_sympy() for var in vars]
        if None in vars_sympy:
            return

        # delete unused variables to avoid SymPy's
        # PolynomialError: Not a zero-dimensional system
        # in e.g. Solve[x^2==1&&z^2==-1,{x,y,z}]
        all_vars = vars[:]
        all_vars_sympy = vars_sympy[:]
        vars = []
        vars_sympy = []
        for var, var_sympy in zip(all_vars, all_vars_sympy):
            pattern = BasePattern.create(var, evaluation=evaluation)
            if not eqs.is_free(pattern, evaluation):
                vars.append(var)
                vars_sympy.append(var_sympy)

        def transform_dict(sols):
            if not sols:
                yield sols
            for var, sol in sols.items():
                rest = sols.copy()
                del rest[var]
                rest = transform_dict(rest)
                if not isinstance(sol, (tuple, list)):
                    sol = [sol]
                if not sol:
                    for r in rest:
                        yield r
                else:
                    for r in rest:
                        for item in sol:
                            new_sols = r.copy()
                            new_sols[var] = item
                            yield new_sols
                break

        def transform_solution(sol):
            if not isinstance(sol, dict):
                if not isinstance(sol, (list, tuple)):
                    sol = [sol]
                sol = dict(list(zip(vars_sympy, sol)))
            return transform_dict(sol)

        if not sympy_eqs:
            sympy_eqs = True
        elif len(sympy_eqs) == 1:
            sympy_eqs = sympy_eqs[0]

        try:
            if isinstance(sympy_eqs, bool):
                result = sympy_eqs
            else:
                result = tracing.run_sympy(sympy.solve, sympy_eqs, vars_sympy)
            if not isinstance(result, list):
                result = [result]
            if isinstance(result, list) and len(result) == 1 and result[0] is True:
                return ListExpression(ListExpression())
            if result == [None]:
                return ListExpression()
            results = []
            for sol in result:
                results.extend(transform_solution(sol))
            result = results
            if any(
                sol and any(var not in sol for var in all_vars_sympy) for sol in result
            ):
                evaluation.message("Solve", "svars")

            # Filter out results for which denominator is 0
            # (SymPy should actually do that itself, but it doesn't!)
            result = [
                sol
                for sol in result
                if all(sympy.simplify(denom.subs(sol)) != 0 for denom in sympy_denoms)
            ]

            return ListExpression(
                *(
                    ListExpression(
                        *(
                            Expression(SymbolRule, var, from_sympy(sol[var_sympy]))
                            for var, var_sympy in zip(vars, vars_sympy)
                            if var_sympy in sol
                        ),
                    )
                    for sol in result
                ),
            )
        except sympy.PolynomialError:
            # raised for e.g. Solve[x^2==1&&z^2==-1,{x,y,z}] when not deleting
            # unused variables beforehand
            pass
        except NotImplementedError:
            pass
        except TypeError as exc:
            if str(exc).startswith("expected Symbol, Function or Derivative"):
                evaluation.message("Solve", "ivar", vars_original)


# Auxiliary routines. Maybe should be moved to another module.


def is_zero(
    val: BaseElement,
    acc_goal: Optional[Real],
    prec_goal: Optional[Real],
    evaluation: Evaluation,
) -> bool:
    """
    Check if val is zero up to the precision and accuracy goals
    """
    if not isinstance(val, Number):
        val = eval_N(val, evaluation)
    if not isinstance(val, Number):
        return False
    if val.is_zero:
        return True
    if not (acc_goal or prec_goal):
        return False

    eps_expr: BaseElement = Integer10 ** (-prec_goal) if prec_goal else Integer0
    if acc_goal:
        eps_expr = eps_expr + Integer10 ** (-acc_goal) / abs(val)
    threshold_expr = Expression(SymbolLog, eps_expr)
    threshold: Real = eval_N(threshold_expr, evaluation)
    return threshold.to_python() > 0


class ContourIntegrate(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/ContourIntegrate.html</url>

    <dl>
      <dt>'ContourIntegrate'[$f$, {$z$, 'Circle'[{$x_0$, $y_0$}, $r$]}]
      <dd>computes the closed contour integral of $f$ along the circle $|z - (x_0 + i y_0)| = r$
          on the Riemann sphere $\\mathbb{P}^1(\\mathbb{C})$ via Ostrowski-Hermite reduction
          and Cauchy-Lagrange residues over $\\mathbb{Q}(i, \\sqrt{d-1})$.

      <dt>'ContourIntegrate'[$f$, {$z$, $z_0$, $r$}]
      <dd>computes the closed contour integral of $f$ along the circle $|z - z_0| = r$.
    </dl>

    >> ContourIntegrate[1 / (1 + z^4), {z, Circle[{0, 1}, 1]}]
     = Sqrt[2] Pi / 2

    >> ContourIntegrate[1 / (1 + z^2), {z, I, 1}]
     = Pi
    """

    attributes = A_PROTECTED | A_READ_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 2
    summary_text = "integrates closed contour on the Riemann sphere P^1(C)"

    def eval_circle(self, f, z, x0, y0, r, evaluation: Evaluation):
        "ContourIntegrate[f_, {z_Symbol, Circle[{x0_, y0_}, r_]}]"
        f_sympy = f.to_sympy()
        z_sympy = z.to_sympy()
        x0_sympy = x0.to_sympy()
        y0_sympy = y0.to_sympy()
        r_sympy = r.to_sympy()
        if None in (f_sympy, z_sympy, x0_sympy, y0_sympy, r_sympy):
            return None
        center = x0_sympy + sympy.I * y0_sympy
        res = eval_contour_integrate_projective(f_sympy, z_sympy, center, r_sympy)
        if res is None:
            return None
        return from_sympy(res)

    def eval_center_radius(self, f, z, z0, r, evaluation: Evaluation):
        "ContourIntegrate[f_, {z_Symbol, z0_, r_}]"
        f_sympy = f.to_sympy()
        z_sympy = z.to_sympy()
        z0_sympy = z0.to_sympy()
        r_sympy = r.to_sympy()
        if None in (f_sympy, z_sympy, z0_sympy, r_sympy):
            return None
        res = eval_contour_integrate_projective(f_sympy, z_sympy, z0_sympy, r_sympy)
        if res is None:
            return None
        return from_sympy(res)


class PadeApproximant(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/PadeApproximant.html</url>

    <dl>
      <dt>'PadeApproximant'[$expr$, {$x$, $x_0$, {$m$, $n$}}]
      <dd>gives the $[m/n]$ Pade rational approximant to $expr$ about the point $x = x_0$.

      <dt>'PadeApproximant'[$expr$, {$x$, $x_0$, $n$}]
      <dd>gives the diagonal $[n/n]$ Pade rational approximant to $expr$ about $x = x_0$.
    </dl>

    >> PadeApproximant[Exp[x], {x, 0, {2, 2}}]
     = (12 + 6 x + x ^ 2) / (12 - 6 x + x ^ 2)

    >> PadeApproximant[ArcTan[x], {x, 0, {3, 3}}]
     = (15 x + 4 x ^ 3) / (15 + 9 x ^ 2)
    """

    attributes = A_PROTECTED | A_READ_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 2
    summary_text = "computes the rational Pade approximant [m/n] about a point"

    def eval_mn(self, expr, x, x0, m: Integer, n: Integer, evaluation: Evaluation):
        "PadeApproximant[expr_, {x_Symbol, x0_, {m_Integer, n_Integer}}]"
        f_sympy = expr.to_sympy()
        x_sympy = x.to_sympy()
        x0_sympy = x0.to_sympy()
        if None in (f_sympy, x_sympy, x0_sympy):
            return None
        res = eval_pade_approximant(f_sympy, x_sympy, x0_sympy, m.value, n.value)
        if res is None:
            return None
        return from_sympy(res)

    def eval_diag(self, expr, x, x0, n: Integer, evaluation: Evaluation):
        "PadeApproximant[expr_, {x_Symbol, x0_, n_Integer}]"
        return self.eval_mn(expr, x, x0, n, n, evaluation)


class Residue(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/Residue.html</url>

    <dl>
      <dt>'Residue'[$expr$, {$z$, $z_0$}]
      <dd>finds the Cauchy-Lagrange residue of $expr$ at the point $z = z_0$ on the
          Riemann sphere $\\mathbb{P}^1(\\mathbb{C})$ (including $z_0 = \\infty$).
    </dl>

    >> Residue[1 / (z^2 + 1), {z, I}]
     = -I / 2

    >> Residue[1 / z, {z, Infinity}]
     = -1
    """

    attributes = A_PROTECTED | A_READ_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 2
    summary_text = "finds the Cauchy-Lagrange residue at a pole on P^1(C)"

    def eval(self, expr, z, z0, evaluation: Evaluation):
        "Residue[expr_, {z_Symbol, z0_}]"
        f_sympy = expr.to_sympy()
        z_sympy = z.to_sympy()
        z0_sympy = z0.to_sympy()
        if None in (f_sympy, z_sympy, z0_sympy):
            return None
        res = eval_residue_projective(f_sympy, z_sympy, z0_sympy)
        if res is None:
            return None
        return from_sympy(res)


class TrigReduce(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/TrigReduce.html</url>

    <dl>
      <dt>'TrigReduce'[$expr$]
      <dd>rewrites products and powers of trigonometric functions in $expr$ in terms
          of trigonometric functions with combined arguments via projective $\\mathbb{P}^1(\\mathbb{C})$
          reduction.
    </dl>

    >> TrigReduce[Sin[3 x] - (3 Sin[x] - 4 Sin[x]^3)]
     = 0

    >> TrigReduce[2 Sin[x] Cos[x]]
     = Sin[2 x]
    """

    attributes = A_LISTABLE | A_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 1
    summary_text = "reduces trigonometric powers and products"

    def eval(self, expr, evaluation: Evaluation):
        "TrigReduce[expr_]"
        f_sympy = expr.to_sympy()
        if f_sympy is None:
            return None
        res = eval_trig_reduce_projective(f_sympy)
        if res is None:
            return None
        return from_sympy(res)


class TrigExpand(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/TrigExpand.html</url>

    <dl>
      <dt>'TrigExpand'[$expr$]
      <dd>expands trigonometric functions of sums of angles and multiple angles via
          projective Chebyshev-Cayley identities.
    </dl>

    >> TrigExpand[Sin[2 x]]
     = 2 Cos[x] Sin[x]

    >> TrigExpand[Cos[2 x]]
     = -Sin[x] ^ 2 + Cos[x] ^ 2
    """

    attributes = A_LISTABLE | A_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 1
    summary_text = "expands trigonometric functions of multiple angles and sums"

    def eval(self, expr, evaluation: Evaluation):
        "TrigExpand[expr_]"
        f_sympy = expr.to_sympy()
        if f_sympy is None:
            return None
        res = eval_trig_expand_projective(f_sympy)
        if res is None:
            return None
        return from_sympy(res)


class TrigFactor(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/TrigFactor.html</url>

    <dl>
      <dt>'TrigFactor'[$expr$]
      <dd>factors trigonometric polynomials and sums into products of trigonometric
          terms.
    </dl>

    >> TrigFactor[Sin[x]^2 - Cos[x]^2]
     = -(Cos[x] - Sin[x]) (Cos[x] + Sin[x])
    """

    attributes = A_LISTABLE | A_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 1
    summary_text = "factors trigonometric expressions into products"

    def eval(self, expr, evaluation: Evaluation):
        "TrigFactor[expr_]"
        f_sympy = expr.to_sympy()
        if f_sympy is None:
            return None
        res = eval_trig_factor_projective(f_sympy)
        if res is None:
            return None
        return from_sympy(res)


class TrigToExp(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/TrigToExp.html</url>

    <dl>
      <dt>'TrigToExp'[$expr$]
      <dd>converts trigonometric and hyperbolic functions in $expr$ to complex
          exponentials on $\\mathbb{P}^1(\\mathbb{Q}(i))$.
    </dl>

    >> TrigToExp[Cos[x]]
     = E ^ (-I x) / 2 + E ^ (I x) / 2
    """

    attributes = A_LISTABLE | A_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 1
    summary_text = "converts trigonometric functions to exponentials"

    def eval(self, expr, evaluation: Evaluation):
        "TrigToExp[expr_]"
        f_sympy = expr.to_sympy()
        if f_sympy is None:
            return None
        res = eval_trig_to_exp_projective(f_sympy)
        if res is None:
            return None
        return from_sympy(res)


class ExpToTrig(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/ExpToTrig.html</url>

    <dl>
      <dt>'ExpToTrig'[$expr$]
      <dd>converts exponentials in $expr$ to trigonometric and hyperbolic functions.
    </dl>

    >> ExpToTrig[Exp[I x] + Exp[-I x]]
     = 2 Cos[x]
    """

    attributes = A_LISTABLE | A_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 1
    summary_text = "converts exponentials to trigonometric and hyperbolic functions"

    def eval(self, expr, evaluation: Evaluation):
        "ExpToTrig[expr_]"
        f_sympy = expr.to_sympy()
        if f_sympy is None:
            return None
        res = eval_exp_to_trig_projective(f_sympy)
        if res is None:
            return None
        return from_sympy(res)


class LaplaceTransform(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/LaplaceTransform.html</url>

    <dl>
      <dt>'LaplaceTransform'[$f$, $t$, $s$]
      <dd>computes the Laplace transform $\\int_0^\\infty f(t) e^{-s t}\\,dt$.
    </dl>

    >> LaplaceTransform[Sin[t], t, s]
     = 1 / (1 + s ^ 2)

    >> LaplaceTransform[Cos[2 t], t, s]
     = s / (4 + s ^ 2)
    """

    attributes = A_PROTECTED | A_READ_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 3
    summary_text = "computes the Laplace transform into the complex frequency plane"

    def eval(self, f, t, s, evaluation: Evaluation):
        "LaplaceTransform[f_, t_Symbol, s_Symbol]"
        f_sympy = f.to_sympy()
        t_sympy = t.to_sympy()
        s_sympy = s.to_sympy()
        if None in (f_sympy, t_sympy, s_sympy):
            return None
        res = eval_laplace_transform_projective(f_sympy, t_sympy, s_sympy)
        if res is None:
            return None
        return from_sympy(res)


class InverseLaplaceTransform(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/InverseLaplaceTransform.html</url>

    <dl>
      <dt>'InverseLaplaceTransform'[$F$, $s$, $t$]
      <dd>computes the inverse Laplace transform (time-evolution operator)
          $\\frac{1}{2\\pi i}\\oint_\\gamma F(s) e^{s t}\\,ds$ via projective
          Lagrange residue decomposition over $\\mathbb{Q}(i, \\sqrt{d-1})$.
    </dl>

    >> InverseLaplaceTransform[1 / (1 + s^2), s, t]
     = Sin[t]

    >> InverseLaplaceTransform[(s - 2) / (s^2 - 5 s + 4), s, t]
     = E ^ t / 3 + 2 E ^ (4 t) / 3
    """

    attributes = A_PROTECTED | A_READ_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 3
    summary_text = "computes the inverse Laplace transform and Riesz-Dunford time-evolution operator"

    def eval(self, F, s, t, evaluation: Evaluation):
        "InverseLaplaceTransform[F_, s_Symbol, t_Symbol]"
        F_sympy = F.to_sympy()
        s_sympy = s.to_sympy()
        t_sympy = t.to_sympy()
        if None in (F_sympy, s_sympy, t_sympy):
            return None
        res = eval_inverse_laplace_transform_projective(F_sympy, s_sympy, t_sympy)
        if res is None:
            return None
        return from_sympy(res)


class StieltjesPadeResolvent(Builtin):
    """
    <url>:Padé approximant:https://en.wikipedia.org/wiki/Pad%C3%A9_approximant</url>

    <dl>
      <dt>'StieltjesPadeResolvent'[{$\\mu_0$, $\\mu_1$, ..., $\\mu_{2N-1}$}, $z$]
      <dd>constructs the exact $[N-1 / N]$ Stieltjes-Pade projective resolvent
          $G_N(z) = \\langle \\psi_0 \\mid (z I - \\mathcal{L})^{-1} \\mid \\psi_0 \\rangle_{[N-1/N]} = P_{N-1}(z)/Q_N(z)$
          on $\\mathbb{P}^1(\\mathbb{C})$ from $2N$ power moments $\\mu_k = \\langle \\psi_0 \\mid \\mathcal{L}^k \\mid \\psi_0 \\rangle$
          of an infinite-dimensional Hilbert-space operator $\\mathcal{L}$.
    </dl>

    >> StieltjesPadeResolvent[{1, 3, 11, 43}, s]
     = (-2 + s) / (4 - 5 s + s ^ 2)
    """

    attributes = A_PROTECTED | A_READ_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 2
    summary_text = "constructs the Stieltjes-Pade projective resolvent G_N(z) of a Hilbert-space operator from its moments"

    def eval(self, moments: ListExpression, z, evaluation: Evaluation):
        "StieltjesPadeResolvent[moments_List, z_Symbol]"
        z_sympy = z.to_sympy()
        if z_sympy is None:
            return None
        m_list = [el.to_sympy() for el in moments.elements]
        if any(m is None for m in m_list):
            return None
        res = eval_stieltjes_pade_resolvent(m_list, z_sympy)
        if res is None:
            return None
        return from_sympy(res)


class ProjectiveConstant(Builtin):
    """
    <url>:Mathematical constants:https://en.wikipedia.org/wiki/List_of_mathematical_constants</url>

    <dl>
      <dt>'ProjectiveConstant'[$name$, $digits$]
      <dd>computes the fundamental mathematical constant $name$ to $digits$ decimal
          places using pure-rational non-circular projective algorithms over
          $\\mathbb{Q}(i, \\sqrt{d-1})$ and $\\mathbb{P}^1(\\mathbb{C})$ (Heron-Newton
          square-root descent, Cayley-Pade $(5, 5)$ rational approximants, Gauss AGM
          over $\\mathbb{Q}(\\sqrt{2})$, Ramanujan unit logarithm over $\\mathbb{Q}(\\sqrt{3})$,
          and Amdeberhan-Zeilberger / Brent-McMillan rational acceleration, with zero
          floating-point trigonometry or `mpmath` calls).
          Supported constants: `"Pi"`, `"E"`, `"Log2"`, `"GoldenRatio"`,
          `"Lemniscate"`, `"Gamma14"`, `"Catalan"`, `"Apery"`, `"EulerGamma"`.

      <dt>'ProjectiveConstant'[$name$]
      <dd>computes $name$ to 50 decimal digits.
    </dl>

    >> ProjectiveConstant["Pi", 30]
     = 3.14159265358979323846264338328

    >> ProjectiveConstant["Lemniscate", 30]
     = 2.62205755429211981046483958989

    >> ProjectiveConstant["Catalan", 30]
     = 0.915965594177219015054603514932
    """

    attributes = A_PROTECTED | A_READ_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = (1, 2)
    summary_text = "evaluates fundamental mathematical constants via non-circular pure-rational projective descent"

    @staticmethod
    def _extract_name(name_expr) -> Optional[str]:
        if isinstance(name_expr, String):
            return name_expr.value
        if isinstance(name_expr, Symbol):
            return name_expr.short_name
        return str(name_expr)

    def eval_with_digits(self, name, digits: Integer, evaluation: Evaluation):
        "ProjectiveConstant[name_, digits_Integer]"
        key = self._extract_name(name)
        if key is None:
            return None
        val = eval_projective_constant(key, digits.value)
        if val is None:
            return None
        return PrecisionReal(sympy.Float(str(val), digits.value))

    def eval_default(self, name, evaluation: Evaluation):
        "ProjectiveConstant[name_]"
        key = self._extract_name(name)
        if key is None:
            return None
        val = eval_projective_constant(key, 50)
        if val is None:
            return None
        return PrecisionReal(sympy.Float(str(val), 50))


class ProjectiveRingPoint(Builtin):
    """
    <url>:Unit circle:https://en.wikipedia.org/wiki/Unit_circle</url>

    <dl>
      <dt>'ProjectiveRingPoint'[$m$, $\\phi$]
      <dd>returns the exact rational unit-circle point $\\{x, y\\} \\in S^1(\\mathbb{Q})$
          on the projective ring $\\mathbb{Z}_{2^m} \\cong \\mathbb{Z}_4^{\\mathrm{Gray}} \\ltimes \\mathbb{Z}_{2^{m-2}}$
          satisfying $x^2 + y^2 \\equiv 1\\,$ for any bit-depth $m$ ($m \\ge 3\\,$) and phase $\\phi \\in \\mathbb{Z}$,
          with scale-invariant embedding under $(m, \\phi) \\mapsto (m+1, 2\\phi)$.

      <dt>'ProjectiveRingPoint'[$m$, $\\phi$, $prop$]
      <dd>returns the specified invariant: `"UnitCircle"`, `"Character"` ($\\{C_m(\\phi), S_m(\\phi)\\}$),
          `"PythagoreanTriple"` ($\\{P_x, P_y, P_r\\}$), or `"Wronskian"` ($W_m(\\phi) \\equiv 2^{m-2}$).
    </dl>

    >> ProjectiveRingPoint[9, 41]
     = {14703 / 18065, 10496 / 18065}

    >> ProjectiveRingPoint[9, 41, "PythagoreanTriple"]
     = {14703, 10496, 18065}

    >> ProjectiveRingPoint[9, 41, "Wronskian"]
     = 128
    """

    attributes = A_PROTECTED | A_READ_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = (2, 3)
    summary_text = "computes exact projective ring Z_{2^m} -> S^1(Q) unit-circle points, Gray characters, and Wronskians"

    def eval_default(self, m: Integer, phi: Integer, evaluation: Evaluation):
        "ProjectiveRingPoint[m_Integer, phi_Integer]"
        res = eval_projective_ring_point(m.value, phi.value, "UnitCircle")
        if res is None:
            return None
        return ListExpression(*(from_sympy(el) for el in res))

    def eval_prop(self, m: Integer, phi: Integer, prop, evaluation: Evaluation):
        "ProjectiveRingPoint[m_Integer, phi_Integer, prop_]"
        key = ProjectiveConstant._extract_name(prop)
        if key is None:
            return None
        res = eval_projective_ring_point(m.value, phi.value, key)
        if res is None:
            return None
        if isinstance(res, list):
            return ListExpression(*(from_sympy(el) for el in res))
        return from_sympy(res)


class ProjectiveQuadraticSum(Builtin):
    """
    <url>:Quadratic Gauss sum:https://en.wikipedia.org/wiki/Quadratic_Gauss_sum</url>

    <dl>
      <dt>'ProjectiveQuadraticSum'[$m$, $n_{\\mathrm{dim}}$]
      <dd>computes the exact $n_{\\mathrm{dim}}$-dimensional quadratic oscillating sum
          $\\sum_{\\mathbf{x} \\in (\\mathbb{Z}_{2^m})^{n_{\\mathrm{dim}}}} (C_m(\\|\\mathbf{x}\\|^2) + i S_m(\\|\\mathbf{x}\\|^2))$
          in $\\mathbb{Z}[i]$ for any bit-depth $m$ ($m \\ge 3\\,$) and dimension $n_{\\mathrm{dim}} \\ge 1$.
    </dl>

    >> ProjectiveQuadraticSum[9, 1]
     = 2048 + 2048 I

    >> ProjectiveQuadraticSum[4, 3]
     = -512 + 512 I
    """

    attributes = A_PROTECTED | A_READ_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 2
    summary_text = "computes the exact N-dimensional quadratic oscillating sum over (Z_{2^m})^N in Z[i]"

    def eval(self, m: Integer, ndim: Integer, evaluation: Evaluation):
        "ProjectiveQuadraticSum[m_Integer, ndim_Integer]"
        res = eval_projective_quadratic_sum(m.value, ndim.value)
        if res is None:
            return None
        return from_sympy(res)


class ProjectiveContourWinding(Builtin):
    """
    <url>:Winding number:https://en.wikipedia.org/wiki/Winding_number</url>

    <dl>
      <dt>'ProjectiveContourWinding'[$m$, {$\\phi_1$, $\\phi_2$, ..., $\\phi_k$}]
      <dd>computes the exact cohomological winding index $-\\sum k_{xy} \\in \\mathbb{Z}$
          from the Euclidean phase decomposition $d\\phi = 2^m k_{xy} + A_{xy}$ along a closed
          loop on $\\mathbb{Z}_{2^m}$.
    </dl>

    >> ProjectiveContourWinding[9, {0, 130, 260, 390}]
     = 1
    """

    attributes = A_PROTECTED | A_READ_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 2
    summary_text = "computes the exact cohomological contour winding index on Z_{2^m}"

    def eval(self, m: Integer, phases: ListExpression, evaluation: Evaluation):
        "ProjectiveContourWinding[m_Integer, phases_List]"
        int_phases: list[int] = []
        for el in phases.elements:
            if not isinstance(el, Integer):
                return None
            int_phases.append(el.value)
        res = eval_projective_contour_winding(m.value, int_phases)
        if res is None:
            return None
        return Integer(res)


class ProjectiveIsotropicStencil(Builtin):
    """
    <url>:Cuboctahedron:https://en.wikipedia.org/wiki/Cuboctahedron</url>

    <dl>
      <dt>'ProjectiveIsotropicStencil'[$d$]
      <dd>returns the $2d(d-1)$ integer displacement vectors of the $d$-dimensional
          isotropic orbit $O_2(d) = \\{e \\in \\{-1, 0, 1\\}^d : \\|e\\|^2 = 2\\}$
          satisfying $\\sum_{e \\in O_2(d)} e_i e_j = 4(d - 1)\\delta_{ij}$ for any dimension $d$ ($d \\ge 2\\,$).
    </dl>

    >> Length[ProjectiveIsotropicStencil[3]]
     = 12

    >> Length[ProjectiveIsotropicStencil[4]]
     = 24
    """

    attributes = A_PROTECTED | A_READ_PROTECTED
    eval_error = Builtin.generic_argument_error
    expected_args = 1
    summary_text = "returns the O(d^2) isotropic d-dimensional stencil O_2(d) with second-moment tensor 4(d-1)I_d"

    def eval(self, d: Integer, evaluation: Evaluation):
        "ProjectiveIsotropicStencil[d_Integer]"
        vecs = eval_projective_isotropic_stencil(d.value)
        if vecs is None:
            return None
        return ListExpression(
            *(ListExpression(*(Integer(coord) for coord in v)) for v in vecs)
        )

# -*- coding: utf-8 -*-

"""
Linear algebra
"""

from typing import Final

import mpmath
import sympy
from sympy import im, re

from mathics.core.atoms import Integer, Integer0
from mathics.core.builtin import Builtin
from mathics.core.convert.expression import to_mathics_list
from mathics.core.convert.matrix import matrix_data, to_mathics_matrix
from mathics.core.convert.mpmath import from_mpmath, to_mpmath_matrix
from mathics.core.convert.sympy import (
    from_sympy,
    from_sympy_matrix_as_matrix,
    to_sympy_matrix,
)
from mathics.core.evaluation import Evaluation
from mathics.core.expression import Expression
from mathics.core.list import ListExpression
from mathics.core.symbols import SymbolList
from mathics.eval.numbers.linalg import eval_DiscreteRiccatiSolve
from mathics.eval.numbers.linalg_modular import (
    get_prime_modulus,
    inverse_mod,
    linear_solve_mod,
    matrix_mod,
    nullspace_mod,
    rref_mod,
    vector_mod,
)
from mathics.eval.numbers.numbers import matrix_has_inexact


class DesignMatrix(Builtin):
    """
    <url>
    :WMA link:
    https://reference.wolfram.com/language/ref/DesignMatrix.html</url>

    <dl>
      <dt>'DesignMatrix'[$m$, $f$, $x$]
      <dd>returns the design matrix for a linear model $f$ in the variables $x$.
    </dl>

    >> DesignMatrix[{{2, 1}, {3, 4}, {5, 3}, {7, 6}}, x, x]
     = {{1, 2}, {1, 3}, {1, 5}, {1, 7}}

    >> DesignMatrix[{{2, 1}, {3, 4}, {5, 3}, {7, 6}}, f[x], x]
     = {{1, f[2]}, {1, f[3]}, {1, f[5]}, {1, f[7]}}
    """

    rules = {
        "DesignMatrix[m_, f_List, x_?AtomQ]": "DesignMatrix[m, {f}, ConstantArray[x, Length[f]]]",
        "DesignMatrix[m_, f_, x_?AtomQ]": "DesignMatrix[m, {f}, {x}]",
        "DesignMatrix[m_, f_List, x_List]": "Prepend[MapThread[Function[{ff, xx, rr}, ff /. xx -> rr], {f, x, Most[#]}], 1]& /@ m",
    }
    summary_text: Final[str] = "design matrix for a linear model"


class Det(Builtin):
    """
    <url>:Matrix Determinant: https://en.wikipedia.org/wiki/Determinant</url> \
    (<url>:WMA link:https://reference.wolfram.com/language/ref/Det.html</url>)

    <dl>
      <dt>'Det'[$m$]
      <dd>computes the determinant of the matrix $m$.
    </dl>

    >> Det[{{1, 1, 0}, {1, 0, 1}, {0, 1, 1}}]
     = -2

    Symbolic determinant:
    >> Det[{{a, b, c}, {d, e, f}, {g, h, i}}]
     = -c e g + b f g + c d h - a f h - b d i + a e i
    """

    eval_error = Builtin.generic_argument_error
    expected_args = 1
    summary_text: Final[str] = "determinant of a matrix"

    def eval(self, m, evaluation: Evaluation):
        "Det[m_]"

        matrix = to_sympy_matrix(m)
        if matrix is None or matrix.cols != matrix.rows or matrix.cols == 0:
            evaluation.message("Det", "matsq", m)
            return
        det = matrix.det()
        return from_sympy(det)


class DiscreteRiccatiSolve(Builtin):
    """
    <url>:Discrete-time algebraic Riccati equation:https://en.wikipedia.org/wiki/Algebraic_Riccati_equation</url> \
    (<url>:WMA link:https://reference.wolfram.com/language/ref/DiscreteRiccatiSolve.html</url>)

    <dl>
      <dt>'DiscreteRiccatiSolve'[{$a$, $b$}, {$q$, $r$}]
      <dd>gives the stabilizing solution $x$ of the discrete-time algebraic \
      Riccati equation of the system with state matrix $a$ and input matrix \
      $b$, with the state weight $q$ and the input weight $r$.

      <dt>'DiscreteRiccatiSolve'[{$a$, $b$}, {$q$, $r$, $p$}]
      <dd>includes the cross weight $p$ between states and inputs.
    </dl>

    The matrices must be numerical, and at least one of their entries inexact.

    >> {a, b, q, r} = {{{1, -1, 1}, {0, 1, 1}, {0, 0, 1}}, {{1, 0}, {1, 0}, {0, 1}}, \
         {{10, 0, 0}, {0, 1, 0}, {0, 0, 0.1}}, {{10, 0}, {0, 0.1}}};
    >> x = DiscreteRiccatiSolve[{a, b}, {q, r}]
     = {{42.2835, -68.5247, -3.94783}, {-68.5247, 154.043, 16.0017}, {-3.94783, 16.0017, 8.33197}}

    The solution satisfies the equation:
    >> Chop[Transpose[a] . x . a - x - Transpose[a] . x . b . Inverse[r + Transpose[b] . x . b] . Transpose[b] . x . a + q]
     = {{0, 0, 0}, {0, 0, 0}, {0, 0, 0}}

    With a cross term:
    >> DiscreteRiccatiSolve[{a, b}, {q, r, {{1, 0}, {0, 0}, {0, 1}}}]
     = {{42.6987, -69.3124, -4.51081}, {-69.3124, 152.013, 14.88}, {-4.51081, 14.88, 4.8553}}

    When the system cannot be stabilized there is no solution:
    >> DiscreteRiccatiSolve[{{{2.}}, {{0.}}}, {{{1.}}, {{1.}}}]
     : The matrix equation has no stabilizing solution.
     = DiscreteRiccatiSolve[{{{2.}}, {{0.}}}, {{{1.}}, {{1.}}}]

    #> Clear[a, b, q, r, x]
    """

    messages: Final[dict[str, str]] = {
        "nosol": "The matrix equation has no stabilizing solution.",
    }
    summary_text: Final[str] = "solve the discrete-time algebraic Riccati equation"

    def eval(self, ab, qr, evaluation: Evaluation):
        "DiscreteRiccatiSolve[ab_List, qr_List]"

        return eval_DiscreteRiccatiSolve(ab, qr, evaluation)


class Eigensystem(Builtin):
    """
    <url>
    :Matrix Eigenvalues:
    https://en.wikipedia.org/wiki/Eigenvalues_and_eigenvectors</url> (<url>:WMA:
    https://reference.wolfram.com/language/ref/Eigensystem.html</url>)

    <dl>
      <dt>'Eigensystem'[$m$]
      <dd>returns the list '{Eigenvalues[$m$], Eigenvectors[$m$]}'.
    </dl>

    >> Eigensystem[{{1, 1, 0}, {1, 0, 1}, {0, 1, 1}}]
     = {{2, -1, 1}, {{1, 1, 1}, {1, -2, 1}, {-1, 0, 1}}}
    """

    rules = {"Eigensystem[m_]": "{Eigenvalues[m], Eigenvectors[m]}"}
    summary_text: Final[str] = "eigenvalues and corresponding eigenvectors of a matrix"


class Eigenvalues(Builtin):
    """
    <url>:Matrix Eigenvalues: https://en.wikipedia.org/wiki/Eigenvalues_and_eigenvectors</url> \
    (<url>:WMA link:https://reference.wolfram.com/language/ref/Eigenvalues.html</url>)


    <dl>
      <dt>'Eigenvalues'[$m$]
      <dd>computes the eigenvalues of the matrix $m$.

      By default, we use SymPy's routine. Sometimes this is slow and \
      less good than the corresponding mpmath routine.

      Use option Method->"mpmath" if you want to use mpmath's routine instead.
    </dl>

    Numeric eigenvalues are sorted in order of decreasing absolute value:
    >> Eigenvalues[{{1, 1, 0}, {1, 0, 1}, {0, 1, 1}}]
     = {2, -1, 1}

    Symbolic eigenvalues:
    >> Eigenvalues[{{Cos[theta],Sin[theta],0},{-Sin[theta],Cos[theta],0},{0,0,1}}] // Sort
     = {1, Cos[theta] - Sqrt[(-1 + Cos[theta]) (1 + Cos[theta])], Cos[theta] + Sqrt[(-1 + Cos[theta]) (1 + Cos[theta])]}

    >> Eigenvalues[{{7, 1}, {-4, 3}}]
     = {5, 5}

    """

    messages: Final[dict[str, str]] = {
        "matrix": "Argument `1` at position `2` is not a non-empty rectangular matrix."
    }
    mpmath_name = "eig"
    summary_text: Final[str] = "eigenvalues of a matrix"
    sympy_name = "eigenvalues"

    @staticmethod
    def mp_eig(mp_matrix) -> Expression:
        try:
            _, ER = mpmath.eig(mp_matrix)
        except Exception:
            return None

        eigenvalues = ER.tolist()
        # Sort the eigenvalues in the Mathematica convention: largest first.
        eigenvalues.sort(
            key=lambda v: (abs(v[0]), -v[0].real, -(v[0].imag)), reverse=True
        )
        eigenvalues = [[from_mpmath(c) for c in row] for row in eigenvalues]
        return ListExpression(*eigenvalues)

    options = {"Method": "sympy"}

    def eval(self, m, evaluation, options={}) -> Expression:
        "Eigenvalues[m_, OptionsPattern[Eigenvalues]]"

        method = self.get_option(options, "Method", evaluation)
        if method and method.get_string_value() == "mpmath":
            mp_matrix = to_mpmath_matrix(m)
            if mp_matrix is not None:
                return self.mp_eig(mp_matrix)

        sympy_matrix = to_sympy_matrix(m)
        if sympy_matrix is None:
            evaluation.message("Eigenvalues", "matrix", m, 1)
            return

        if sympy_matrix.cols != sympy_matrix.rows or sympy_matrix.cols == 0:
            evaluation.message("Eigenvalues", "matsq", m)
            return

        eigenvalues = list(sympy_matrix.eigenvals().items())
        if all(v.is_complex for v, _ in eigenvalues):
            # Try to sort the eigenvalues in the Mathematica convention: largest first.
            try:
                eigenvalues.sort(
                    key=lambda v: (abs(v[0]), -re(v[0]), -im(v[0])), reverse=True
                )

                eigenvalues = [from_sympy(v) for v, c in eigenvalues for _ in range(c)]

                return ListExpression(*eigenvalues)
            except TypeError:
                pass

        eigenvalues = [(from_sympy(v), c) for v, c in eigenvalues]

        # Sort the eigenvalues by their sort key
        eigenvalues.sort(key=lambda v: v[0].element_order)

        eigenvalues = [v for v, c in eigenvalues for _ in range(c)]

        return ListExpression(*eigenvalues)


class Eigenvectors(Builtin):
    """
    <url>:Matrix Eigenvalues: https://en.wikipedia.org/wiki/Eigenvalues_and_eigenvectors</url> \
    (<url>:WMA link:https://reference.wolfram.com/language/ref/Eigenvectors.html</url>)

    <dl>
    <dt>'Eigenvectors'[$m$]
        <dd>computes the eigenvectors of the matrix $m$.
    </dl>

    >> Eigenvectors[{{1, 1, 0}, {1, 0, 1}, {0, 1, 1}}]
     = {{1, 1, 1}, {1, -2, 1}, {-1, 0, 1}}
    >> Eigenvectors[{{1, 0, 0}, {0, 1, 0}, {0, 0, 0}}]
     = {{0, 1, 0}, {1, 0, 0}, {0, 0, 1}}
    >> Eigenvectors[{{2, 0, 0}, {0, -1, 0}, {0, 0, 0}}]
     = {{1, 0, 0}, {0, 1, 0}, {0, 0, 1}}


    ## There are problems, in $MachinePrecision = UnsignedInteger32 vs UnsignedIntegeret128
    ## in testing. And this is better done in a unit test.
    >> Eigenvectors[{{0.1, 0.2}, {0.8, 0.5}}]
     = ...
    ### = {{-0.355518, -1.15048}, {-0.62896, 0.777438}}
    """

    messages: Final[dict[str, str]] = {
        "eigenvecnotimplemented": (
            "Eigenvectors are not yet implemented for the matrix `1`."
        )
    }
    summary_text: Final[str] = "list of matrix eigenvectors"
    # TODO: Normalise the eigenvectors

    def eval(self, m, evaluation: Evaluation):
        "Eigenvectors[m_]"

        matrix = to_sympy_matrix(m)
        if matrix is None or matrix.cols != matrix.rows or matrix.cols == 0:
            evaluation.message("Eigenvectors", "matsq", m)
            return
        # sympy raises an error for some matrices that Mathematica can compute.
        try:
            eigenvects = matrix.eigenvects(simplify=True)
        except NotImplementedError:
            evaluation.message("Eigenvectors", "eigenvecnotimplemented", m)
            return

        # Try to sort the eigenvectors by their corresponding eigenvalues
        if all(v.is_complex for v, _, _ in eigenvects):
            try:
                eigenvects.sort(
                    key=lambda v: (abs(v[0]), -re(v[0]), -im(v[0])), reverse=True
                )
            except TypeError:
                eigenvects.sort(key=lambda v: from_sympy(v[0]).element_order)
        else:
            eigenvects.sort(key=lambda v: from_sympy(v[0]).element_order)

        result = []
        for val, count, basis in eigenvects:
            # Select the i'th basis vector, convert matrix to vector,
            # and convert from sympy
            vects = [from_sympy(list(b)) for b in basis]

            # This follows Mathematica convention better; higher-indexed pivots
            # are output first. e.g. {{0,1},{1,0}} instead of {{1,0},{0,1}}
            vects.reverse()

            # Add the vectors to results
            result.extend(vects)
        result.extend(
            [ListExpression(*([Integer0] * matrix.rows))] * (matrix.rows - len(result))
        )
        return ListExpression(*result)


class FittedModel(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/FittedModel.html</url>

    <dl>
    <dd>'FittedModel[...]'
    <dt> Result of a linear fit
    </dl>
    """

    rules = {
        "FittedModel[x_List][s_String]": "s /. x",
        "FittedModel[x_List][y_]": '("Function" /. x)[y]',
        "MakeBoxes[FittedModel[x_List], f_]": """
            RowBox[{"FittedModel[",
                Replace[Temporary["BestFit" /. x, f], Temporary -> MakeBoxes, 1, Heads -> True],
                "]"}]
            """,
    }
    summary_text: Final[str] = "fitted model"


class Inverse(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/Inverse.html</url>

    <dl>
    <dt>'Inverse'[$m$]
        <dd>computes the inverse of the matrix $m$.
    </dl>

    >> Inverse[{{1, 2, 0}, {2, 3, 0}, {3, 4, 1}}]
     = {{-3, 2, 0}, {2, -1, 0}, {1, -2, 1}}
    >> Inverse[{{1, 0}, {0, 0}}]
     : The matrix {{1, 0}, {0, 0}} is singular.
     = Inverse[{{1, 0}, {0, 0}}]

    With 'Modulus' -> $p$, the inverse is computed modulo the prime $p$:
    >> Inverse[{{12, -2}, {1, 3}}, Modulus -> 5]
     = {{1, 4}, {3, 4}}
    """

    messages: Final[dict[str, str]] = {
        "sing": "The matrix `1` is singular.",
        "matsq": "Argument `1` at position 1 is not a non-empty square matrix.",
    }
    options = {"Modulus": "0"}
    summary_text: Final[str] = "inverse matrix"

    def eval(self, m, evaluation: Evaluation, options: dict):
        "Inverse[m_List, OptionsPattern[Inverse]]"
        p = get_prime_modulus(self.get_option(options, "Modulus", evaluation))
        if p is None:
            return None
        rows = m.elements
        nrows = len(rows)
        for row in rows:
            if row.get_head() is not SymbolList:
                evaluation.message("Inverse", "matsq", m)
                return None
            if len(row.elements) != nrows:
                evaluation.message("Inverse", "matsq", m)
                return None
            if any(e.get_head() is SymbolList for e in row.elements):
                evaluation.message("Inverse", "matsq", m)
                return None

        if p:
            mod_matrix = matrix_mod(m, p)
            if mod_matrix is None:
                return None
            mod_inverse = inverse_mod(mod_matrix, p)
            if mod_inverse is None:
                evaluation.message("Inverse", "sing", m)
                return None
            return to_mathics_matrix(mod_inverse)

        matrix = to_sympy_matrix(m)
        det = matrix.det()
        if det == 0:
            evaluation.message("Inverse", "sing", m)
            return
        inv = matrix.adjugate() / det
        return from_sympy_matrix_as_matrix(inv)


class LeastSquares(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/LeastSquares.html</url>

    <dl>
    <dt>'LeastSquares'[$m$, $b$]
        <dd>computes the least squares solution to $m$ $x$ = $b$, finding
        an $x$ that solves for $b$ optimally.
    </dl>

    >> LeastSquares[{{1, 2}, {2, 3}, {5, 6}}, {1, 5, 3}]
     = {-28 / 13, 31 / 13}

    >> Simplify[LeastSquares[{{1, 2}, {2, 3}, {5, 6}}, {1, x, 3}]]
     = {12 / 13 - 8 x / 13, -4 / 13 + 7 x / 13}

    >> LeastSquares[{{1, 1, 1}, {1, 1, 2}}, {1, 3}]
     : Solving for underdetermined system not implemented.
     = LeastSquares[{{1, 1, 1}, {1, 1, 2}}, {1, 3}]
    """

    messages: Final[dict[str, str]] = {
        "underdetermined": "Solving for underdetermined system not implemented.",
        "matrix": "Argument `1` at position `2` is not a non-empty rectangular matrix.",
    }
    summary_text: Final[str] = "compute least squares of linear problems"

    def eval(self, m, b, evaluation: Evaluation):
        "LeastSquares[m_, b_]"

        matrix = to_sympy_matrix(m)
        if matrix is None:
            evaluation.message("LeastSquares", "matrix", m, 1)
            return

        b_vector = to_sympy_matrix(b)
        if b_vector is None:
            evaluation.message("LeastSquares", "matrix", b, 2)
            return

        try:
            solution = matrix.solve_least_squares(b_vector)  # default method = Cholesky
        except NotImplementedError:
            evaluation.message("LeastSquares", "underdetermined")
            return

        return from_sympy(solution)


class LinearModelFit(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/LinearModelFit.html</url>

    <dl>
    <dt>'LinearModelFit'[$m$, $f$, $x$]
        <dd>fits a linear model $f$ in the variables $x$ to the dataset $m$.
    </dl>

    >> m = LinearModelFit[{{2, 1}, {3, 4}, {5, 3}, {7, 6}}, x, x];
    >> m["BasisFunctions"]
     = {1, x}

    >> m["BestFit"]
     = 0.186441 + 0.779661 x

    >> m["BestFitParameters"]
     = {0.186441, 0.779661}

    >> m["DesignMatrix"]
     = {{1, 2}, {1, 3}, {1, 5}, {1, 7}}

    >> m["Function"]
     = 0.186441 + 0.779661 #1&

    >> m["Response"]
     = {1, 4, 3, 6}

    >> m["FitResiduals"]
     = {-0.745763, 1.47458, -1.08475, 0.355932}

    >> m = LinearModelFit[{{2, 2, 1}, {3, 2, 4}, {5, 6, 3}, {7, 9, 6}}, {Sin[x], Cos[y]}, {x, y}];
    >> m["BasisFunctions"]
     = {1, Sin[x], Cos[y]}

    >> m["Function"]
     = 3.33077 - 5.65221 Cos[#2] - 5.01042 Sin[#1]&

    >> m = LinearModelFit[{{{1, 4}, {1, 5}, {1, 7}}, {1, 2, 3}}];
    >> m["BasisFunctions"]
     = {#1, #2}

    >> m["FitResiduals"]
     = {-0.142857, 0.214286, -0.0714286}
    """

    # See the paper "Regression by linear combination of basis functions" by Risi Kondor for a good
    # summary of the math behind this.

    rules = {
        "LinearModelFit[data_, f_, x_?AtomQ]": "LinearModelFit[data, {f}, {x}]",
        "LinearModelFit[data_, f_List, x_List] /; Length[f] == Length[x]": """
            LinearModelFit[{DesignMatrix[data, f, x], Part[data, ;;, -1]},
                Prepend[MapThread[#1 /. #2 -> #3&, {f, x, Table[Slot[i], {i, Length[f]}]}], 1],
                "BasisFunctions" -> Prepend[f, 1], "NumberOfSlots" -> Length[f]]
            """,
        "LinearModelFit[{m_?MatrixQ, v_}, f_, options___]": """
            Module[{m1 = N[m], v1 = N[v], bf = "BasisFunctions" /. Join[{options}, {"BasisFunctions" -> f}]},
                Module[{t1 = Transpose[m1], n = "NumberOfSlots" /. Join[{options}, {"NumberOfSlots" -> Length[f]}]},
                    Module[{parameters = Dot[Dot[Inverse[Dot[t1, m1]], t1], v1]},
                        Module[{function = Replace[Temporary[Total[f * parameters]],
                            Temporary -> Function, 1, Heads -> True], (* work around Function's Hold *)},
                            FittedModel[{
                                "BasisFunctions" -> bf,
                                "BestFit" -> Total[bf * parameters],
                                "BestFitParameters" -> parameters,
                                "DesignMatrix" -> m,
                                "Function" -> function,
                                "Response" -> v,
                                "FitResiduals" -> MapThread[#2 - (function @@ Take[#1, -n])&, {m1, v1}]
                            }]
                        ]
                    ]
                ]
            ]
            """,  # f is a Slot[] version of BasisFunctions
        "LinearModelFit[{m_?MatrixQ, v_}]": "LinearModelFit[{m, v}, Table[Slot[i], {i, Length[First[m]]}]]",
    }
    summary_text: Final[str] = "fit a linear model to a dataset"


class LinearSolve(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/LinearSolve.html</url>

    <dl>
    <dt>'LinearSolve'[$matrix$, $right$]
        <dd>solves the linear equation system '$matrix$ . $x$ = $right$'
        and returns one corresponding solution $x$.
    </dl>

    >> LinearSolve[{{1, 1, 0}, {1, 0, 1}, {0, 1, 1}}, {1, 2, 3}]
     = {0, 1, 2}
    Test the solution:
    >> {{1, 1, 0}, {1, 0, 1}, {0, 1, 1}} . {0, 1, 2}
     = {1, 2, 3}
    If there are several solutions, one arbitrary solution is returned:
    >> LinearSolve[{{1, 2, 3}, {4, 5, 6}, {7, 8, 9}}, {1, 1, 1}]
     = {-1, 1, 0}
    Infeasible systems are reported:
    >> LinearSolve[{{1, 2, 3}, {4, 5, 6}, {7, 8, 9}}, {1, -2, 3}]
     : Linear equation encountered that has no solution.
     = LinearSolve[{{1, 2, 3}, {4, 5, 6}, {7, 8, 9}}, {1, -2, 3}]

    With 'Modulus' -> $p$, the system is solved modulo the prime $p$:
    >> LinearSolve[{{1, 1, 1}, {1, 2, 3}, {1, 4, 9}}, {1, 2, 3}, Modulus -> 47]
     = {23, 2, 23}
    """

    messages: Final[dict[str, str]] = {
        "lslc": (
            "Coefficient matrix and target vector(s) or matrix "
            "do not have the same dimensions."
        ),
        "nosol": "Linear equation encountered that has no solution.",
        "matrix": "Argument `1` at position `2` is not a non-empty rectangular matrix.",
    }
    options = {"Modulus": "0"}
    summary_text: Final[str] = "solves linear systems in matrix form"

    def eval(self, m, b, evaluation: Evaluation, options: dict):
        "LinearSolve[m_, b_, OptionsPattern[LinearSolve]]"

        p = get_prime_modulus(self.get_option(options, "Modulus", evaluation))
        if p is None:
            return None
        matrix = matrix_data(m)
        if matrix is None:
            evaluation.message("LinearSolve", "matrix", m, 1)
            return
        if not b.has_form(SymbolList, None):
            return
        if len(b.elements) != len(matrix):
            evaluation.message("LinearSolve", "lslc")
            return

        for element in b.elements:
            if element.has_form(SymbolList, None):
                evaluation.message("LinearSolve", "matrix", b, 2)
                return

        if p:
            mod_matrix = matrix_mod(m, p)
            mod_b = vector_mod(b, p)
            if mod_matrix is None or mod_b is None:
                return None
            mod_solution = linear_solve_mod(mod_matrix, mod_b, p)
            if mod_solution is None:
                evaluation.message("LinearSolve", "nosol")
                return None
            return ListExpression(*(Integer(x) for x in mod_solution))

        system = [mm + [v.to_sympy()] for mm, v in zip(matrix, b.elements)]
        system = to_sympy_matrix(system)
        if system is None:
            evaluation.message("LinearSolve", "matrix", b, 2)
            return
        syms = [sympy.Dummy("LinearSolve_var%d" % k) for k in range(system.cols - 1)]
        sol = sympy.solve_linear_system(system, *syms)
        if sol:
            # substitute 0 for variables that are not in result dictionary
            free_vars = dict((sym, sympy.Integer(0)) for sym in syms if sym not in sol)
            sol.update(free_vars)
            sol = [
                (sol[sym] if sym in free_vars else sol[sym].subs(free_vars))
                for sym in syms
            ]
            return from_sympy(sol)
        else:
            evaluation.message("LinearSolve", "nosol")
            return


class MatrixExp(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/MatrixExp.html</url>

    <dl>
    <dt>'MatrixExp'[$m$]
        <dd>computes the exponential of the matrix $m$.
    </dl>

    >> MatrixExp[{{0, 2}, {0, 1}}]
     = {{1, -2 + 2 E}, {0, E}}

    >> MatrixExp[{{1.5, 0.5}, {0.5, 2.0}}]
     = {{5.16266, 3.02952}, {3.02952, 8.19218}}
    """

    messages: Final[dict[str, str]] = {
        "matrixexpnotimplemented": ("Matrix power not implemented for matrix `1`."),
        "matrix": "Argument `1` at position `2` is not a non-empty rectangular matrix.",
    }

    # TODO fix precision
    summary_text: Final[str] = "matrix exponentiation"

    def eval(self, m, evaluation: Evaluation):
        "MatrixExp[m_]"
        sympy_m = to_sympy_matrix(m)
        if sympy_m is None:
            evaluation.message("MatrixExp", "matrix", m, 1)
            return

        try:
            res = sympy_m.exp()
        except NotImplementedError:
            evaluation.message("MatrixExp", "matrixexpnotimplemented", m)
            return
        return from_sympy_matrix_as_matrix(res)


class MatrixPower(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/MatrixPower.html</url>

    <dl>
    <dt>'MatrixPower'[$m$, $n$]
        <dd>computes the $n$th power of a matrix $m$.
    </dl>

    >> MatrixPower[{{1, 2}, {1, 1}}, 10]
     = {{3363, 4756}, {2378, 3363}}

    >> MatrixPower[{{1, 2}, {2, 5}}, -3]
     = {{169, -70}, {-70, 29}}
    """

    messages: Final[dict[str, str]] = {
        "matrixpowernotimplemented": "Matrix power not implemented for matrix `1`.",
        "matrix": "Argument `1` at position `2` is not a non-empty rectangular matrix.",
        "matrixpowernotinvertible": "Matrix det == 0; not invertible",
    }
    summary_text: Final[str] = "power of a matrix"

    def eval(self, m, power, evaluation: Evaluation):
        "MatrixPower[m_, power_]"
        sympy_m = to_sympy_matrix(m)
        if sympy_m is None:
            evaluation.message("MatrixPower", "matrix", m, 1)
            return

        sympy_power = power.to_sympy()
        if sympy_power is None:
            return

        try:
            res = sympy_m**sympy_power
        except NotImplementedError:
            evaluation.message("MatrixPower", "matrixpowernotimplemented", m)
            return
        except ValueError:
            evaluation.message("MatrixPower", "matrixpowernotinvertible", m)
            return
        return from_sympy_matrix_as_matrix(res)


class MatrixRank(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/MatrixRank.html</url>

    <dl>
    <dt>'MatrixRank'[$matrix$]
        <dd>returns the rank of $matrix$.
    </dl>

    >> MatrixRank[{{1, 2, 3}, {4, 5, 6}, {7, 8, 9}}]
     = 2
    >> MatrixRank[{{1, 1, 0}, {1, 0, 1}, {0, 1, 1}}]
     = 3
    >> MatrixRank[{{a, b}, {3 a, 3 b}}]
     = 1

    The rank depends on the modulus used:
    >> MatrixRank[{{1, 0, 4}, {2, 0, 3}, {2, 1, 2}}, Modulus -> 5]
     = 2
    """

    messages: Final[dict[str, str]] = {
        "matrix": "Argument `1` at position `2` is not a non-empty rectangular matrix."
    }
    options = {"Modulus": "0"}
    summary_text: Final[str] = "rank of a matrix"

    def eval(self, m, evaluation: Evaluation, options: dict):
        "MatrixRank[m_, OptionsPattern[MatrixRank]]"

        p = get_prime_modulus(self.get_option(options, "Modulus", evaluation))
        if p is None:
            return None
        if p:
            mod_matrix = matrix_mod(m, p)
            if mod_matrix is None:
                return None
            return Integer(len(rref_mod(mod_matrix, p)[1]))

        matrix = to_sympy_matrix(m)
        if matrix is None:
            evaluation.message("MatrixRank", "matrix", m, 1)
            return
        rank = len(matrix.rref()[1])
        return Integer(rank)


class NullSpace(Builtin):
    """
    <url>:Kernel (null space):https://en.wikipedia.org/wiki/Kernel_(linear_algebra)</url> \
    (<url>:WMA link:https://reference.wolfram.com/language/ref/NullSpace.html</url>)

    <dl>
    <dt>'NullSpace'[$matrix$]
        <dd>returns a list of vectors that span the nullspace of $matrix$.
    </dl>

    >> NullSpace[{{1, 2, 3}, {4, 5, 6}, {7, 8, 9}}]
     = {{1, -2, 1}}

    >> A = {{1, 1, 0}, {1, 0, 1}, {0, 1, 1}};
    >> NullSpace[A]
     = {}
    >> MatrixRank[A]
     = 3

    With 'Modulus' -> $p$, the null space is computed modulo the prime $p$:
    >> NullSpace[A, Modulus -> 2]
     = {{1, 1, 1}}
    """

    messages: Final[dict[str, str]] = {
        "matrix": "Argument `1` at position `2` is not a non-empty rectangular matrix."
    }
    options = {"Modulus": "0"}
    summary_text: Final[str] = "generators for the null space of a matrix"

    def eval(self, m, evaluation: Evaluation, options: dict):
        "NullSpace[m_, OptionsPattern[NullSpace]]"

        p = get_prime_modulus(self.get_option(options, "Modulus", evaluation))
        if p is None:
            return None
        if p:
            mod_matrix = matrix_mod(m, p)
            if mod_matrix is None:
                return None
            return to_mathics_matrix(nullspace_mod(mod_matrix, p))

        matrix = to_sympy_matrix(m)
        if matrix is None:
            evaluation.message("NullSpace", "matrix", m, 1)
            return

        nullspace = matrix.nullspace()
        # convert n x 1 matrices to vectors
        nullspace = [list(vec) for vec in nullspace]
        return from_sympy(nullspace)


class PseudoInverse(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/PseudoInverse.html</url>

    <dl>
    <dt>'PseudoInverse'[$m$]
        <dd>computes the Moore-Penrose pseudoinverse of the matrix $m$.
        If $m$ is invertible, the pseudoinverse equals the inverse.
    </dl>

    >> PseudoInverse[{{1, 2}, {2, 3}, {3, 4}}]
     = {{-11 / 6, -1 / 3, 7 / 6}, {4 / 3, 1 / 3, -2 / 3}}

    >> PseudoInverse[{{1, 2, 0}, {2, 3, 0}, {3, 4, 1}}]
     = {{-3, 2, 0}, {2, -1, 0}, {1, -2, 1}}

    >> PseudoInverse[{{1.0, 2.5}, {2.5, 1.0}}]
     = {{-0.190476, 0.47619}, {0.47619, -0.190476}}
    """

    messages: Final[dict[str, str]] = {
        "matrix": "Argument `1` at position `2` is not a non-empty rectangular matrix."
    }
    summary_text: Final[str] = "Moore-Penrose pseudoinverse"

    def eval(self, m, evaluation: Evaluation):
        "PseudoInverse[m_]"

        matrix = to_sympy_matrix(m)
        if matrix is None:
            evaluation.message("PseudoInverse", "matrix", m, 1)
            return
        pinv = matrix.pinv()
        return from_sympy_matrix_as_matrix(pinv)


class QRDecomposition(Builtin):
    """
    <url>:QR Decomposition:https://en.wikipedia.org/wiki/QR_decomposition</url> \
    (<url>:WMA link:https://reference.wolfram.com/language/ref/QRDecomposition.html</url>)

    <dl>
    <dt>'QRDecomposition'[$m$]
        <dd>computes the QR decomposition of the matrix $m$.
    </dl>

    >> QRDecomposition[{{1, 2}, {3, 4}, {5, 6}}]
     = {{{Sqrt[35] / 35, 3 Sqrt[35] / 35, Sqrt[35] / 7}, {13 Sqrt[210] / 210, 2 Sqrt[210] / 105, -Sqrt[210] / 42}}, {{Sqrt[35], 44 Sqrt[35] / 35}, {0, 2 Sqrt[210] / 35}}}
    """

    messages: Final[dict[str, str]] = {
        "sympy": "SymPy is unable to perform the QR decomposition.",
        "matrix": "Argument `1` at position `2` is not a non-empty rectangular matrix.",
    }
    summary_text: Final[str] = "qr decomposition"

    def eval(self, m, evaluation: Evaluation):
        "QRDecomposition[m_]"

        matrix = to_sympy_matrix(m)
        if matrix is None:
            evaluation.message("QRDecomposition", "matrix", m, 1)
            return
        try:
            Q, R = matrix.QRdecomposition()
        except sympy.matrices.MatrixError:
            evaluation.message("QRDecomposition", "sympy")
            return
        Q = Q.transpose()
        return ListExpression(
            from_sympy_matrix_as_matrix(Q), from_sympy_matrix_as_matrix(R)
        )


class RowReduce(Builtin):
    """
    <url>:WMA link:https://reference.wolfram.com/language/ref/RowReduce.html</url>

    <dl>
    <dt>'RowReduce'[$matrix$]
        <dd>returns the reduced row-echelon form of $matrix$.
    </dl>

    >> RowReduce[{{1, 0, a}, {1, 1, b}}]
     = {{1, 0, a}, {0, 1, -a + b}}

    >> RowReduce[{{1, 2, 3}, {4, 5, 6}, {7, 8, 9}}] // MatrixForm
     = 1   0   -1
     .
     . 0   1   2
     .
     . 0   0   0

    With 'Modulus' -> $p$, the reduction is done modulo the prime $p$:
    >> RowReduce[{{1, 0, 4}, {2, 0, 3}, {2, 1, 2}}, Modulus -> 5]
     = {{1, 0, 4}, {0, 1, 4}, {0, 0, 0}}
    """

    messages: Final[dict[str, str]] = {
        "matrix": "Argument `1` at position `2` is not a non-empty rectangular matrix."
    }
    options = {"Modulus": "0"}
    summary_text: Final[str] = "matrix reduced row-echelon form"

    def eval(self, m, evaluation: Evaluation, options: dict):
        "RowReduce[m_, OptionsPattern[RowReduce]]"

        p = get_prime_modulus(self.get_option(options, "Modulus", evaluation))
        if p is None:
            return None
        if p:
            mod_matrix = matrix_mod(m, p)
            if mod_matrix is None:
                return None
            return to_mathics_matrix(rref_mod(mod_matrix, p)[0])

        matrix = to_sympy_matrix(m)
        if matrix is None:
            evaluation.message("RowReduce", "matrix", m, 1)
            return
        reduced = matrix.rref()[0]
        return from_sympy_matrix_as_matrix(reduced)


class SingularValueDecomposition(Builtin):
    """
    <url>:Singular Value Decomposition:https://en.wikipedia.org/wiki/Singular_value_decomposition</url> \
    (<url>:WMA link:https://reference.wolfram.com/language/ref/SingularValueDecomposition.html</url>)

    <dl>
      <dt>'SingularValueDecomposition'[$m$]
      <dd>calculates the singular value decomposition for the matrix $m$.
    </dl>

    'SingularValueDecomposition' returns $u$, $s$, $w$ such that $m$=$u$ $s$ $v$,
    $u$\'$u$=1, $v$\'$v$=1, and $s$ is diagonal.

    >> SingularValueDecomposition[{{1.5, 2.0}, {2.5, 3.0}}]
     = {{{0.538954, 0.842335}, {0.842335, -0.538954}}, {{4.63555, 0.}, {0., 0.107862}}, {{0.628678, 0.777666}, {-0.777666, 0.628678}}}
    """

    # SymPy lacks symbolic SVD.
    """
    >> SingularValueDecomposition[{{1, 2}, {2, 3}, {3, 4}}]
     = {{-11 / 6, -1 / 3, 7 / 6}, {4 / 3, 1 / 3, -2 / 3}}

    >> SingularValueDecomposition[{{1, 2, 0}, {2, 3, 0}, {3, 4, 1}}]
     = {{-3, 2, 0}, {2, -1, 0}, {1, -2, 1}}
    """

    messages: Final[dict[str, str]] = {
        "nosymb": "Symbolic SVD is not implemented, performing numerically.",
        "matrix": "Argument `1` at position `2` is not a non-empty rectangular matrix.",
    }
    summary_text: Final[str] = "singular value decomposition"

    def eval(self, m, evaluation: Evaluation):
        "SingularValueDecomposition[m_]"

        matrix = to_mpmath_matrix(m)
        if matrix is None:
            evaluation.message("SingularValueDecomposition", "matrix", m, 1)
            return

        if not matrix_has_inexact(m):
            # symbolic argument (not implemented)
            evaluation.message("SingularValueDecomposition", "nosymb")

        U, S, V = mpmath.svd(matrix)
        S = mpmath.diag(S)
        U_list = to_mathics_list(*U.tolist())
        S_list = to_mathics_list(*S.tolist())
        V_list = to_mathics_list(*V.tolist())
        return ListExpression(*[U_list, S_list, V_list])


class Tr(Builtin):
    """
    <url>:Matrix trace:https://en.wikipedia.org/wiki/Trace_(linear_algebra)</url> \
    (<url>:WMA link:https://reference.wolfram.com/language/ref/Tr.html</url>)

    <dl>
      <dt>'Tr'[$m$]
      <dd>computes the trace of the matrix $m$.
    </dl>

    >> Tr[{{1, 2, 3}, {4, 5, 6}, {7, 8, 9}}]
     = 15

    Symbolic trace:
    >> Tr[{{a, b, c}, {d, e, f}, {g, h, i}}]
     = a + e + i
    """

    messages: Final[dict[str, str]] = {"matsq": "The matrix `1` is not square."}
    summary_text: Final[str] = "trace of a matrix"

    # TODO: generalize to vectors and higher-rank tensors, and allow function arguments for application

    def eval(self, m, evaluation: Evaluation):
        "Tr[m_]"

        matrix = to_sympy_matrix(m)
        if matrix is None or matrix.cols != matrix.rows or matrix.cols == 0:
            evaluation.message("Tr", "matsq", m)
            return
        tr = matrix.trace()
        return from_sympy(tr)

# -*- coding: utf-8 -*-
"""
Model Context Protocol (MCP) Server for Mathics3 (Wolfram Language + Projective CAS).

Exposes a standard-library JSON-RPC 2.0 stdio MCP server (`mathics3-mcp` or
`python -m mathics.mcp_server`, requiring no extra MCP SDK package beyond Mathics3's
own core dependencies such as SymPy) allowing AI agents (Claude, OpenCode, Cursor, etc.)
to evaluate Wolfram Language expressions, symbolic & improper integrals over
Q(i, sqrt(d-1)), Riemann sphere contour integrals, Cauchy-Lagrange residues,
Pade approximants, and arbitrary-precision numeric evaluations without requiring
a proprietary Wolfram Engine license.
"""

from __future__ import annotations

import contextlib
import json
import sys
import traceback
from typing import Any, Dict, Optional

import sympy as sp

from mathics.core.convert.sympy import from_sympy
from mathics.core.element import EvalMixin
from mathics.session import MathicsSession, load_default_settings_files
from mathics.version import __version__

SERVER_NAME = "mathics3-mcp"
PROTOCOL_VERSION = "2024-11-05"

TOOLS_SPEC = [
    {
        "name": "wolfram_eval",
        "description": (
            "Evaluate any Wolfram Language (Mathematica) expression in a persistent Mathics3 session. "
            "Returns the exact result in InputForm, optional TeXForm (LaTeX), and any printed/warning messages."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Wolfram Language expression, e.g. 'Integrate[Sin[x^2], {x, 0, Infinity}]' or 'Solve[x^4 + 1 == 0, x]'.",
                },
                "include_tex": {
                    "type": "boolean",
                    "default": True,
                    "description": "Include TeXForm (LaTeX) rendering of the result.",
                },
            },
            "required": ["code"],
        },
    },
    {
        "name": "wolfram_integrate",
        "description": (
            "Compute an indefinite, definite, or improper integral in Wolfram Language using the "
            "Projective Calculus kernel over Q(i, sqrt(d-1)) and SymPy. Supports arbitrary-precision numeric evaluation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "expr": {
                    "type": "string",
                    "description": "Integrand in Wolfram Language syntax, e.g. '1/(1 + x^4)', 'Sqrt[Tan[x]]', 'Sin[x^2]'.",
                },
                "var": {
                    "type": "string",
                    "default": "x",
                    "description": "Integration variable name, e.g. 'x' or 'z'.",
                },
                "lower": {
                    "type": "string",
                    "description": "Optional lower limit (e.g. '0', '-Infinity', '1 + I'). Omit for indefinite integral.",
                },
                "upper": {
                    "type": "string",
                    "description": "Optional upper limit (e.g. '1', 'Infinity', '2 + 3 I'). Omit for indefinite integral.",
                },
                "numeric_precision": {
                    "type": "integer",
                    "minimum": 2,
                    "description": "Optional arbitrary precision (number of decimal digits, e.g. 50 or 200) via N[..., digits].",
                },
            },
            "required": ["expr"],
        },
    },
    {
        "name": "wolfram_contour_integrate",
        "description": (
            "Compute a closed contour integral ContourIntegrate[expr, {var, center, radius}] around "
            "the circle |var - center| = radius on the Riemann sphere P^1(C) via Ostrowski-Hermite reduction "
            "and Cauchy-Lagrange residues."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "expr": {
                    "type": "string",
                    "description": "Rational integrand in Wolfram Language syntax, e.g. '1/(1 + z^4)'.",
                },
                "var": {
                    "type": "string",
                    "default": "z",
                    "description": "Complex variable name (default: 'z').",
                },
                "center": {
                    "type": "string",
                    "default": "0",
                    "description": "Complex circle center, e.g. '0', 'I', '1 + I'.",
                },
                "radius": {
                    "type": "string",
                    "default": "1",
                    "description": "Positive circle radius, e.g. '1' or '2'.",
                },
            },
            "required": ["expr"],
        },
    },
    {
        "name": "wolfram_residue",
        "description": (
            "Compute the Cauchy-Lagrange residue Residue[expr, {var, pole}] at any pole on the "
            "Riemann sphere P^1(C), including 'Infinity'."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "expr": {
                    "type": "string",
                    "description": "Meromorphic expression in Wolfram Language syntax, e.g. '1/(1 + z^4)' or '1/z'.",
                },
                "var": {
                    "type": "string",
                    "default": "z",
                    "description": "Complex variable name (default: 'z').",
                },
                "pole": {
                    "type": "string",
                    "description": "Pole location in C or 'Infinity', e.g. '(1 + I)/Sqrt[2]' or 'Infinity'.",
                },
            },
            "required": ["expr", "pole"],
        },
    },
    {
        "name": "wolfram_pade_approximant",
        "description": (
            "Compute the exact rational Pade approximant PadeApproximant[expr, {var, x0, {m, n}}] "
            "of degree [m/n] about var = x0."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "expr": {
                    "type": "string",
                    "description": "Expression in Wolfram Language syntax, e.g. 'Exp[x]' or 'ArcTan[x]'.",
                },
                "var": {
                    "type": "string",
                    "default": "x",
                    "description": "Variable name (default: 'x').",
                },
                "x0": {
                    "type": "string",
                    "default": "0",
                    "description": "Expansion point x0 (default: '0').",
                },
                "m": {
                    "type": "integer",
                    "minimum": 0,
                    "default": 3,
                    "description": "Numerator polynomial degree m >= 0.",
                },
                "n": {
                    "type": "integer",
                    "minimum": 0,
                    "default": 3,
                    "description": "Denominator polynomial degree n >= 0.",
                },
            },
            "required": ["expr"],
        },
    },
    {
        "name": "wolfram_reset_session",
        "description": "Reset the persistent Mathics3 Wolfram Language session, clearing all user definitions.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


def _pole_strictly_inside_circle(pole_sp: Any, center_sp: Any, radius_sp: Any) -> bool:
    """
    Determine whether |pole_sp - center_sp| < radius_sp using exact SymPy
    squared-modulus comparison when decidable, falling back to 50-digit
    arbitrary-precision evaluation when exact algebraic sign determination
    remains symbolic.
    """
    if radius_sp.is_number and radius_sp.is_real is False:
        raise ValueError(
            f"Contour radius must be a positive real number, got {radius_sp}."
        )
    diff = sp.simplify(pole_sp - center_sp)
    dist_sq = sp.simplify(sp.re(diff) ** 2 + sp.im(diff) ** 2)
    rad_sq = sp.simplify(radius_sp**2)
    cmp_rel = sp.simplify(dist_sq - rad_sq)
    if cmp_rel.is_negative is True:
        return True
    if cmp_rel.is_nonnegative is True:
        return False
    # High-precision (50 digits) fallback for algebraic numbers whose sign is not immediately simplified
    diff_num = sp.N(dist_sq - rad_sq, 50)
    return bool(diff_num < 0)


class MathicsMCPServer:
    """Persistent Mathics3 MCP Server handling JSON-RPC 2.0 tool requests."""

    def __init__(self) -> None:
        self._session: Optional[MathicsSession] = None

    @property
    def session(self) -> MathicsSession:
        if self._session is None:
            with contextlib.redirect_stdout(sys.stderr):
                self._session = MathicsSession()
                load_default_settings_files(self._session.definitions)
        return self._session

    def reset_session(self) -> None:
        with contextlib.redirect_stdout(sys.stderr):
            self._session = MathicsSession()
            load_default_settings_files(self._session.definitions)

    def _format_sympy_result(self, sympy_val: Any) -> str:
        m_expr = from_sympy(sympy_val)
        m_res = (
            m_expr.evaluate(self.session.evaluation)
            if isinstance(m_expr, EvalMixin)
            else m_expr
        )
        return str(self.session.evaluation.format_output(m_res, format="text"))

    def eval_wl(self, code: str, include_tex: bool = True) -> Dict[str, Any]:
        with contextlib.redirect_stdout(sys.stderr):
            res = self.session.evaluate_as_in_cli(code)
            out_msgs = [str(getattr(m, "text", m)) for m in (res.out or [])]
            payload: Dict[str, Any] = {
                "input": code,
                "result": res.result,
                "messages": out_msgs,
                "line_no": res.line_no,
            }
            if include_tex and res.result is not None and res.result != "Null":
                try:
                    tex_res = self.session.evaluate_as_in_cli(f"TeXForm[{res.result}]")
                    payload["tex"] = tex_res.result
                except Exception:
                    payload["tex"] = None
            return payload

    def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        if name == "wolfram_eval":
            if "code" not in arguments:
                raise ValueError("Missing required argument 'code'.")
            code = str(arguments["code"])
            include_tex = bool(arguments.get("include_tex", True))
            return self.eval_wl(code, include_tex=include_tex)

        if name == "wolfram_integrate":
            if "expr" not in arguments:
                raise ValueError("Missing required argument 'expr'.")
            expr = str(arguments["expr"])
            var = str(arguments.get("var", "x"))
            lower = arguments.get("lower")
            upper = arguments.get("upper")
            prec = arguments.get("numeric_precision")

            if lower is not None and upper is not None:
                wl_cmd = f"Integrate[{expr}, {{{var}, {lower}, {upper}}}]"
            else:
                wl_cmd = f"Integrate[{expr}, {var}]"

            out = self.eval_wl(wl_cmd, include_tex=True)
            if prec is not None:
                n_digits = int(prec)
                if n_digits < 2:
                    raise ValueError("numeric_precision must be >= 2.")
                if out.get("result"):
                    with contextlib.redirect_stdout(sys.stderr):
                        n_res = self.session.evaluate_as_in_cli(
                            f"N[{out['result']}, {n_digits}]"
                        )
                    out["numeric_value"] = n_res.result
                    out["numeric_precision"] = n_digits
            return out

        if name == "wolfram_contour_integrate":
            if "expr" not in arguments:
                raise ValueError("Missing required argument 'expr'.")
            expr = str(arguments["expr"])
            var = str(arguments.get("var", "z"))
            center = str(arguments.get("center", "0"))
            radius = str(arguments.get("radius", "1"))
            wl_cmd = f"ContourIntegrate[{expr}, {{{var}, {center}, {radius}}}]"
            out = self.eval_wl(wl_cmd, include_tex=True)
            res_str = str(out.get("result") or "")
            if res_str.startswith("ContourIntegrate["):
                with contextlib.redirect_stdout(sys.stderr):
                    var_expr = self.session.evaluate(var)
                    f_expr = self.session.evaluate(expr)
                    c_expr = self.session.evaluate(center)
                    r_expr = self.session.evaluate(radius)
                    if None not in (var_expr, f_expr, c_expr, r_expr):
                        z_sp = var_expr.to_sympy()
                        f_sp = f_expr.to_sympy()
                        c_sp = c_expr.to_sympy()
                        r_sp = r_expr.to_sympy()
                        if None not in (
                            z_sp,
                            f_sp,
                            c_sp,
                            r_sp,
                        ) and f_sp.is_rational_function(z_sp):
                            if getattr(r_sp, "is_nonpositive", False) is True:
                                raise ValueError(
                                    f"Contour radius must be strictly positive, got {radius}."
                                )
                            _, den = sp.fraction(sp.cancel(f_sp))
                            poles = sp.roots(sp.Poly(den, z_sp))
                            res_sum = sp.Integer(0)
                            for p_sym in poles:
                                if _pole_strictly_inside_circle(p_sym, c_sp, r_sp):
                                    res_sum += sp.residue(f_sp, z_sp, p_sym)
                            val_sp = sp.simplify(2 * sp.pi * sp.I * res_sum)
                            out["result"] = self._format_sympy_result(val_sp)
                            try:
                                tex_res = self.session.evaluate_as_in_cli(
                                    f"TeXForm[{out['result']}]"
                                )
                                out["tex"] = tex_res.result
                            except Exception:
                                out["tex"] = None
                            return out
            return out

        if name == "wolfram_residue":
            if "expr" not in arguments or "pole" not in arguments:
                raise ValueError("Missing required arguments 'expr' and/or 'pole'.")
            expr = str(arguments["expr"])
            var = str(arguments.get("var", "z"))
            pole = str(arguments["pole"])
            wl_cmd = f"Residue[{expr}, {{{var}, {pole}}}]"
            out = self.eval_wl(wl_cmd, include_tex=True)
            res_str = str(out.get("result") or "")
            if res_str.startswith("Residue["):
                with contextlib.redirect_stdout(sys.stderr):
                    var_expr = self.session.evaluate(var)
                    f_expr = self.session.evaluate(expr)
                    pole_expr = self.session.evaluate(pole)
                    if None not in (var_expr, f_expr, pole_expr):
                        z_sp = var_expr.to_sympy()
                        f_sp = f_expr.to_sympy()
                        p_sp = pole_expr.to_sympy()
                        if None not in (z_sp, f_sp, p_sp):
                            if (
                                p_sp is sp.oo
                                or p_sp is -sp.oo
                                or p_sp is sp.zoo
                                or pole.strip() in ("Infinity", "ComplexInfinity")
                            ):
                                w_sp = sp.Dummy("w_inf")
                                r_sp = sp.simplify(
                                    sp.residue(
                                        (-1 / (w_sp**2)) * f_sp.subs(z_sp, 1 / w_sp),
                                        w_sp,
                                        0,
                                    )
                                )
                            else:
                                r_sp = sp.simplify(sp.residue(f_sp, z_sp, p_sp))
                            out["result"] = self._format_sympy_result(r_sp)
                            try:
                                tex_res = self.session.evaluate_as_in_cli(
                                    f"TeXForm[{out['result']}]"
                                )
                                out["tex"] = tex_res.result
                            except Exception:
                                out["tex"] = None
                            return out
            return out

        if name == "wolfram_pade_approximant":
            if "expr" not in arguments:
                raise ValueError("Missing required argument 'expr'.")
            expr = str(arguments["expr"])
            var = str(arguments.get("var", "x"))
            x0 = str(arguments.get("x0", "0"))
            m = int(arguments.get("m", 3))
            n = int(arguments.get("n", 3))
            if m < 0 or n < 0:
                raise ValueError(
                    f"Pade approximant degrees m and n must be non-negative integers (got m={m}, n={n})."
                )
            wl_cmd = f"PadeApproximant[{expr}, {{{var}, {x0}, {{{m}, {n}}}}}]"
            out = self.eval_wl(wl_cmd, include_tex=True)
            res_str = str(out.get("result") or "")
            if res_str.startswith("PadeApproximant["):
                with contextlib.redirect_stdout(sys.stderr):
                    var_expr = self.session.evaluate(var)
                    f_expr = self.session.evaluate(expr)
                    x0_expr = self.session.evaluate(x0)
                    if None not in (var_expr, f_expr, x0_expr):
                        x_sp = var_expr.to_sympy()
                        f_sp = f_expr.to_sympy()
                        x0_sp = x0_expr.to_sympy()
                        if None not in (x_sp, f_sp, x0_sp):
                            dx = sp.Dummy("dx_pade")
                            order = m + n
                            ser = sp.series(
                                f_sp.subs(x_sp, x0_sp + dx), dx, 0, order + 1
                            ).removeO()
                            c = [
                                sp.simplify(ser.coeff(dx, k)) for k in range(order + 1)
                            ]
                            c[0] = sp.simplify(ser.subs(dx, 0))
                            if n == 0:
                                pade_sp = sp.expand(
                                    sum(
                                        c[k] * ((x_sp - x0_sp) ** k)
                                        for k in range(m + 1)
                                    )
                                )
                            else:
                                mat = sp.Matrix(
                                    [
                                        [
                                            c[k - j] if (k - j) >= 0 else sp.Integer(0)
                                            for j in range(1, n + 1)
                                        ]
                                        for k in range(m + 1, m + n + 1)
                                    ]
                                )
                                rhs = sp.Matrix(
                                    [-c[k] for k in range(m + 1, m + n + 1)]
                                )
                                try:
                                    b_sol = mat.LUsolve(rhs)
                                except Exception as exc:
                                    raise ValueError(
                                        f"Singular Toeplitz matrix for Pade [{m}/{n}] approximant of {expr} at {var}={x0}: {exc}"
                                    ) from exc
                                b_coeffs = [sp.Integer(1)] + [
                                    sp.simplify(b_sol[j]) for j in range(n)
                                ]
                                a_coeffs = [
                                    sp.simplify(
                                        sum(
                                            b_coeffs[j] * c[k - j]
                                            for j in range(min(k, n) + 1)
                                        )
                                    )
                                    for k in range(m + 1)
                                ]
                                u_var = x_sp - x0_sp
                                num_sp = sum(
                                    a_coeffs[k] * (u_var**k) for k in range(m + 1)
                                )
                                den_sp = sum(
                                    b_coeffs[j] * (u_var**j) for j in range(n + 1)
                                )
                                pade_sp = sp.cancel(num_sp / den_sp)
                            out["result"] = self._format_sympy_result(pade_sp)
                            try:
                                tex_res = self.session.evaluate_as_in_cli(
                                    f"TeXForm[{out['result']}]"
                                )
                                out["tex"] = tex_res.result
                            except Exception:
                                out["tex"] = None
                            return out
            return out

        if name == "wolfram_reset_session":
            self.reset_session()
            return {"status": "reset", "message": "Mathics3 session reset."}

        raise ValueError(f"Unknown MCP tool: {name!r}")

    def handle_request(self, request: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
            req_id = request.get("id") if isinstance(request, dict) else None
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32600,
                    "message": "Invalid Request: expected a JSON-RPC 2.0 request object.",
                },
            }

        method = request.get("method")
        has_id = "id" in request and request.get("id") is not None
        req_id = request.get("id")
        params = request.get("params") or {}

        if not isinstance(method, str) or not method:
            return {
                "jsonrpc": "2.0",
                "id": req_id if has_id else None,
                "error": {
                    "code": -32600,
                    "message": "Invalid Request: missing or non-string 'method'.",
                },
            }

        if not isinstance(params, dict):
            if not has_id:
                return None
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32602,
                    "message": "Invalid params: 'params' must be an object.",
                },
            }

        # JSON-RPC 2.0 notifications omit "id" (e.g. "notifications/initialized")
        if not has_id:
            if method.startswith("notifications/") or method == "initialized":
                return None
            return None

        try:
            if method == "initialize":
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": PROTOCOL_VERSION,
                        "capabilities": {"tools": {}},
                        "serverInfo": {
                            "name": SERVER_NAME,
                            "version": __version__,
                        },
                    },
                }

            if method == "ping":
                return {"jsonrpc": "2.0", "id": req_id, "result": {}}

            if method == "tools/list":
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"tools": TOOLS_SPEC},
                }

            if method == "tools/call":
                tool_name = params.get("name", "")
                tool_args = params.get("arguments") or {}
                if not isinstance(tool_args, dict):
                    raise ValueError("Tool 'arguments' must be a JSON object.")
                payload = self.call_tool(tool_name, tool_args)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(
                                    payload, ensure_ascii=False, indent=2
                                ),
                            }
                        ],
                        "isError": False,
                    },
                }

            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32601,
                    "message": f"Method not found: {method}",
                },
            }
        except ValueError as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {
                                    "error": str(exc),
                                },
                                ensure_ascii=False,
                            ),
                        }
                    ],
                    "isError": True,
                },
            }
        except Exception as exc:
            sys.stderr.write(
                f"[mathics3-mcp] Unhandled error in tool call: {traceback.format_exc()}\n"
            )
            sys.stderr.flush()
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {
                                    "error": f"{type(exc).__name__}: {exc}",
                                },
                                ensure_ascii=False,
                            ),
                        }
                    ],
                    "isError": True,
                },
            }


def _write_response(resp: Dict[str, Any], framed: bool) -> None:
    out_bytes = json.dumps(resp, ensure_ascii=False).encode("utf-8")
    stdout_buf = getattr(sys.stdout, "buffer", None)
    if framed:
        header = f"Content-Length: {len(out_bytes)}\r\n\r\n".encode("ascii")
        if stdout_buf is not None:
            stdout_buf.write(header + out_bytes)
            stdout_buf.flush()
        else:
            sys.stdout.write(header.decode("ascii") + out_bytes.decode("utf-8"))
            sys.stdout.flush()
    else:
        if stdout_buf is not None:
            stdout_buf.write(out_bytes + b"\n")
            stdout_buf.flush()
        else:
            sys.stdout.write(out_bytes.decode("utf-8") + "\n")
            sys.stdout.flush()


def main() -> int:
    """Run the Mathics3 MCP Server over binary stdin/stdout (JSON-RPC 2.0)."""
    server = MathicsMCPServer()
    stdin_buf = getattr(sys.stdin, "buffer", None)

    while True:
        if stdin_buf is not None:
            raw_bytes = stdin_buf.readline()
            if not raw_bytes:
                break
            line = raw_bytes.decode("utf-8", errors="replace").strip()
        else:
            raw_str = sys.stdin.readline()
            if not raw_str:
                break
            line = raw_str.strip()

        if not line:
            continue

        framed = False
        if line.lower().startswith("content-length:"):
            framed = True
            try:
                length = int(line.split(":", 1)[1].strip())
            except ValueError:
                _write_response(
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {
                            "code": -32700,
                            "message": "Parse error: invalid Content-Length header.",
                        },
                    },
                    framed=True,
                )
                continue

            # Consume remaining HTTP-style header lines until empty line
            while True:
                hdr_line = (
                    stdin_buf.readline().decode("utf-8", errors="replace")
                    if stdin_buf is not None
                    else sys.stdin.readline()
                )
                if not hdr_line or not hdr_line.strip():
                    break

            if stdin_buf is not None:
                body_bytes = stdin_buf.read(length)
                body = body_bytes.decode("utf-8", errors="replace")
            else:
                body = sys.stdin.read(length)
        else:
            body = line

        try:
            req = json.loads(body)
        except json.JSONDecodeError as exc:
            _write_response(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {
                        "code": -32700,
                        "message": f"Parse error: {exc.msg}",
                    },
                },
                framed=framed,
            )
            continue

        resp = server.handle_request(req)
        if resp is not None:
            _write_response(resp, framed=framed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

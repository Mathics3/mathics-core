# -*- coding: utf-8 -*-
"""
Shared front-end input completion, inline symbol inspection, and multi-line
completeness checking for Mathics3 frontends.
"""

from typing import Literal, Optional, Tuple

from mathics_scanner.characters import NAMED_CHARACTERS
from mathics_scanner.errors import (
    IncompleteSyntaxError,
    NamedCharacterSyntaxError,
    SyntaxError as ScannerSyntaxError,
)
from mathics_scanner.feed import SingleLineFeeder
from mathics_scanner.location import ContainerKind
from mathics_scanner.tokeniser import Token, Tokeniser

from mathics.core.definitions import Definitions
from mathics.core.parser.feed import MathicsMultiLineFeeder
from mathics.core.parser.util import parser
from mathics.core.symbols import Symbol, strip_context
from mathics.doc.online import online_doc_string

CompletenessStatus = Literal["complete", "incomplete", "invalid"]


def _tokenize_prefix(prefix: str) -> Tuple[list[Token], Optional[str]]:
    """
    Tokenize `prefix` using `mathics_scanner.tokeniser.Tokeniser`.
    Returns `(tokens, unfinished_named_char)` where `unfinished_named_char`
    comes directly from `NamedCharacterSyntaxError` when the cursor sits inside
    an unclosed `\\[NamedCharacter`.
    """
    feeder = SingleLineFeeder(prefix, "<completion>", ContainerKind.STRING)
    tokeniser = Tokeniser(feeder)
    tokens: list[Token] = []
    unfinished_named_char: Optional[str] = None
    while True:
        try:
            tok = tokeniser.next()
        except NamedCharacterSyntaxError as err:
            if err.args and isinstance(err.args[-1], str):
                unfinished_named_char = err.args[-1]
            break
        except ScannerSyntaxError:
            break
        if tok.tag == "END":
            break
        tokens.append(tok)
    return tokens, unfinished_named_char


def _enclosing_function_from_tokens(tokens: list[Token]) -> Optional[str]:
    """Return the innermost unclosed `Func[...` symbol name from `tokens`."""
    call_stack: list[Optional[str]] = []
    prev_symbol: Optional[str] = None
    for tok in tokens:
        if tok.tag == "Symbol":
            prev_symbol = tok.text
        elif tok.tag == "OpenSquare":
            call_stack.append(prev_symbol)
            prev_symbol = None
        elif tok.tag == "CloseSquare":
            if call_stack:
                call_stack.pop()
            prev_symbol = None
        else:
            prev_symbol = None

    for fn_name in reversed(call_stack):
        if fn_name:
            return fn_name
    return None


def get_completion_candidates(definitions: Definitions, prefix: str) -> list[str]:
    """Return symbol completion names matching `prefix` in `definitions`."""
    if not prefix:
        return []
    matches = definitions.get_matching_names(prefix + "*")
    if "`" not in prefix:
        matches = [strip_context(m) for m in matches]
    return matches


def complete(
    definitions: Definitions, code: str, cursor_pos: int
) -> Tuple[list[str], int, int]:
    """
    Return `(candidates, start_pos, end_pos)` for the symbol or unfinished
    `\\[NamedCharacter]` at `cursor_pos`.
    """
    cursor_pos = max(0, min(cursor_pos, len(code)))
    tokens, unfinished_named_char = _tokenize_prefix(code[:cursor_pos])

    if unfinished_named_char is not None:
        start_pos = cursor_pos - len(unfinished_named_char) - 2
        candidates = [
            f"\\[{name}]"
            for name in sorted(NAMED_CHARACTERS.keys())
            if name.startswith(unfinished_named_char)
        ]
        return candidates, start_pos, cursor_pos

    if tokens:
        last = tokens[-1]
        if (
            last.tag in ("Symbol", "Pattern")
            and last.pos + len(last.text) == cursor_pos
        ):
            return (
                get_completion_candidates(definitions, last.text),
                last.pos,
                cursor_pos,
            )

    return [], cursor_pos, cursor_pos


def inspect_symbol(
    definitions: Definitions,
    code: str,
    cursor_pos: int,
    is_long_form: bool = True,
) -> Optional[str]:
    """
    Return documentation text (`online_doc_string`) for the symbol at `cursor_pos`
    or the innermost enclosing function call `Func[...]`, or `None` if unknown.
    """
    cursor_pos = max(0, min(cursor_pos, len(code)))
    tokens, unfinished_named_char = _tokenize_prefix(code[:cursor_pos])
    if unfinished_named_char is not None:
        return None

    candidates: list[str] = []
    if tokens:
        last = tokens[-1]
        if (
            last.tag in ("Symbol", "Pattern")
            and last.pos + len(last.text) == cursor_pos
        ):
            candidates.append(last.text)

    enclosing = _enclosing_function_from_tokens(tokens)
    if enclosing and enclosing not in candidates:
        candidates.append(enclosing)

    for name in candidates:
        full_name = name if "`" in name else definitions.lookup_name(name)
        try:
            definitions.get_definition(full_name, only_if_exists=True)
        except KeyError:
            continue
        doc = online_doc_string(Symbol(full_name), definitions, is_long_form)
        if doc:
            return doc

    return None


def is_input_complete(code: str) -> CompletenessStatus:
    """
    Check whether multi-line Mathics3 input is complete using `MathicsMultiLineFeeder`
    and the Mathics3 parser (`"complete"`, `"incomplete"`, or `"invalid"`).
    """
    if not code.strip():
        return "complete"

    feeder = MathicsMultiLineFeeder(code, "<completion>", ContainerKind.STRING)
    try:
        while not feeder.empty():
            parser.parse(feeder)
    except IncompleteSyntaxError:
        return "incomplete"
    except ScannerSyntaxError:
        return "invalid"

    return "complete"

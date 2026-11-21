"""Hand-written Pine Script lexer.

Produces a flat token stream with explicit NEWLINE / INDENT / DEDENT tokens.

Rules implemented (from the public Pine Script User Manual, "Script structure"
and "Line wrapping"):
  * Block indentation is 4 spaces (or one tab) per level.
  * A physical line whose indentation is NOT a multiple of 4 continues the
    previous logical line (line wrapping).
  * Newlines inside (...) or [...] never terminate a logical line.
  * A line ending with a binary operator, ',' , '?', ':' or '=>' is treated as
    wrapped too (more lenient than TradingView, never ambiguous).
  * `//` starts a comment.  `//@name value` comments are *annotations*
    (e.g. //@version=6, //@description, //@function, //@param) and are
    collected separately in `Lexer.annotations`.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from .errors import LexError

KEYWORDS = {
    "and", "or", "not", "if", "else", "for", "to", "by", "in", "while",
    "switch", "var", "varip", "true", "false", "break", "continue",
}

# soft keywords (import export method type enum as) are NAME tokens and are
# recognised by the parser from context, because older scripts use them as
# identifiers / argument names (e.g. input(..., type=input.integer)).

# order matters: longest first
OPERATORS = [
    ":=", "+=", "-=", "*=", "/=", "%=", "==", "!=", "<=", ">=", "=>",
    "?", ":", "+", "-", "*", "/", "%", "<", ">", "=", "(", ")", "[", "]",
    ",", ".",
]

CONTINUATION_TAIL = {"?", ":", "+", "-", "*", "/", "%", "<", ">",
                     "==", "!=", "<=", ">=", "and", "or", "not", "=",
                     ":=", "+=", "-=", "*=", "/=", "%="}

_NUM_RE = re.compile(r"(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?")
_ID_RE = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
_COLOR_RE = re.compile(r"#([0-9a-fA-F]{8}|[0-9a-fA-F]{6})")
_ANNOT_RE = re.compile(r"//@([A-Za-z_]+)\s*=?\s*(.*)$")


@dataclass
class Token:
    type: str      # NAME KEYWORD INT FLOAT STRING COLOR OP NEWLINE INDENT DEDENT EOF
    value: object
    line: int
    col: int

    def __repr__(self):  # compact for debugging/tests
        return f"{self.type}:{self.value!r}"


@dataclass
class Annotation:
    name: str
    value: str
    line: int


def _join_wrapped_strings(src: str) -> str:
    """Join string literals that wrap onto the next line (allowed inside a call's
    parentheses).  The newline and the continuation line's indentation become one
    space; the removed line breaks are re-inserted after the logical line so that
    line numbers in error messages stay correct."""
    if "\n" not in src:
        return src
    out = []
    i, n = 0, len(src)
    q = None
    owed = 0
    while i < n:
        c = src[i]
        if q is None:
            if c == "/" and src.startswith("//", i):
                j = src.find("\n", i)
                j = n if j < 0 else j
                out.append(src[i:j])
                i = j
                continue
            if c in "\"'":
                q = c
            elif c == "\n" and owed:
                out.append("\n" * owed)
                owed = 0
            out.append(c)
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            out.append(src[i:i + 2])
            i += 2
            continue
        if c == q:
            q = None
        elif c == "\n":
            j = i + 1
            while j < n and src[j] in " \t\xa0":
                j += 1
            out.append(" ")
            owed += 1
            i = j
            continue
        out.append(c)
        i += 1
    return "".join(out)


class Lexer:
    def __init__(self, source: str):
        self.src = _join_wrapped_strings(source.replace("\r\n", "\n").replace("\r", "\n"))
        self.tokens: list[Token] = []
        self.annotations: list[Annotation] = []
        self.version: int | None = None

    # ------------------------------------------------------------------
    def tokenize(self) -> list[Token]:
        indent_stack = [0]
        depth = 0                      # (), [] nesting depth
        logical_open = False           # are we inside a logical line?
        lines = self.src.split("\n")
        for lineno, raw in enumerate(lines, start=1):
            m = _ANNOT_RE.match(raw.strip())
            vm = re.match(r"//\s+@version\s*=\s*(\d+)", raw.strip())
            if vm and self.version is None:
                self.version = int(vm.group(1))
                self.annotations.append(Annotation("version", vm.group(1), lineno))
                continue
            if m and raw.lstrip().startswith("//@"):
                name, value = m.group(1), m.group(2).strip()
                self.annotations.append(Annotation(name, value, lineno))
                if name == "version":
                    try:
                        self.version = int(value)
                    except ValueError:
                        raise LexError(f"bad //@version value {value!r}", lineno, 1)
                continue
            # measure indentation
            col = 0
            width = 0
            while col < len(raw) and raw[col] in " \t\xa0":
                width += 4 if raw[col] == "\t" else 1
                col += 1
            body = raw[col:]
            if body == "" or body.startswith("//"):
                continue  # blank / comment-only line
            line_tokens = self._scan(raw, col, lineno)
            if not line_tokens:
                continue
            is_cont = logical_open and (
                depth > 0
                or width % 4 != 0
                or self._prev_wants_more()
            )
            if not is_cont:
                if logical_open:
                    self._emit("NEWLINE", None, lineno - 1, 0)
                if width % 4 != 0:
                    raise LexError("indentation must be a multiple of 4 spaces", lineno, 1)
                level = width // 4
                if level > indent_stack[-1]:
                    if level != indent_stack[-1] + 1:
                        raise LexError("unexpected indentation", lineno, 1)
                    indent_stack.append(level)
                    self._emit("INDENT", level, lineno, 1)
                else:
                    while level < indent_stack[-1]:
                        indent_stack.pop()
                        self._emit("DEDENT", indent_stack[-1], lineno, 1)
                    if level != indent_stack[-1]:
                        raise LexError("inconsistent dedent", lineno, 1)
            for t in line_tokens:
                if t.type == "OP" and t.value in ("(", "["):
                    depth += 1
                elif t.type == "OP" and t.value in (")", "]"):
                    depth -= 1
                    if depth < 0:
                        raise LexError(f"unbalanced {t.value!r}", t.line, t.col)
                self.tokens.append(t)
            logical_open = True
        if depth != 0:
            raise LexError("unclosed bracket at end of file", len(lines), 1)
        if logical_open:
            self._emit("NEWLINE", None, len(lines), 0)
        while len(indent_stack) > 1:
            indent_stack.pop()
            self._emit("DEDENT", indent_stack[-1], len(lines), 0)
        self._emit("EOF", None, len(lines) + 1, 0)
        return self.tokens

    # ------------------------------------------------------------------
    def _emit(self, type_, value, line, col):
        self.tokens.append(Token(type_, value, line, col))

    def _prev_wants_more(self) -> bool:
        if not self.tokens:
            return False
        t = self.tokens[-1]
        return (t.type in ("OP", "KEYWORD")) and t.value in CONTINUATION_TAIL

    def _scan(self, s: str, i: int, lineno: int) -> list[Token]:
        out: list[Token] = []
        n = len(s)
        while i < n:
            c = s[i]
            if c in " \t\xa0":
                i += 1
                continue
            if s.startswith("//", i):
                break
            col = i + 1
            if c == '"' or c == "'":
                q = c
                j = i + 1
                buf = []
                while j < n and s[j] != q:
                    if s[j] == "\\" and j + 1 < n:
                        e = s[j + 1]
                        buf.append({"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'"}.get(e, "\\" + e))
                        j += 2
                        continue
                    buf.append(s[j])
                    j += 1
                if j >= n:
                    raise LexError("unterminated string", lineno, col)
                out.append(Token("STRING", "".join(buf), lineno, col))
                i = j + 1
                continue
            if c == "#":
                m = _COLOR_RE.match(s, i)
                if not m:
                    raise LexError("bad color literal", lineno, col)
                out.append(Token("COLOR", m.group(0).upper(), lineno, col))
                i = m.end()
                continue
            if c.isdigit() or (c == "." and i + 1 < n and s[i + 1].isdigit()):
                m = _NUM_RE.match(s, i)
                txt = m.group(0)
                if "." in txt or "e" in txt or "E" in txt:
                    out.append(Token("FLOAT", float(txt), lineno, col))
                else:
                    out.append(Token("INT", int(txt), lineno, col))
                i = m.end()
                continue
            if c.isalpha() or c == "_":
                m = _ID_RE.match(s, i)
                w = m.group(0)
                kw = w in KEYWORDS and not (w == "switch" and self.version is not None and self.version < 5) \
                    and not (w in ("var", "varip") and self.version is not None and self.version < 3)
                out.append(Token("KEYWORD" if kw else "NAME", w, lineno, col))
                i = m.end()
                continue
            for op in OPERATORS:
                if s.startswith(op, i):
                    out.append(Token("OP", op, lineno, col))
                    i += len(op)
                    break
            else:
                raise LexError(f"unexpected character {c!r}", lineno, col)
        return out


def tokenize(source: str) -> list[Token]:
    return Lexer(source).tokenize()

"""Recursive-descent + Pratt parser for Pine Script v5/v6 (own grammar).

Grammar sketch (EBNF, informal):

  script      := stmt* EOF
  stmt        := funcdef | structure | simple (',' simple)* NEWLINE
  funcdef     := ['export'|'method'] NAME '(' params? ')' '=>' (expr NEWLINE | NEWLINE block)
  structure   := if | for | forin | while | switch           (also usable as RHS)
  simple      := 'break' | 'continue'
               | ['var'|'varip'] [type] NAME '=' rhs
               | '[' NAME (',' NAME)* ']' '=' rhs
               | target (':='|'+='|'-='|'*='|'/='|'%=') rhs
               | expr
  rhs         := structure | expr
  block       := INDENT stmt+ DEDENT
  expr        := ternary  (Pratt, precedence from the Pine manual:
                 ?: < or < and < ==,!= < <,>,<=,>= < +,- < *,/,% < unary < [] () .)
"""
from __future__ import annotations

from . import ast as A
from .errors import ParseError, UnsupportedError
from .lexer import Lexer, Token

TYPE_NAMES = {
    "int", "float", "bool", "string", "color", "line", "label", "box", "table",
    "linefill", "polyline", "array", "matrix", "map", "chart",
}
QUALIFIERS = {"const", "simple", "series", "input"}
ASSIGN_OPS = {":=", "+=", "-=", "*=", "/=", "%="}

BINARY_PREC = {
    "or": 2, "and": 3,
    "==": 4, "!=": 4,
    "<": 5, ">": 5, "<=": 5, ">=": 5,
    "+": 6, "-": 6,
    "*": 7, "/": 7, "%": 7,
}
UNARY_PREC = 8


class Parser:
    def __init__(self, tokens: list[Token]):
        self.toks = tokens
        self.pos = 0
        self.last_was_block = False

    # ---------------------------------------------------------- helpers
    @property
    def tok(self) -> Token:
        return self.toks[self.pos]

    def peek(self, k=1) -> Token:
        return self.toks[min(self.pos + k, len(self.toks) - 1)]

    def at(self, type_, value=None, k=0) -> bool:
        t = self.peek(k) if k else self.tok
        return t.type == type_ and (value is None or t.value == value)

    def at_op(self, value, k=0):
        return self.at("OP", value, k)

    def at_kw(self, value, k=0):
        return self.at("KEYWORD", value, k)

    def advance(self) -> Token:
        t = self.tok
        self.pos += 1
        return t

    def expect(self, type_, value=None) -> Token:
        if not self.at(type_, value):
            want = value if value is not None else type_
            got = self.tok.value if self.tok.value is not None else self.tok.type
            raise ParseError(f"expected {want!r}, got {got!r}", self.tok.line, self.tok.col)
        return self.advance()

    def error(self, msg):
        raise ParseError(msg, self.tok.line, self.tok.col)

    # ---------------------------------------------------------- top level
    def parse_script(self) -> A.Script:
        body = []
        while not self.at("EOF"):
            if self.at("NEWLINE"):
                self.advance()
                continue
            body.extend(self.parse_stmt())
        return A.Script(body=body)

    def parse_block(self) -> list[A.Stmt]:
        self.expect("INDENT")
        body = []
        while not self.at("DEDENT"):
            if self.at("EOF"):
                self.error("unexpected end of file in block")
            if self.at("NEWLINE"):
                self.advance()
                continue
            body.extend(self.parse_stmt())
        self.advance()
        self.last_was_block = True
        return body

    def parse_body_after_arrow(self) -> list[A.Stmt]:
        """After '=>': either an inline expression or an indented block."""
        if self.at("NEWLINE"):
            self.advance()
            return self.parse_block()
        self.last_was_block = False
        stmts = [self.parse_simple()]
        while self.at_op(","):
            self.advance()
            if self.at("NEWLINE"):        # trailing comma
                break
            stmts.append(self.parse_simple())
        if not self.last_was_block:
            self.expect("NEWLINE")
        return stmts

    # ---------------------------------------------------------- statements
    def parse_stmt(self) -> list[A.Stmt]:
        t = self.tok
        line = t.line
        if self._soft("import") and self.at("NAME", k=1) and self._import_ahead():
            return [self.parse_import()]
        if self._soft("export") and self.at("NAME", k=1) and not self.at_op("=", 1):
            self.advance()
            return self.parse_stmt()
        if self._soft("type") and self.at("NAME", k=1) and self.at("NEWLINE", k=2):
            return [self.parse_typedef()]
        if self._soft("enum") and self.at("NAME", k=1) and self.at("NEWLINE", k=2):
            return [self.parse_enumdef()]
        if (self._soft("method") and self.at("NAME", k=1) and self.at_op("(", 2)) or self._looks_like_funcdef(self.pos):
            fd = self.parse_funcdef()
            fd.line = line
            return [fd]
        self.last_was_block = False
        stmts = [self.parse_simple()]
        while self.at_op(",") and not self.last_was_block:
            self.advance()
            if self.at("NEWLINE"):        # trailing comma
                break
            stmts.append(self.parse_simple())
        if not self.last_was_block:
            if not self.at("NEWLINE"):
                got = self.tok.value if self.tok.value is not None else self.tok.type
                self.error(f"expected end of line, got {got!r}")
            self.advance()
        return stmts

    def parse_import(self) -> A.Import:
        """import <user>/<library>/<version> [as <alias>]"""
        t = self.advance()
        user = self._import_part()
        self.expect("OP", "/")
        name = self._import_part()
        self.expect("OP", "/")
        ver = self.expect("INT").value
        alias = None
        if self._soft("as"):
            self.advance()
            alias = self.expect("NAME").value
        self.expect("NEWLINE")
        return A.Import(user, name, int(ver), alias, line=t.line)

    def _import_ahead(self) -> bool:
        """`import user/lib/N`: user and library names may contain '-' (e.g. Trading-IQ)."""
        k = 2
        while self.at_op("-", k) and (self.at("NAME", k=k + 1) or self.at("INT", k=k + 1)):
            k += 2
        return self.at_op("/", k)

    def _import_part(self) -> str:
        v = self.expect("NAME").value
        while self.at_op("-") and (self.at("NAME", k=1) or self.at("INT", k=1)):
            self.advance()
            v += "-" + str(self.advance().value)
        return v

    def _soft(self, word, k=0) -> bool:
        return self.at("NAME", word, k)

    def parse_typedef(self) -> A.TypeDef:
        t = self.advance()
        name = self.expect("NAME").value
        self.expect("NEWLINE")
        self.expect("INDENT")
        fields = []
        while not self.at("DEDENT"):
            if self.at("NEWLINE"):
                self.advance()
                continue
            fl = self.tok.line
            if self.at_kw("varip") or self.at_kw("var"):
                self.advance()
            ftype = self._try_type(require_name_after=True)
            fname = self.expect("NAME").value
            default = None
            if self.at_op("="):
                self.advance()
                default = self.parse_expr()
            fields.append(A.Field(fname, ftype, default, line=fl))
            self.expect("NEWLINE")
        self.advance()
        self.last_was_block = True
        return A.TypeDef(name, fields, line=t.line)

    def parse_enumdef(self) -> A.EnumDef:
        t = self.advance()
        name = self.expect("NAME").value
        self.expect("NEWLINE")
        self.expect("INDENT")
        members = []
        while not self.at("DEDENT"):
            if self.at("NEWLINE"):
                self.advance()
                continue
            mname = self.expect("NAME").value
            title = None
            if self.at_op("="):
                self.advance()
                title = self.expect("STRING").value
            members.append((mname, title))
            self.expect("NEWLINE")
        self.advance()
        self.last_was_block = True
        return A.EnumDef(name, members, line=t.line)

    def _looks_like_funcdef(self, p) -> bool:
        if self.toks[p].type != "NAME" or not (self.toks[p + 1].type == "OP" and self.toks[p + 1].value == "("):
            return False
        depth = 0
        i = p + 1
        while i < len(self.toks):
            t = self.toks[i]
            if t.type == "OP" and t.value in ("(", "["):
                depth += 1
            elif t.type == "OP" and t.value in (")", "]"):
                depth -= 1
                if depth == 0:
                    nt = self.toks[i + 1]
                    return nt.type == "OP" and nt.value == "=>"
            elif t.type in ("NEWLINE", "EOF"):
                return False
            i += 1
        return False

    def parse_funcdef(self) -> A.FuncDef:
        exported = is_method = False
        if self._soft("export"):
            self.advance()
            exported = True
        if self._soft("method") and self.at("NAME", k=1) and self.at_op("(", 2):
            self.advance()
            is_method = True
        name = self.expect("NAME").value
        self.expect("OP", "(")
        params = []
        while not self.at_op(")"):
            pl = self.tok.line
            ptype = self._try_type(require_name_after=True)
            pname = self.expect("NAME").value
            default = None
            if self.at_op("="):
                self.advance()
                default = self.parse_expr()
            params.append(A.Param(pname, default, ptype, line=pl))
            if not self.at_op(")"):
                self.expect("OP", ",")
        self.expect("OP", ")")
        self.expect("OP", "=>")
        body = self.parse_body_after_arrow()
        self.last_was_block = True
        return A.FuncDef(name, params, body, is_method, exported)

    def parse_simple(self) -> A.Stmt:
        t = self.tok
        line = t.line
        if self.at_kw("break"):
            self.advance()
            return A.Break(line=line)
        if self.at_kw("continue"):
            self.advance()
            return A.Continue(line=line)
        if self.at_kw("if") or self.at_kw("for") or self.at_kw("while") or self.at_kw("switch"):
            e = self.parse_structure()
            return A.ExprStmt(e, line=line)
        # declarations
        mode = None
        if (self.at_kw("var") or self.at_kw("varip")) and (self.at_op("=", 1) or self.at_op(":=", 1)):
            # `var` used as a plain variable name (pre-v4 scripts)
            self.tok.type = "NAME"
        if self.at_kw("var") or self.at_kw("varip"):
            mode = self.advance().value
        save = self.pos
        typ = self._try_type(require_name_after=True)
        if typ is not None or mode is not None:
            if self.at("NAME") and self.at_op("=", 1):
                name = self.advance().value
                self.advance()
                val = self.parse_rhs()
                return A.VarDecl(name, val, mode, typ, line=line)
            if mode is not None:
                self.error("expected variable declaration after var/varip")
            self.pos = save
        elif self.at("NAME") and self.at_op("=", 1):
            name = self.advance().value
            self.advance()
            val = self.parse_rhs()
            return A.VarDecl(name, val, None, None, line=line)
        # tuple declaration  [a, b] = ...
        if self.at_op("["):
            names = self._try_tuple_lhs()
            if names is not None:
                val = self.parse_rhs()
                return A.TupleDecl(names, val, line=line)
        expr = self.parse_expr()
        if self.at("OP") and self.tok.value in ASSIGN_OPS:
            op = self.advance().value
            if not isinstance(expr, (A.Name, A.Attr, A.TupleExpr)):
                self.error("invalid assignment target")
            val = self.parse_rhs()
            return A.Assign(expr, op, val, line=line)
        return A.ExprStmt(expr, line=line)

    def _try_tuple_lhs(self):
        save = self.pos
        self.advance()
        names = []
        while True:
            if not self.at("NAME"):
                self.pos = save
                return None
            names.append(self.advance().value)
            if self.at_op(","):
                self.advance()
                continue
            break
        if self.at_op("]") and self.at_op("=", 1):
            self.advance()
            self.advance()
            return names
        self.pos = save
        return None

    def _try_type(self, require_name_after: bool):
        """Try to parse a type reference; restore position and return None on failure.
        When require_name_after, a NAME must follow the type (declaration/param form)."""
        save = self.pos
        qual = None
        if self.at("NAME") and self.tok.value in QUALIFIERS and self.at("NAME", k=1):
            qual = self.advance().value
        tr = self._parse_typeref_core()
        if tr is None or (require_name_after and not self.at("NAME")):
            self.pos = save
            return None
        tr.qualifier = qual
        return tr

    def _parse_typeref_core(self):
        if not self.at("NAME"):
            return None
        save = self.pos
        name = self.advance().value
        while self.at_op(".") and self.at("NAME", k=1):   # chart.point, ns.UDT
            self.advance()
            name += "." + self.advance().value
        args = []
        if self.at_op("<"):
            self.advance()
            while True:
                sub = self._parse_typeref_core()
                if sub is None:
                    self.pos = save
                    return None
                args.append(sub)
                if self.at_op(","):
                    self.advance()
                    continue
                break
            if not self.at_op(">"):
                self.pos = save
                return None
            self.advance()
        is_array = False
        if self.at_op("[") and self.at_op("]", 1):
            self.advance()
            self.advance()
            is_array = True
        return A.TypeRef(name, None, args, is_array)

    def parse_rhs(self) -> A.Expr:
        if self.at_kw("if") or self.at_kw("for") or self.at_kw("while") or self.at_kw("switch"):
            return self.parse_structure()
        self.last_was_block = False
        return self.parse_expr()

    # ---------------------------------------------------------- structures
    def parse_structure(self) -> A.Expr:
        t = self.tok
        if self.at_kw("if"):
            return self.parse_if()
        if self.at_kw("for"):
            self.advance()
            if self.at_op("["):
                self.advance()
                vars_ = [self.expect("NAME").value]
                while self.at_op(","):
                    self.advance()
                    vars_.append(self.expect("NAME").value)
                self.expect("OP", "]")
                self.expect("KEYWORD", "in")
                it = self.parse_expr()
                self.expect("NEWLINE")
                return A.ForInExpr(vars_, it, self.parse_block(), line=t.line)
            var = self.expect("NAME").value
            if self.tok.type == "NAME":      # optional type: `for int i = 0 to n`
                var = self.expect("NAME").value
            if self.at_kw("in"):
                self.advance()
                it = self.parse_expr()
                self.expect("NEWLINE")
                return A.ForInExpr([var], it, self.parse_block(), line=t.line)
            self.expect("OP", "=")
            start = self.parse_expr()
            self.expect("KEYWORD", "to")
            end = self.parse_expr()
            step = None
            if self.at_kw("by"):
                self.advance()
                step = self.parse_expr()
            self.expect("NEWLINE")
            return A.ForExpr(var, start, end, step, self.parse_block(), line=t.line)
        if self.at_kw("while"):
            self.advance()
            cond = self.parse_expr()
            self.expect("NEWLINE")
            return A.WhileExpr(cond, self.parse_block(), line=t.line)
        if self.at_kw("switch"):
            self.advance()
            subject = None
            if not self.at("NEWLINE"):
                subject = self.parse_expr()
            self.expect("NEWLINE")
            self.expect("INDENT")
            cases = []
            while not self.at("DEDENT"):
                if self.at("NEWLINE"):
                    self.advance()
                    continue
                cl = self.tok.line
                cond = None
                if not self.at_op("=>"):
                    cond = self.parse_expr()
                self.expect("OP", "=>")
                body = self.parse_body_after_arrow()
                cases.append(A.SwitchCase(cond, body, line=cl))
            self.advance()
            self.last_was_block = True
            return A.SwitchExpr(subject, cases, line=t.line)
        self.error("expected structure")

    def parse_if(self) -> A.IfExpr:
        t = self.expect("KEYWORD", "if")
        cond = self.parse_expr()
        self.expect("NEWLINE")
        body = self.parse_block()
        orelse = []
        if self.at_kw("else"):
            self.advance()
            if self.at_kw("if"):
                nested = self.parse_if()
                orelse = [A.ExprStmt(nested, line=nested.line)]
            else:
                self.expect("NEWLINE")
                orelse = self.parse_block()
        self.last_was_block = True
        return A.IfExpr(cond, body, orelse, line=t.line)

    # ---------------------------------------------------------- expressions
    def parse_expr(self, min_prec=0) -> A.Expr:
        left = self.parse_unary()
        while True:
            t = self.tok
            if t.type == "OP" and t.value == "?" and min_prec <= 1:
                self.advance()
                then = self.parse_expr(1)
                self.expect("OP", ":")
                other = self.parse_expr(1)          # right-assoc
                left = A.Ternary(left, then, other, line=t.line)
                continue
            op = t.value if t.type in ("OP", "KEYWORD") else None
            prec = BINARY_PREC.get(op) if op is not None else None
            if prec is None or prec < min_prec or prec <= 1:
                break
            self.advance()
            right = self.parse_expr(prec + 1)
            left = A.BinOp(op, left, right, line=t.line)
        return left

    def parse_unary(self) -> A.Expr:
        t = self.tok
        if (t.type == "OP" and t.value in ("-", "+")) or (t.type == "KEYWORD" and t.value == "not"):
            self.advance()
            operand = self.parse_expr(UNARY_PREC)
            if t.value == "-" and isinstance(operand, A.Num):
                return A.Num(-operand.value, operand.is_int, line=t.line)
            return A.UnaryOp(t.value, operand, line=t.line)
        return self.parse_postfix(self.parse_primary())

    def parse_postfix(self, e: A.Expr) -> A.Expr:
        while True:
            t = self.tok
            if t.type == "OP" and t.value == "(":
                e = self._finish_call(e, [])
            elif t.type == "OP" and t.value == "[":
                self.advance()
                off = self.parse_expr()
                self.expect("OP", "]")
                e = A.History(e, off, line=t.line)
            elif t.type == "OP" and t.value == ".":
                self.advance()
                name = self.expect("NAME").value
                e = A.Attr(e, name, line=t.line)
            elif t.type == "OP" and t.value == "<" and isinstance(e, (A.Name, A.Attr)):
                save = self.pos
                self.advance()
                targs = []
                ok = True
                while True:
                    tr = self._parse_typeref_core()
                    if tr is None:
                        ok = False
                        break
                    targs.append(tr)
                    if self.at_op(","):
                        self.advance()
                        continue
                    break
                if ok and self.at_op(">") and self.at_op("(", 1):
                    self.advance()
                    e = self._finish_call(e, targs)
                else:
                    self.pos = save
                    return e
            else:
                return e

    def _finish_call(self, func, targs) -> A.Call:
        t = self.expect("OP", "(")
        args = []
        while not self.at_op(")"):
            al = self.tok.line
            if self.at("NAME") and self.at_op("=", 1):
                n = self.advance().value
                self.advance()
                args.append(A.Arg(self.parse_expr(), n, line=al))
            else:
                args.append(A.Arg(self.parse_expr(), None, line=al))
            if not self.at_op(")"):
                self.expect("OP", ",")
        self.expect("OP", ")")
        return A.Call(func, args, targs, line=t.line)

    def parse_primary(self) -> A.Expr:
        t = self.tok
        if t.type == "INT":
            self.advance()
            return A.Num(t.value, True, line=t.line)
        if t.type == "FLOAT":
            self.advance()
            return A.Num(t.value, False, line=t.line)
        if t.type == "STRING":
            self.advance()
            return A.Str(t.value, line=t.line)
        if t.type == "COLOR":
            self.advance()
            return A.Color(t.value, line=t.line)
        if t.type == "KEYWORD" and t.value in ("true", "false"):
            self.advance()
            return A.Bool(t.value == "true", line=t.line)
        if t.type == "NAME" or (t.type == "KEYWORD" and t.value in ("var", "varip")):
            self.advance()
            return A.Name(t.value, line=t.line)
        if t.type == "OP" and t.value == "(":
            self.advance()
            e = self.parse_expr()
            self.expect("OP", ")")
            return e
        if t.type == "OP" and t.value == "[":
            self.advance()
            items = []
            while not self.at_op("]"):
                items.append(self.parse_expr())
                if not self.at_op("]"):
                    self.expect("OP", ",")
            self.expect("OP", "]")
            return A.TupleExpr(items, line=t.line)
        got = t.value if t.value is not None else t.type
        self.error(f"unexpected token {got!r}")


def parse(source: str) -> A.Script:
    lx = Lexer(source)
    toks = lx.tokenize()
    script = Parser(toks).parse_script()
    script.version = lx.version
    script.annotations = lx.annotations
    return script

"""Pine Script AST (own design, dataclasses)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Any


@dataclass
class Node:
    line: int = field(default=0, kw_only=True, compare=False, repr=False)


# ---------------------------------------------------------------- types
@dataclass
class TypeRef(Node):
    name: str                         # int float bool string color array matrix map line label box table <UDT>
    qualifier: Optional[str] = None   # const simple series input
    args: list["TypeRef"] = field(default_factory=list)  # generics
    is_array: bool = False            # `float[]` syntax


# ---------------------------------------------------------------- expressions
@dataclass
class Expr(Node):
    pass


@dataclass
class Num(Expr):
    value: Any          # int or float
    is_int: bool


@dataclass
class Str(Expr):
    value: str


@dataclass
class Bool(Expr):
    value: bool


@dataclass
class Color(Expr):
    value: str          # "#RRGGBB" or "#RRGGBBAA"


@dataclass
class Name(Expr):
    id: str


@dataclass
class Attr(Expr):
    obj: Expr
    attr: str


@dataclass
class Arg(Node):
    value: Expr
    name: Optional[str] = None


@dataclass
class Call(Expr):
    func: Expr
    args: list[Arg]
    type_args: list[TypeRef] = field(default_factory=list)


@dataclass
class History(Expr):
    expr: Expr
    offset: Expr


@dataclass
class BinOp(Expr):
    op: str
    left: Expr
    right: Expr


@dataclass
class UnaryOp(Expr):
    op: str             # '-', '+', 'not'
    operand: Expr


@dataclass
class Ternary(Expr):
    cond: Expr
    then: Expr
    other: Expr


@dataclass
class TupleExpr(Expr):
    items: list[Expr]   # `[a, b]` - tuple return or array literal


@dataclass
class IfExpr(Expr):
    """`if` used as an expression (RHS of declaration) or as a statement."""
    cond: Expr
    body: list["Stmt"]
    orelse: list["Stmt"] = field(default_factory=list)  # may contain a nested IfExpr stmt for `else if`


@dataclass
class SwitchCase(Node):
    cond: Optional[Expr]          # None -> default
    body: list["Stmt"]


@dataclass
class SwitchExpr(Expr):
    subject: Optional[Expr]
    cases: list[SwitchCase]


@dataclass
class ForExpr(Expr):
    var: str
    start: Expr
    end: Expr
    step: Optional[Expr]
    body: list["Stmt"]


@dataclass
class ForInExpr(Expr):
    vars: list[str]       # [x] or [i, x]
    iterable: Expr
    body: list["Stmt"]


@dataclass
class WhileExpr(Expr):
    cond: Expr
    body: list["Stmt"]


# ---------------------------------------------------------------- statements
@dataclass
class Stmt(Node):
    pass


@dataclass
class VarDecl(Stmt):
    name: str
    value: Expr
    mode: Optional[str] = None      # None | 'var' | 'varip'
    type: Optional[TypeRef] = None


@dataclass
class TupleDecl(Stmt):
    names: list[str]                # '_' allowed
    value: Expr


@dataclass
class Assign(Stmt):
    target: Expr                    # Name (or Attr for UDT fields)
    op: str                         # ':=', '+=', ...
    value: Expr


@dataclass
class ExprStmt(Stmt):
    expr: Expr


@dataclass
class Break(Stmt):
    pass


@dataclass
class Continue(Stmt):
    pass


@dataclass
class Param(Node):
    name: str
    default: Optional[Expr] = None
    type: Optional[TypeRef] = None


@dataclass
class FuncDef(Stmt):
    name: str
    params: list[Param]
    body: list[Stmt]                # last stmt's value is the return value
    is_method: bool = False
    exported: bool = False


@dataclass
class Field(Node):
    name: str
    type: Optional[TypeRef] = None
    default: Optional[Expr] = None


@dataclass
class TypeDef(Stmt):
    name: str
    fields: list[Field]


@dataclass
class EnumDef(Stmt):
    name: str
    members: list            # [(name, title or None)]


@dataclass
class Import(Stmt):
    user: str
    name: str
    version: int
    alias: Optional[str] = None


@dataclass
class Script(Node):
    body: list[Stmt]
    version: Optional[int] = None
    annotations: list = field(default_factory=list)


def dump(node, indent=0) -> str:
    """Readable AST dump used by `pine2py ast` and tests."""
    pad = "  " * indent
    if isinstance(node, list):
        return "\n".join(dump(n, indent) for n in node)
    if not isinstance(node, Node):
        return pad + repr(node)
    parts = [pad + type(node).__name__]
    for k, v in node.__dict__.items():
        if k == "line":
            continue
        if isinstance(v, (Node, list)) and v and (not isinstance(v, list) or isinstance(v[0], Node)):
            parts.append(f"{pad}  .{k}:")
            parts.append(dump(v, indent + 2))
        else:
            parts.append(f"{pad}  .{k} = {v!r}")
    return "\n".join(parts)

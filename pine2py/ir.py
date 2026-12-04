"""pine2py IR - the stable boundary between the transpiler front-end and any
execution engine (pure-Python reference runtime today, Rust/PyO3 core later).

Design rules
  * Every name is resolved to a *slot* with an explicit storage class:
      local   - plain per-execution value, no history (Python local)
      global  - top-level plain value that user functions read (shared cell)
      persist - var / varip value without history
      series  - value whose history is read with `x[n]` (ring buffer)
  * Every stateful call (ta.*, math.sum, fixnan, user functions) carries a
    `callsite` integer unique inside its enclosing function (or the script
    body).  State is keyed by the *path* of call sites, i.e. a frame tree, so
    `f()` called from two places owns two independent histories, exactly like
    Pine.
  * Value-producing structures (`x = if ...`, `switch`, `for` as expression)
    are already lowered to statements writing a temp slot.
  * Compound assignments are expanded (`a += b` -> `a := a + b`).
  * The whole module is JSON-serialisable (`to_json`, `irVersion` 1) so another
    engine — the Python reference runtime, or a C# host — can load it without
    sharing this process.  The frozen shape is `schemas/ir.v1.json`.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Optional
import json


# ------------------------------------------------------------------ slots
@dataclass
class Slot:
    id: int
    name: str                 # Pine source name
    storage: str              # local | global | persist | series
    mode: Optional[str] = None  # None | var | varip
    owner: str = "<main>"     # function name or <main>
    type: Optional[str] = None


# ------------------------------------------------------------------ expressions
@dataclass
class Expr:
    pass


@dataclass
class Const(Expr):
    value: Any                # int/float/bool/str ; None never used (see Na)
    type: str = "float"


@dataclass
class Na(Expr):
    pass


@dataclass
class Load(Expr):
    slot: int


@dataclass
class LoadHist(Expr):
    slot: int                 # must be a 'series' slot
    offset: Expr


@dataclass
class Builtin(Expr):
    name: str                 # dotted builtin variable/constant, e.g. close, strategy.long, ta.tr


@dataclass
class BuiltinHist(Expr):
    name: str                 # open/high/low/close/volume/time/hl2/... with history
    offset: Expr


@dataclass
class ExprHist(Expr):
    """History of an arbitrary expression: value recorded into `slot` every
    time the expression is evaluated, then indexed."""
    slot: int
    expr: Expr
    offset: Expr


@dataclass
class Call(Expr):
    kind: str                 # builtin | ta | user | strategy | input | visual | method
    name: str                 # dotted Pine name (builtins) or user function name
    args: list = field(default_factory=list)
    kwargs: dict = field(default_factory=dict)
    callsite: Optional[int] = None
    meta: dict = field(default_factory=dict)  # e.g. input index / var name


@dataclass
class GetField(Expr):
    obj: Expr
    field: str


@dataclass
class New(Expr):
    type: str
    args: list = field(default_factory=list)
    kwargs: dict = field(default_factory=dict)


@dataclass
class BinOp(Expr):
    op: str                   # + - * / % == != < > <= >= and or
    left: Expr
    right: Expr


@dataclass
class Unary(Expr):
    op: str                   # neg | pos | not
    operand: Expr


@dataclass
class Cond(Expr):
    cond: Expr
    then: Expr
    other: Expr


@dataclass
class Tuple(Expr):
    items: list


# ------------------------------------------------------------------ statements
@dataclass
class Stmt:
    pass


@dataclass
class Declare(Stmt):
    slot: int
    value: Expr               # for var/varip: initial value evaluated once


@dataclass
class Assign(Stmt):
    slot: int
    value: Expr


@dataclass
class TupleAssign(Stmt):
    slots: list               # slot ids or None for `_`
    value: Expr
    declare: bool = True


@dataclass
class SetField(Stmt):
    obj: Expr
    field: str
    value: Expr


@dataclass
class ExprStmt(Stmt):
    expr: Expr


@dataclass
class If(Stmt):
    cond: Expr
    body: list
    orelse: list = field(default_factory=list)


@dataclass
class ForRange(Stmt):
    slot: int
    start: Expr
    end: Expr
    step: Optional[Expr]
    body: list


@dataclass
class ForIn(Stmt):
    index_slot: Optional[int]
    item_slot: int
    iterable: Expr
    body: list


@dataclass
class While(Stmt):
    cond: Expr
    body: list


@dataclass
class Break(Stmt):
    pass


@dataclass
class Continue(Stmt):
    pass


@dataclass
class Return(Stmt):
    value: Optional[Expr]


# ------------------------------------------------------------------ containers
@dataclass
class Function:
    name: str
    params: list              # slot ids
    defaults: list            # Expr | None per param
    body: list
    stateful: bool            # needs its own frame per call site


@dataclass
class Module:
    version: Optional[int]
    declaration: dict         # {"kind": "strategy"|"indicator", "args": {...}}
    slots: list               # [Slot]
    functions: list           # [Function]
    body: list                # [Stmt]
    inputs: list = field(default_factory=list)   # [{"index","var","title","kind","default"}]
    globals_callsites: list = field(default_factory=list)  # callsite ids used in body
    types: list = field(default_factory=list)     # [{"name", "fields": [[name, type, default Expr|None]]}]
    warnings: list = field(default_factory=list)
    builtin_hist: list = field(default_factory=list)  # strategy.* variables referenced with [n]

    def slot(self, sid: int) -> Slot:
        return self.slots[sid]

    def to_dict(self) -> dict:
        def conv(o):
            if isinstance(o, (Expr, Stmt, Function, Slot)):
                d = {"node": type(o).__name__}
                for k, v in o.__dict__.items():
                    d[k] = conv(v)
                return d
            if isinstance(o, list):
                return [conv(x) for x in o]
            if isinstance(o, dict):
                return {k: conv(v) for k, v in o.items()}
            if isinstance(o, float) and o != o:
                return "NaN"
            return o
        return {
            "format": "pine2py-ir",
            # irVersion is the frozen contract (schemas/ir.v1.json). format_version is the
            # historical name of the same number; both stay 1 for this schema.
            "irVersion": 1,
            "format_version": 1,
            "version": self.version,
            "declaration": conv(self.declaration),
            "inputs": conv(self.inputs),
            "types": conv(self.types),
            "slots": conv(self.slots),
            "functions": conv(self.functions),
            "body": conv(self.body),
            "builtin_hist": conv(list(self.builtin_hist)),
            "warnings": conv(list(self.warnings)),
        }

    def to_json(self, indent=1) -> str:
        return json.dumps(self.to_dict(), indent=indent)

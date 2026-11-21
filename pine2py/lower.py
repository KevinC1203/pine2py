"""Semantic analysis + lowering: AST -> IR.

Responsibilities
  * scopes (global, function, nested blocks) and name resolution
  * var / varip, declared types (basic), tuple declarations / returns
  * detection of history usage (`x[n]`) -> storage class `series`
  * call-site ids for every stateful built-in and every user function call
  * extraction of the `strategy()/indicator()` declaration (must be constant)
  * lowering of value-producing `if/switch/for/while` to statements
  * user-defined types, enums, methods, overloads (by arity / first-arg type)
  * request.security(): the expression becomes a separate stateful function
    evaluated on the higher-timeframe context
  * legacy (v1-v4) names mapped to v5/v6 equivalents
"""
from __future__ import annotations

from . import ast as A
from . import ir as I
from .builtins import (BAR_SERIES, DECLARATIONS, UNSUPPORTED_HINT, classify_call,
                       classify_ref, const_value, LEGACY_FUNCS, LEGACY_VARS, LEGACY_CONSTS,
                       LEGACY_NS, PURE_FUNCS, VISUAL_FUNCS)
from .errors import SemanticError, UnsupportedError

_OBJ_BUILTIN_VARS = {"label.all", "line.all", "box.all", "table.all", "linefill.all", "polyline.all"}

COMPARE_OPS = {"==", "!=", "<", ">", "<=", ">="}
BOOL_FUNCS = {"na", "ta.crossover", "ta.crossunder", "ta.cross", "ta.rising", "ta.falling",
              "bool", "str.contains", "str.startswith", "str.endswith", "array.includes",
              "map.contains", "input.bool"}
STRUCTS = (A.IfExpr, A.SwitchExpr, A.ForExpr, A.ForInExpr, A.WhileExpr)
VISUAL_TYPES = {"label", "line", "box", "table", "linefill", "polyline", "chart.point"}
INPUT_TYPE_KIND = {"input.integer": "int", "input.int": "int", "input.float": "float",
                   "input.bool": "bool", "input.string": "string", "input.source": "source",
                   "input.resolution": "timeframe", "input.timeframe": "timeframe",
                   "input.session": "session", "input.symbol": "symbol", "input.color": "color",
                   "input.time": "time", "input.price": "price"}


class Scope:
    def __init__(self, parent, owner):
        self.parent = parent
        self.owner = owner
        self.names: dict[str, int] = {}

    def lookup(self, name):
        s = self
        while s is not None:
            if name in s.names:
                return s.names[name]
            s = s.parent
        return None


class FuncInfo:
    def __init__(self, name, base=None, nparams=0, required=0, self_type=None, is_method=False):
        self.name = name
        self.base = base or name
        self.nparams = nparams
        self.required = required
        self.self_type = self_type
        self.is_method = is_method
        self.param_names = []
        self.callsite_counter = 0
        self.has_stateful_calls = False
        self.ir: I.Function | None = None


def _assigned_names(stmts) -> set:
    out = set()

    def visit(o):
        if isinstance(o, A.Assign) and isinstance(o.target, A.Name):
            out.add(o.target.id)
        if isinstance(o, A.Node):
            for v in o.__dict__.values():
                visit(v)
        elif isinstance(o, list):
            for v in o:
                visit(v)
    visit(stmts)
    return out


def _refs_name(e, name) -> bool:
    found = False

    def visit(o):
        nonlocal found
        if found:
            return
        if isinstance(o, A.Name) and o.id == name:
            found = True
            return
        if isinstance(o, A.Node):
            for v in o.__dict__.values():
                visit(v)
        elif isinstance(o, list):
            for v in o:
                visit(v)
    visit(e)
    return found


class Lowerer:
    def __init__(self, version=None):
        self.version = version
        self.slots: list[I.Slot] = []
        self.flags: list[dict] = []
        self.functions: dict[str, FuncInfo] = {}
        self.overloads: dict[str, list[str]] = {}
        self.main = FuncInfo("<main>")
        self.cur = self.main
        self.global_scope = Scope(None, "<main>")
        self.scope = self.global_scope
        self.declaration = None
        self.inputs = []
        self.decl_name_stack: list[str] = []
        self.types: dict[str, list] = {}
        self.enums: dict[str, list] = {}
        self.decl_ast: dict[int, A.Expr] = {}
        self.decl_scope: dict[int, Scope] = {}
        self.macros: dict[str, A.FuncDef] = {}
        self.hoist: list = []
        self.macro_depth = 0
        self.reassigned: set = set()
        self.security_depth = 0
        self.sec_counter = 0
        self.builtin_hist: set = set()
        self.inline_stack: list[int] = []
        self.warnings: list[str] = []
        self.decl_ir: dict[int, I.Expr] = {}

    @property
    def legacy(self):
        return self.version is not None and self.version <= 4

    def warn(self, msg):
        if msg not in self.warnings:
            self.warnings.append(msg)

    # ------------------------------------------------------------ slots
    def new_slot(self, name, mode=None, typ=None, temp=False) -> int:
        sid = len(self.slots)
        self.slots.append(I.Slot(sid, name, None, mode, self.cur.name, typ))
        self.flags.append({"hist": False, "captured": False, "temp": temp})
        return sid

    def declare(self, name, mode=None, typ=None, line=0) -> int:
        if name in self.scope.names and name != "_":
            raise SemanticError(f"'{name}' is already declared in this scope", line)
        sid = self.new_slot(name, mode, typ)
        self.scope.names[name] = sid
        return sid

    def resolve(self, name):
        sid = self.scope.lookup(name)
        if sid is not None:
            slot = self.slots[sid]
            if slot.owner == "<main>" and self.cur is not self.main:
                self.flags[sid]["captured"] = True
        return sid

    def next_callsite(self) -> int:
        self.cur.callsite_counter += 1
        return self.cur.callsite_counter

    def push_scope(self):
        self.scope = Scope(self.scope, self.cur.name)

    def pop_scope(self):
        self.scope = self.scope.parent

    # ------------------------------------------------------------ entry
    def lower_script(self, script: A.Script) -> I.Module:
        self.reassigned = _assigned_names(script.body)
        # v1-v3 scripts may reference (the history of) a top-level variable declared further down
        self.forward_names = {s.name for s in script.body if isinstance(s, A.VarDecl)} \
            if self.version is not None and self.version <= 3 else set()
        self.forward_slots: set[int] = set()
        self.forward_all: list[int] = []
        body = self.lower_stmts(script.body, top=True)
        # forward-referenced slots start every bar as na (so `x[1]` read before the declaration
        # sees the previous bar's value)
        body = [I.Declare(sid, I.Na()) for sid in self.forward_all] + body
        for sid, slot in enumerate(self.slots):
            f = self.flags[sid]
            if f["hist"]:
                slot.storage = "series"
            elif slot.mode in ("var", "varip"):
                slot.storage = "persist"
            elif f["captured"]:
                slot.storage = "global"
            else:
                slot.storage = "local"
        for fi in self.functions.values():
            fi.ir.stateful = fi.has_stateful_calls or fi.name.startswith("__sec") or any(
                s.owner == fi.name and s.storage in ("series", "persist") for s in self.slots)
        changed = True
        while changed:
            changed = False
            for fi in self.functions.values():
                if not fi.ir.stateful and self._calls_stateful(fi.ir.body):
                    fi.ir.stateful = True
                    changed = True
        decl = self.declaration or {"kind": "indicator", "args": {}}
        types = [{"name": n, "fields": f} for n, f in self.types.items()]
        return I.Module(version=None, declaration=decl, slots=self.slots,
                        functions=[f.ir for f in self.functions.values()], body=body,
                        inputs=self.inputs, types=types, warnings=self.warnings,
                        builtin_hist=sorted(self.builtin_hist))

    def _calls_stateful(self, stmts) -> bool:
        found = False

        def visit(o):
            nonlocal found
            if found:
                return
            if isinstance(o, I.Call) and o.kind == "user" and self.functions[o.name].ir.stateful:
                found = True
                return
            if isinstance(o, (I.Expr, I.Stmt)):
                for v in o.__dict__.values():
                    visit(v)
            elif isinstance(o, list):
                for v in o:
                    visit(v)
            elif isinstance(o, dict):
                for v in o.values():
                    visit(v)
        visit(stmts)
        return found

    # ------------------------------------------------------------ statements
    def lower_stmts(self, stmts, top=False) -> list:
        out = []
        for s in stmts:
            saved, self.hoist = self.hoist, []
            try:
                r = self.lower_stmt(s, top)
                out.extend(self.hoist)
                out.extend(r)
            finally:
                self.hoist = saved
        return out

    def _hoisted(self, fn):
        saved, self.hoist = self.hoist, []
        try:
            r = fn()
            return self.hoist, r
        finally:
            self.hoist = saved

    @staticmethod
    def _dotted_static(e):
        if isinstance(e, A.Name):
            return e.id
        if isinstance(e, A.Attr):
            b = Lowerer._dotted_static(e.obj) if isinstance(e.obj, (A.Name, A.Attr)) else None
            return None if b is None else b + "." + e.attr
        return None

    @staticmethod
    def _has_security(node):
        found = []

        def visit(o):
            if found:
                return
            if isinstance(o, A.Call) and isinstance(o.func, (A.Name, A.Attr)):
                fn = Lowerer._dotted_static(o.func)
                if fn in ("request.security", "security"):
                    found.append(o)
                    return
            if isinstance(o, (list, tuple)):
                for v in o:
                    visit(v)
            elif isinstance(o, A.Node):
                for v in vars(o).values():
                    visit(v)
        visit(node.body)
        return bool(found)

    def inline_macro(self, f: A.FuncDef, e: A.Call) -> I.Expr:
        """Functions containing request.security() are expanded at each call site, so the
        security expression can be re-evaluated from the caller's argument expressions."""
        if self.macro_depth > 8:
            raise UnsupportedError(f"recursive expansion of '{f.name}'", e.line)
        pos = [a.value for a in e.args if a.name is None]
        kws = {a.name: a.value for a in e.args if a.name is not None}
        caller_scope = self.scope
        bound = []
        for i, p in enumerate(f.params):
            a = pos[i] if i < len(pos) else kws.get(p.name, p.default)
            if a is None:
                raise SemanticError(f"missing argument '{p.name}' in call to '{f.name}'", e.line)
            bound.append((p, a, self.lower_expr(a)))
        stmts = []
        self.macro_depth += 1
        self.push_scope()
        try:
            for p, a, val in bound:
                sid = self.declare(p.name, None, self._typename(p.type) if p.type else infer_type(val, self), p.line)
                stmts.append(I.Declare(sid, val))
                self.decl_ast[sid] = a
                self.decl_scope[sid] = caller_scope
            t = self.new_slot("__m", temp=True)
            stmts.append(I.Declare(t, I.Na()))
            stmts += self.lower_stmts_with_sink(f.body, t)
        finally:
            self.pop_scope()
            self.macro_depth -= 1
        self.hoist.extend(stmts)
        return I.Load(t)

    def lower_stmt(self, s, top=False) -> list:
        if isinstance(s, A.FuncDef):
            if not top:
                raise SemanticError("functions can only be declared at the top level", s.line)
            if not s.is_method and self._has_security(s):
                self.macros[s.name] = s
                return []
            self.lower_funcdef(s)
            return []
        if isinstance(s, A.TypeDef):
            self.types[s.name] = []   # register first (self-referencing fields)
            self.types[s.name] = [[f.name, f.type.name if f.type else None,
                                   self.lower_expr(f.default) if f.default is not None else None]
                                  for f in s.fields]
            return []
        if isinstance(s, A.EnumDef):
            self.enums[s.name] = s.members
            return []
        if isinstance(s, A.VarDecl):
            pre = []
            sid = None
            fwd = self.scope.lookup(s.name)
            if fwd is not None and fwd in getattr(self, "forward_slots", ()):
                sid = fwd
                self.forward_slots.discard(fwd)
            elif self.scope.lookup(s.name) is None and _refs_name(s.value, s.name):
                # Pine v1-v3 allowed a declaration to reference its own history: x = nz(x[1]) + 1
                sid = self.declare(s.name, s.mode, s.type.name if s.type else None, s.line)
            self.decl_name_stack.append(s.name)
            try:
                if isinstance(s.value, STRUCTS):
                    pre, val = self.lower_value_struct(s.value)
                else:
                    val = self.lower_expr(s.value)
            finally:
                self.decl_name_stack.pop()
            typ = self._typename(s.type) if s.type else infer_type(val, self)
            if sid is None:
                sid = self.declare(s.name, s.mode, typ, s.line)
            elif self.slots[sid].type is None:
                self.slots[sid].type = typ
            if self.cur is self.main and s.name not in self.reassigned and not isinstance(s.value, STRUCTS):
                self.decl_ast[sid] = s.value
                self.decl_scope[sid] = self.scope
            self.decl_ir[sid] = val
            return pre + [I.Declare(sid, val)]
        if isinstance(s, A.TupleDecl):
            if isinstance(s.value, STRUCTS):
                pre, val = self.lower_value_struct(s.value)
            else:
                pre, val = [], self.lower_expr(s.value)
            sids = [None if n == "_" else self.declare(n, line=s.line) for n in s.names]
            return pre + [I.TupleAssign(sids, val, True)]
        if isinstance(s, A.Assign):
            return self.lower_assign(s)
        if isinstance(s, A.ExprStmt):
            e = s.expr
            if isinstance(e, A.IfExpr):
                return [self.lower_if_stmt(e)]
            if isinstance(e, A.SwitchExpr):
                return self.lower_switch(e, None)
            if isinstance(e, A.ForExpr):
                return [self.lower_for(e, None)]
            if isinstance(e, A.ForInExpr):
                return [self.lower_forin(e, None)]
            if isinstance(e, A.WhileExpr):
                return [self.lower_while(e, None)]
            if isinstance(e, A.Call):
                name = self.dotted(e.func)
                if name in ("study",) or (name in DECLARATIONS and self.scope.lookup(name) is None):
                    if not top:
                        raise SemanticError(f"{name}() must be at the top level", s.line)
                    self.lower_declaration(name, e)
                    return []
            return [I.ExprStmt(self.lower_expr(e))]
        if isinstance(s, A.Break):
            return [I.Break()]
        if isinstance(s, A.Continue):
            return [I.Continue()]
        raise SemanticError(f"unsupported statement {type(s).__name__}", s.line)

    def _typename(self, t: A.TypeRef):
        if t.is_array or t.name == "array":
            return "array"
        if t.name == "matrix" or str(t.name).startswith("matrix<"):
            return "matrix"
        return t.name

    def lower_assign(self, s: A.Assign) -> list:
        if isinstance(s.target, A.TupleExpr):
            sids = []
            for it in s.target.items:
                if not isinstance(it, A.Name):
                    raise SemanticError("invalid tuple assignment target", s.line)
                sids.append(None if it.id == "_" else self._assign_target(it.id, s.line))
            if isinstance(s.value, STRUCTS):
                pre, val = self.lower_value_struct(s.value)
            else:
                pre, val = [], self.lower_expr(s.value)
            return pre + [I.TupleAssign(sids, val, False)]
        pre = []
        if isinstance(s.value, STRUCTS):
            pre, val = self.lower_value_struct(s.value)
        else:
            val = self.lower_expr(s.value)
        if isinstance(s.target, A.Attr):
            obj = self.lower_expr(s.target.obj)
            if s.op != ":=":
                val = self._binop(s.op[0], I.GetField(obj, s.target.attr), val)
            return pre + [I.SetField(obj, s.target.attr, val)]
        sid = self._assign_target(s.target.id, s.line)
        if s.op != ":=":
            val = self._binop(s.op[0], I.Load(sid), val)
        return pre + [I.Assign(sid, val)]

    def _assign_target(self, name, line):
        sid = self.scope.lookup(name)
        if sid is None:
            raise SemanticError(f"cannot assign to undeclared variable '{name}' (use '=' to declare)", line)
        if self.slots[sid].owner == "<main>" and self.cur is not self.main:
            raise SemanticError(f"cannot modify global variable '{name}' inside a function", line)
        return sid

    def lower_declaration(self, name, call: A.Call):
        if name == "library":
            raise UnsupportedError("libraries are not supported", call.line)
        args = {}
        pos_names = ["title", "shorttitle", "overlay"]
        for i, a in enumerate(call.args):
            key = a.name or (pos_names[i] if i < len(pos_names) else f"arg{i}")
            try:
                args[key] = self.const_eval(a.value)
            except SemanticError:
                args[key] = None
                self.warn(f"declaration argument '{key}' is not a constant (ignored)")
        self.declaration = {"kind": "indicator" if name == "study" else name, "args": args}

    def const_eval(self, e):
        if isinstance(e, A.Num):
            return e.value
        if isinstance(e, (A.Str, A.Bool, A.Color)):
            return e.value
        if isinstance(e, A.UnaryOp) and e.op == "-":
            return -self.const_eval(e.operand)
        if isinstance(e, (A.Name, A.Attr)):
            n = self.dotted(e)
            if n == "na":
                return None
            if n is not None:
                if classify_ref(n) == "const":
                    return const_value(n)
                if n in LEGACY_CONSTS:
                    return const_value(LEGACY_CONSTS[n])
            if isinstance(e, A.Name):
                sid = self.scope.lookup(e.id)
                if sid is not None and sid in self.decl_ast:
                    return self.const_eval(self.decl_ast[sid])
        if isinstance(e, A.BinOp):
            l, r = self.const_eval(e.left), self.const_eval(e.right)
            return {"+": lambda: l + r, "-": lambda: l - r, "*": lambda: l * r,
                    "/": lambda: l / r}.get(e.op, lambda: None)()
        raise SemanticError("declaration arguments must be constants", e.line)

    # ------------------------------------------------------------ functions
    def lower_funcdef(self, f: A.FuncDef):
        base = f.name
        mangled = base
        k = 1
        while mangled in self.functions:
            k += 1
            mangled = f"{base}__{k}"
        required = sum(1 for p in f.params if p.default is None)
        self_type = None
        if f.is_method and f.params and f.params[0].type is not None:
            self_type = self._typename(f.params[0].type)
        fi = FuncInfo(mangled, base, len(f.params), required, self_type, f.is_method)
        fi.param_names = [p.name for p in f.params]
        fi.param_types = [self._typename(p.type) if p.type else None for p in f.params]
        self.functions[mangled] = fi
        self.overloads.setdefault(base, []).append(mangled)
        prev_cur, prev_scope = self.cur, self.scope
        self.cur = fi
        self.scope = Scope(self.global_scope, mangled)
        try:
            params, defaults = [], []
            for p in f.params:
                params.append(self.declare(p.name, None, self._typename(p.type) if p.type else None, p.line))
                defaults.append(self.lower_expr(p.default) if p.default is not None else None)
            body = self.lower_body_with_return(f.body)
            fi.ir = I.Function(mangled, params, defaults, body, False)
        finally:
            self.cur, self.scope = prev_cur, prev_scope

    def lower_body_with_return(self, stmts) -> list:
        if not stmts:
            return [I.Return(I.Na())]
        last = stmts[-1]
        if isinstance(last, A.ExprStmt) and not isinstance(last.expr, STRUCTS):
            out = self.lower_stmts(stmts[:-1])
            pre, v = self._hoisted(lambda: self.lower_expr(last.expr))
            return out + pre + [I.Return(v)]
        t = self.new_slot("__ret", temp=True)
        out = [I.Declare(t, I.Na())]
        out += self.lower_stmts_with_sink(stmts, t)
        return out + [I.Return(I.Load(t))]

    # ------------------------------------------------------------ value structures
    def lower_value_struct(self, e) -> tuple[list, I.Expr]:
        t = self.new_slot("__v", temp=True)
        pre = [I.Declare(t, I.Na())]
        pre += self.lower_stmts_with_sink([A.ExprStmt(e, line=e.line)], t)
        return pre, I.Load(t)

    def lower_stmts_with_sink(self, stmts, t) -> list:
        if not stmts:
            return []
        out = self.lower_stmts(stmts[:-1])
        last = stmts[-1]
        if isinstance(last, A.ExprStmt):
            e = last.expr
            if isinstance(e, A.IfExpr):
                return out + [self.lower_if_stmt(e, t)]
            if isinstance(e, A.SwitchExpr):
                return out + self.lower_switch(e, t)
            if isinstance(e, A.ForExpr):
                return out + [self.lower_for(e, t)]
            if isinstance(e, A.ForInExpr):
                return out + [self.lower_forin(e, t)]
            if isinstance(e, A.WhileExpr):
                return out + [self.lower_while(e, t)]
            pre, v = self._hoisted(lambda: self.lower_expr(e))
            return out + pre + [I.Assign(t, v)]
        pre, lowered = self._hoisted(lambda: self.lower_stmt(last))
        out += pre
        out += lowered
        if isinstance(last, A.VarDecl):
            out.append(I.Assign(t, I.Load(self.scope.lookup(last.name))))
        elif isinstance(last, A.Assign) and isinstance(last.target, A.Name):
            out.append(I.Assign(t, I.Load(self.scope.lookup(last.target.id))))
        return out

    def _block_sink(self, stmts, t):
        self.push_scope()
        try:
            if t is None:
                return self.lower_stmts(stmts)
            return self.lower_stmts_with_sink(stmts, t)
        finally:
            self.pop_scope()

    def lower_if_stmt(self, e: A.IfExpr, t=None) -> I.If:
        cond = self.lower_expr(e.cond)
        body = self._block_sink(e.body, t)
        orelse = self._block_sink(e.orelse, t) if e.orelse else []
        return I.If(cond, body, orelse)

    def lower_switch(self, e: A.SwitchExpr, t) -> list:
        pre = []
        subj = None
        if e.subject is not None:
            ss = self.new_slot("__sw", temp=True)
            pre.append(I.Declare(ss, self.lower_expr(e.subject)))
            subj = ss
        default = None
        branches = []
        for c in e.cases:
            if c.cond is None:
                default = c
            else:
                branches.append(c)
        tail = self._block_sink(default.body, t) if default else []
        for c in reversed(branches):
            ce = self.lower_expr(c.cond)
            cond = I.BinOp("==", I.Load(subj), ce) if subj is not None else ce
            tail = [I.If(cond, self._block_sink(c.body, t), tail)]
        return pre + tail

    def lower_for(self, e: A.ForExpr, t) -> I.ForRange:
        start = self.lower_expr(e.start)
        end = self.lower_expr(e.end)
        step = self.lower_expr(e.step) if e.step is not None else None
        self.push_scope()
        try:
            sid = self.declare(e.var, typ="int", line=e.line)
            body = self.lower_stmts(e.body) if t is None else self.lower_stmts_with_sink(e.body, t)
        finally:
            self.pop_scope()
        return I.ForRange(sid, start, end, step, body)

    def lower_forin(self, e: A.ForInExpr, t) -> I.ForIn:
        it = self.lower_expr(e.iterable)
        self.push_scope()
        try:
            if len(e.vars) == 2:
                idx = self.declare(e.vars[0], typ="int", line=e.line)
                item = self.declare(e.vars[1], line=e.line)
            else:
                idx, item = None, self.declare(e.vars[0], line=e.line)
            body = self.lower_stmts(e.body) if t is None else self.lower_stmts_with_sink(e.body, t)
        finally:
            self.pop_scope()
        return I.ForIn(idx, item, it, body)

    def lower_while(self, e: A.WhileExpr, t) -> I.While:
        cond = self.lower_expr(e.cond)
        body = self._block_sink(e.body, t)
        return I.While(cond, body)

    # ------------------------------------------------------------ expressions
    def _binop(self, op, l, r):
        if op == "+" and "string" in (infer_type(l, self), infer_type(r, self)):
            # string concatenation; an na operand concatenates as an empty string
            if not (isinstance(l, I.Const) and isinstance(r, I.Const)):
                return I.Call("builtin", "__sadd", [l, r], {})
        return I.BinOp(op, l, r)

    def dotted(self, e):
        parts = []
        while isinstance(e, A.Attr):
            parts.append(e.attr)
            e = e.obj
        if not isinstance(e, A.Name):
            return None
        parts.append(e.id)
        full = ".".join(reversed(parts))
        if self.scope.lookup(e.id) is not None and len(parts) > 1:
            # a variable named like a built-in namespace (e.g. `line = line.new(...)`) does not
            # hide that namespace's functions and constants
            if not (classify_call(full) is not None or classify_ref(full) is not None):
                return None
        return full

    def _const(self, v):
        return I.Const(v, "bool" if isinstance(v, bool) else "int" if isinstance(v, int)
                       else "float" if isinstance(v, float) else "string")

    def _ref(self, n, line):
        """Resolve a dotted / bare built-in reference (no user symbol)."""
        if n == "na":
            return I.Na()
        n2 = LEGACY_NS.get(n, n)
        k = classify_ref(n2)
        if k == "var":
            return I.Builtin(n2)
        if k == "const":
            return self._const(const_value(n2))
        root, _, member = n.partition(".")
        if root in self.enums and member:
            return I.Const(n, "string")
        if n.startswith("input.") and "." not in member:
            return I.Const(n, "string")
        if n in LEGACY_VARS:
            return self._ref(LEGACY_VARS[n], line)
        if n in LEGACY_CONSTS:
            return self._ref(LEGACY_CONSTS[n], line)
        return None

    def _load_symbol(self, sid, name, line):
        slot = self.slots[sid]
        if self.security_depth and slot.owner != self.cur.name:
            # inside request.security(): re-evaluate the variable's definition in the HTF context
            if sid in self.decl_ast and sid not in self.inline_stack:
                self.inline_stack.append(sid)
                saved = self.scope
                if sid in self.decl_scope:
                    self.scope = Scope(self.decl_scope[sid], self.cur.name)
                try:
                    return self.lower_expr(self.decl_ast[sid])
                finally:
                    self.scope = saved
                    self.inline_stack.pop()
            self.warn(f"request.security(): '{name}' is evaluated on the chart timeframe (reassigned variable)")
            if slot.owner != "<main>":
                raise UnsupportedError(f"request.security() cannot use local variable '{name}'", line)
            self.flags[sid]["captured"] = True
            return I.Load(sid)
        if slot.owner == "<main>" and self.cur is not self.main:
            self.flags[sid]["captured"] = True
        return I.Load(sid)

    def lower_expr(self, e) -> I.Expr:
        if isinstance(e, A.Num):
            return I.Const(e.value, "int" if e.is_int else "float")
        if isinstance(e, A.Str):
            return I.Const(e.value, "string")
        if isinstance(e, A.Bool):
            return I.Const(e.value, "bool")
        if isinstance(e, A.Color):
            return I.Const(e.value, "color")
        if isinstance(e, A.Name):
            sid = self.scope.lookup(e.id)
            if sid is not None:
                return self._load_symbol(sid, e.id, e.line)
            if e.id in self.overloads:
                raise SemanticError(f"function '{e.id}' used as a value", e.line)
            r = self._ref(e.id, e.line)
            if r is not None:
                return r
            if e.id in getattr(self, "forward_names", ()) and self.cur is self.main:
                sid = self.new_slot(e.id)
                self.global_scope.names[e.id] = sid
                self.forward_slots.add(sid)
                self.forward_all.append(sid)
                self.warn(f"'{e.id}' is used before its declaration (legacy forward reference, na until assigned)")
                return self._load_symbol(sid, e.id, e.line)
            raise SemanticError(f"undeclared identifier '{e.id}'", e.line)
        if isinstance(e, A.Attr):
            n = self.dotted(e)
            if n is None:
                return I.GetField(self.lower_expr(e.obj), e.attr)
            r = self._ref(n, e.line)
            if r is not None:
                return r
            raise UnsupportedError(f"unknown built-in '{n}'", e.line)
        if isinstance(e, A.History):
            off = self.lower_expr(e.offset)
            if isinstance(e.expr, A.Name):
                sid = self.scope.lookup(e.expr.id)
                if sid is not None and not (self.security_depth and self.slots[sid].owner != self.cur.name):
                    self.resolve(e.expr.id)
                    self.flags[sid]["hist"] = True
                    return I.LoadHist(sid, off)
            inner = self.lower_expr(e.expr)
            if isinstance(inner, I.Builtin) and inner.name in BAR_SERIES:
                return I.BuiltinHist(inner.name, off)
            if isinstance(inner, I.Builtin) and inner.name.startswith("strategy.") and not self.security_depth:
                # built-in strategy variables have a history on every bar, independent of
                # where (or whether) the reference is evaluated (v6 lazy `and`/`or`, branches)
                self.builtin_hist.add(inner.name)
                return I.BuiltinHist(inner.name, off)
            if isinstance(inner, I.Load):
                self.flags[inner.slot]["hist"] = True
                return I.LoadHist(inner.slot, off)
            tsid = self.new_slot("__h", temp=True)
            self.flags[tsid]["hist"] = True
            return I.ExprHist(tsid, inner, off)
        if isinstance(e, A.BinOp):
            return self._binop(e.op, self.lower_expr(e.left), self.lower_expr(e.right))
        if isinstance(e, A.UnaryOp):
            return I.Unary({"-": "neg", "+": "pos", "not": "not"}[e.op], self.lower_expr(e.operand))
        if isinstance(e, A.Ternary):
            return I.Cond(self.lower_expr(e.cond), self.lower_expr(e.then), self.lower_expr(e.other))
        if isinstance(e, A.TupleExpr):
            return I.Tuple([self.lower_expr(x) for x in e.items])
        if isinstance(e, A.Call):
            return self.lower_call(e)
        if isinstance(e, STRUCTS):
            raise UnsupportedError("if/switch/for can only be used as a statement or declaration value", e.line)
        raise SemanticError(f"unsupported expression {type(e).__name__}", e.line)

    # ------------------------------------------------------------ calls
    def _pick_overload(self, base, nargs, kwnames, first_type=None, line=0):
        cands = [self.functions[m] for m in self.overloads[base]]
        ok = [f for f in cands if f.ir is not None and f.required <= nargs + len(kwnames) and nargs <= f.nparams
              and all(k in f.param_names for k in kwnames)]
        if not ok:
            if any(f.ir is None for f in cands):
                raise SemanticError("recursive functions are not allowed in Pine", line)
            raise SemanticError(f"no matching overload of '{base}' for {nargs} argument(s)", line)
        if len(ok) > 1 and first_type is not None:
            typed = [f for f in ok if f.param_types and f.param_types[0] == first_type]
            if typed:
                return typed[0]
        return ok[0]

    def _user_call(self, fi, args, kwargs):
        cs = self.next_callsite()
        self.cur.has_stateful_calls = self.cur.has_stateful_calls or fi.ir.stateful or fi.has_stateful_calls
        return I.Call("user", fi.name, args, kwargs, cs)

    def lower_call(self, e: A.Call) -> I.Expr:
        # method-call syntax on a value: obj.m(args)
        if isinstance(e.func, A.Attr) and self.dotted(e.func) is None:
            return self.lower_method_call(e)
        name = self.dotted(e.func)
        if name is None:
            raise UnsupportedError("calling an expression is not supported", e.line)
        if isinstance(e.func, A.Attr) and name.rpartition(".")[0] in _OBJ_BUILTIN_VARS:
            return self.lower_method_call(e)     # label.all.size() etc.
        if name in self.macros and self.scope.lookup(name) is None:
            return self.inline_macro(self.macros[name], e)
        root, _, member = name.partition(".")
        # user-defined type constructor / copy
        if root in self.types and member in ("new", "copy"):
            args = [self.lower_expr(a.value) for a in e.args if a.name is None]
            kwargs = {a.name: self.lower_expr(a.value) for a in e.args if a.name is not None}
            if member == "copy":
                return I.Call("builtin", "__copy", args, {})
            return I.New(root, args, kwargs)
        if name in self.overloads:
            args = [self.lower_expr(a.value) for a in e.args if a.name is None]
            kwargs = {a.name: self.lower_expr(a.value) for a in e.args if a.name is not None}
            ft = infer_type(args[0], self) if args else None
            fi = self._pick_overload(name, len(args), list(kwargs), ft, e.line)
            return self._user_call(fi, args, kwargs)
        if name in ("request.security", "security"):
            return self.lower_security(e)
        if name == "request.security_lower_tf":
            return self.lower_security(e, as_array=True)
        if name in UNSUPPORTED_HINT:
            raise UnsupportedError(f"{name}: {UNSUPPORTED_HINT[name]}", e.line)
        # legacy helpers with syntax-level meaning
        if name == "iff" and len(e.args) == 3:
            c, a, b = (self.lower_expr(x.value) for x in e.args)
            return I.Cond(c, a, b)
        if name == "offset" and len(e.args) == 2:
            return self.lower_expr(A.History(e.args[0].value, e.args[1].value, line=e.line))
        args = [self.lower_expr(a.value) for a in e.args if a.name is None]
        kwargs = {a.name: self.lower_expr(a.value) for a in e.args if a.name is not None}
        kwargs.pop("transp", None)
        if name == "time":
            return I.Call("builtin", "time", args, kwargs)
        if name in VISUAL_TYPES and len(args) == 1 and not kwargs:
            return args[0]                      # v4 cast form: label(na), line(na)
        if name in DECLARATIONS or name == "study":
            raise SemanticError(f"{name}() can only be used once, as a top-level statement", e.line)
        kind = classify_call(name)
        if kind is None:
            alt = LEGACY_NS.get(name) or (LEGACY_FUNCS.get(name) if "." not in name else None)
            if alt is None and root == "input" and member:
                alt = "input"
            if alt is not None and alt != name:
                name = alt
                kind = classify_call(name)
                if name == "request.security":
                    return self.lower_security(e)
        if kind is None:
            raise UnsupportedError(f"unknown or unsupported function '{name}'", e.line)
        if kind == "ta" and name == "ta.rsi" and self.legacy and len(args) == 2 and not kwargs \
                and self._series_float(args[1]):
            # v4 overload rsi(series float, series float) (Pine v5 migration guide, "Removed an
            # rsi() overload"): 100 - 100 / (1 + x / y)
            ratio = I.BinOp("/", args[0], args[1])
            return I.BinOp("-", I.Const(100.0, "float"),
                           I.BinOp("/", I.Const(100.0, "float"), I.BinOp("+", I.Const(1.0, "float"), ratio)))
        if kind == "ta":
            cs = self.next_callsite()
            self.cur.has_stateful_calls = True
            return I.Call("ta", name, args, kwargs, cs)
        if kind == "input":
            return self.lower_input(name, args, kwargs)
        return I.Call(kind, name, args, kwargs)

    def _series_float(self, e, depth=0):
        """Is `e` a series (bar-varying) value?  Used to pick the legacy rsi(x, y) overload."""
        if depth > 8:
            return False
        if isinstance(e, I.Builtin):
            return e.name in BAR_SERIES and e.name != "bar_index"
        if isinstance(e, (I.BuiltinHist, I.LoadHist, I.ExprHist)):
            return True
        if isinstance(e, I.Call):
            if e.kind == "ta":
                return True
            if e.kind in ("input", "visual", "strategy"):
                return False
            return any(self._series_float(a, depth + 1) for a in list(e.args) + list(e.kwargs.values()))
        if isinstance(e, I.BinOp):
            return self._series_float(e.left, depth + 1) or self._series_float(e.right, depth + 1)
        if isinstance(e, I.Unary):
            return self._series_float(e.operand, depth + 1)
        if isinstance(e, I.Cond):
            return any(self._series_float(x, depth + 1) for x in (e.cond, e.then, e.other))
        if isinstance(e, I.Load):
            v = self.decl_ir.get(e.slot)
            return v is not None and self._series_float(v, depth + 1)
        return False

    def lower_input(self, name, args, kwargs):
        idx = len(self.inputs)
        var = self.decl_name_stack[-1] if self.decl_name_stack else None
        src = None
        default = args[0] if args else kwargs.get("defval")
        if isinstance(default, I.Builtin) and default.name in BAR_SERIES:
            src = default.name
        title = kwargs.get("title")
        if title is None and len(args) > 1:
            title = args[1]
        title_s = title.value if isinstance(title, I.Const) else None
        kindname = name.split(".", 1)[1] if "." in name else ("source" if src else "auto")
        t = kwargs.get("type")
        if t is not None and isinstance(t, I.Const):
            kindname = INPUT_TYPE_KIND.get(str(t.value), kindname)
        if kindname == "integer":
            kindname = "int"
        meta = {"index": idx, "var": var, "title": title_s, "kind": kindname, "source": src}
        if kindname == "enum" and isinstance(default, I.Const) and isinstance(default.value, str):
            # host-facing option labels: a member's title, else its name (Pine manual, enums)
            root = default.value.rpartition(".")[0]
            if root in self.enums:
                meta["options"] = {(t if t is not None else m): f"{root}.{m}" for m, t in self.enums[root]}
        self.inputs.append(dict(meta, default=_const_repr(default)))
        return I.Call("input", name, args, kwargs, None, meta)

    def lower_method_call(self, e: A.Call) -> I.Expr:
        mname = e.func.attr
        obj = self.lower_expr(e.func.obj)
        args = [self.lower_expr(a.value) for a in e.args if a.name is None]
        kwargs = {a.name: self.lower_expr(a.value) for a in e.args if a.name is not None}
        otype = infer_type(obj, self)
        if mname in self.overloads:
            cands = [self.functions[m] for m in self.overloads[mname]]
            if any(f.is_method for f in cands) or otype in self.types:
                try:
                    fi = self._pick_overload(mname, len(args) + 1, list(kwargs), otype, e.line)
                    return self._user_call(fi, [obj] + args, kwargs)
                except SemanticError:
                    # no user method fits: fall back to the built-in method of that name
                    if not any(classify_call(f"{ns}.{mname}") for ns in ("array", "map", "str", "line",
                                                                          "label", "box", "table")):
                        raise
        if otype in self.types and mname == "copy":
            return I.Call("builtin", "__copy", [obj], {})
        if otype in VISUAL_TYPES or mname.startswith(("set_", "get_")) or mname in ("delete",):
            if otype not in ("map", "array", "matrix") and not (otype is None and classify_call("array." + mname)):
                return I.Call("visual", f"{otype or 'object'}.{mname}", [obj] + args, kwargs)
        order = ["array", "map", "str"]
        if otype == "matrix":
            order = ["matrix", "array", "map"]
        elif otype in ("footprint", "volume_row"):
            order = [otype]
        elif otype == "map":
            order = ["map", "array", "str"]
        elif otype == "string":
            order = ["str", "array", "map"]
        for ns in order:
            n = f"{ns}.{mname}"
            if classify_call(n) is not None:
                return I.Call("builtin", n, [obj] + args, kwargs)
        if mname in ("copy",):
            return I.Call("builtin", "__copy", [obj], {})
        if mname == "delete" or mname.startswith(("set_", "get_")):
            # drawing-object method on an element fetched from a collection
            return I.Call("visual", f"object.{mname}", [obj] + args, kwargs)
        raise UnsupportedError(f"method '{mname}' is not supported", e.line)

    def lower_security(self, e: A.Call, as_array=False) -> I.Expr:
        names = ["symbol", "timeframe", "expression", "gaps", "lookahead", "ignore_invalid_symbol",
                 "currency", "calc_bars_count"]
        if as_array:
            names = ["symbol", "timeframe", "expression", "ignore_invalid_symbol", "currency",
                     "ignore_invalid_timeframe", "calc_bars_count"]
        given = {}
        for i, a in enumerate(e.args):
            key = a.name or (names[i] if i < len(names) else f"arg{i}")
            if key == "resolution":
                key = "timeframe"
            given[key] = a.value
        if "expression" not in given:
            raise SemanticError("request.security() needs an expression", e.line)
        sym = self.lower_expr(given["symbol"]) if "symbol" in given else I.Builtin("syminfo.tickerid")
        tf = self.lower_expr(given["timeframe"]) if "timeframe" in given else I.Const("", "string")
        kw = {}
        for k in ("gaps", "lookahead"):
            if k in given and not as_array:
                kw[k] = self.lower_expr(given[k])
        if "ignore_invalid_symbol" in given:
            kw["ignore_invalid_symbol"] = self.lower_expr(given["ignore_invalid_symbol"])
        if as_array:
            kw["as_array"] = I.Const(True, "bool")
            if isinstance(given["expression"], A.TupleExpr):
                # a tuple expression yields one array per element (Reference Manual)
                kw["tuple_n"] = I.Const(len(given["expression"].items), "int")
        # the expression becomes its own stateful function evaluated on the HTF context
        self.sec_counter += 1
        fname = f"__sec{self.sec_counter}"
        fi = FuncInfo(fname)
        self.functions[fname] = fi
        prev_cur, prev_scope = self.cur, self.scope
        self.cur = fi
        self.scope = Scope(prev_scope, fname)
        self.security_depth += 1
        try:
            val = self.lower_expr(given["expression"])
            fi.ir = I.Function(fname, [], [], [I.Return(val)], True)
        finally:
            self.security_depth -= 1
            self.cur, self.scope = prev_cur, prev_scope
        cs = self.next_callsite()
        self.cur.has_stateful_calls = True
        return I.Call("security", "request.security_lower_tf" if as_array else "request.security",
                      [sym, tf], kw, cs, {"fn": fname})


def _const_repr(e):
    if isinstance(e, I.Const):
        return e.value
    if isinstance(e, I.Builtin):
        return e.name
    return None


def infer_type(e: I.Expr, lw):
    if isinstance(e, I.Const):
        return e.type
    if isinstance(e, I.BinOp):
        if e.op in COMPARE_OPS or e.op in ("and", "or"):
            return "bool"
        lt, rt = infer_type(e.left, lw), infer_type(e.right, lw)
        if e.op != "/" and lt == "int" and rt == "int":
            return "int"
        return "float" if "string" not in (lt, rt) else "string"
    if isinstance(e, I.Unary):
        return "bool" if e.op == "not" else infer_type(e.operand, lw)
    if isinstance(e, I.Cond):
        return infer_type(e.then, lw) or infer_type(e.other, lw)
    if isinstance(e, I.Load):
        return lw.slots[e.slot].type
    if isinstance(e, I.New):
        return e.type
    if isinstance(e, I.GetField):
        ot = infer_type(e.obj, lw)
        types = lw.types if isinstance(lw.types, dict) else {t["name"]: t["fields"] for t in lw.types}
        for f in types.get(ot, []):
            if f[0] == e.field:
                return f[1]
        return None
    if isinstance(e, I.Call):
        if e.name in BOOL_FUNCS:
            return "bool"
        if e.name in ("input.int", "int"):
            return "int"
        if e.name.startswith("array.new") or e.name in ("array.from", "array.copy", "array.slice",
                                                         "request.security_lower_tf"):
            return "array"
        if e.name.startswith("map.new"):
            return "map"
        if e.name in ("matrix.new", "matrix.copy"):
            return "matrix"
        if e.name == "request.footprint":
            return "footprint"
        if e.name in ("footprint.poc", "footprint.vah", "footprint.val", "footprint.get_row_by_price"):
            return "volume_row"
        if e.name.startswith(("str.", "input.string")) and e.name not in ("str.length", "str.pos", "str.tonumber"):
            return "string"
        if e.name.startswith(("label.new", "line.new", "box.new", "table.new")):
            return e.name.split(".")[0]
        if e.kind == "input" and e.meta.get("kind") in ("bool", "string"):
            return e.meta.get("kind")
        if e.name == "__sadd":
            return "string"
    if isinstance(e, I.Builtin) and e.name.startswith("barstate."):
        return "bool"
    return None


def lower(script: A.Script) -> I.Module:
    lw = Lowerer(script.version)
    mod = lw.lower_script(script)
    mod.version = script.version
    return mod

"""IR -> Python source targeting `pine2py.runtime`."""
from __future__ import annotations

import keyword
import re
from typing import Optional

from . import ir as I
from .builtins import BAR_SERIES
from .lower import infer_type, COMPARE_OPS, BOOL_FUNCS
from .runtime.lib import pyname, NEEDS_CTX

STRATEGY_METHODS = {"strategy.entry": "entry", "strategy.order": "order", "strategy.close": "close",
                    "strategy.close_all": "close_all", "strategy.exit": "exit",
                    "strategy.cancel": "cancel", "strategy.cancel_all": "cancel_all"}

CALENDAR = {"year", "month", "dayofmonth", "dayofweek", "hour", "minute", "second", "weekofyear"}


def _ident(name: str) -> str:
    s = re.sub(r"\W", "_", name)
    return s


def _stateful(e) -> bool:
    """Does evaluating `e` update per-bar state (ta.* / user functions / request.* / history
    of an expression)?  Such operands must not be skipped by short-circuit evaluation."""
    import dataclasses
    if isinstance(e, I.ExprHist):
        return True
    if isinstance(e, I.Call) and (e.kind in ("ta", "user", "security", "strategy") or e.callsite is not None):
        return True
    if dataclasses.is_dataclass(e):
        for f in dataclasses.fields(e):
            v = getattr(e, f.name)
            if isinstance(v, I.Expr) and _stateful(v):
                return True
            if isinstance(v, (list, tuple)) and any(isinstance(x, I.Expr) and _stateful(x) for x in v):
                return True
            if isinstance(v, dict) and any(isinstance(x, I.Expr) and _stateful(x) for x in v.values()):
                return True
    return False


DRAWING_KINDS = {"line", "label", "box", "chart.point", "linefill", "polyline", "table", "object"}


class _Fn:
    """Code generation context for one function (or the main body)."""

    def __init__(self, name, ir_fn: Optional[I.Function]):
        self.name = name
        self.ir = ir_fn
        self.callsites = set()


class CodeGen:
    def __init__(self, mod: I.Module, source_name="<pine>"):
        self.m = mod
        self.source_name = source_name
        self.lines: list[str] = []
        self.funcs = {f.name: f for f in mod.functions}
        self.strict_bool = mod.version is None or mod.version < 6

    # ------------------------------------------------------------ naming
    def slot(self, sid) -> I.Slot:
        return self.m.slots[sid]

    def base(self, sid):
        s = self.slot(sid)
        return f"{sid}_{_ident(s.name)}"

    def series_ref(self, sid):
        return "s" + self.base(sid)

    def value_ref(self, sid, fn: _Fn) -> str:
        s = self.slot(sid)
        if s.storage == "series":
            return f"{self.series_ref(sid)}.cur"
        if s.storage == "local":
            return "v" + self.base(sid)
        if s.storage == "global":
            return "self.g" + self.base(sid)
        if s.storage == "persist":
            if s.owner == "<main>":
                return "self.p" + self.base(sid)
            return f"F['p{sid}']"
        raise AssertionError(s.storage)

    # ------------------------------------------------------------ expressions
    def cond(self, e, fn) -> str:
        # only expressions that can never be na skip truthy(); na (nan) is truthy in Python
        if (isinstance(e, I.BinOp) and (e.op in COMPARE_OPS or e.op in ("and", "or"))) \
                or (isinstance(e, I.Unary) and e.op == "not") \
                or (isinstance(e, I.Const) and isinstance(e.value, bool)) \
                or (isinstance(e, I.Call) and e.name in BOOL_FUNCS):
            return self.ex(e, fn)
        return f"truthy({self.ex(e, fn)})"

    def ex(self, e, fn: _Fn) -> str:
        if isinstance(e, I.Const):
            return repr(e.value)
        if isinstance(e, I.Na):
            return "NA"
        if isinstance(e, I.Load):
            return self.value_ref(e.slot, fn)
        if isinstance(e, I.LoadHist):
            return f"{self.series_ref(e.slot)}.get({self.ex(e.offset, fn)})"
        if isinstance(e, I.ExprHist):
            return f"expr_hist({self.series_ref(e.slot)}, {self.ex(e.expr, fn)}, {self.ex(e.offset, fn)}, bi)"
        if isinstance(e, I.Builtin):
            return self.builtin_var(e.name)
        if isinstance(e, I.BuiltinHist):
            off = self.ex(e.offset, fn)
            if e.name.startswith("strategy."):
                return f"ctx.sh({e.name!r}, {off})"
            return f"ctx.bh({e.name!r}, {off})"
        if isinstance(e, I.BinOp):
            if e.op in ("and", "or"):
                if self.strict_bool and _stateful(e.right):
                    # Pine <= v5 evaluates both operands of and/or on every bar (v6 migration
                    # guide, "Lazy evaluation of conditions"): keep ta.* history complete
                    return f"{'land' if e.op == 'and' else 'lor'}({self.cond(e.left, fn)}, {self.cond(e.right, fn)})"
                return f"({self.cond(e.left, fn)} {e.op} {self.cond(e.right, fn)})"
            l, r = self.ex(e.left, fn), self.ex(e.right, fn)
            if e.op == "/":
                if isinstance(e.right, I.Const) and isinstance(e.right.value, (int, float)) and e.right.value != 0:
                    return f"({l} / {r})"
                return f"div({l}, {r})"
            if e.op == "%":
                return f"mod({l}, {r})"
            if e.op == "!=":
                return f"ne({l}, {r})"
            return f"({l} {e.op} {r})"
        if isinstance(e, I.Unary):
            if e.op == "not":
                return f"(not {self.cond(e.operand, fn)})"
            return f"({'-' if e.op == 'neg' else '+'}{self.ex(e.operand, fn)})"
        if isinstance(e, I.Cond):
            return f"({self.ex(e.then, fn)} if {self.cond(e.cond, fn)} else {self.ex(e.other, fn)})"
        if isinstance(e, I.Tuple):
            return "(" + ", ".join(self.ex(x, fn) for x in e.items) + ("," if len(e.items) == 1 else "") + ")"
        if isinstance(e, I.Call):
            return self.call(e, fn)
        if isinstance(e, I.GetField):
            return f"{self.ex(e.obj, fn)}.{e.field}"
        if isinstance(e, I.New):
            a = self._args(e, fn)
            # field defaults that read the bar (`float hi = high`) are evaluated where the
            # object is created, not once at class definition
            t = next((t for t in self.m.types if t["name"] == e.type), None)
            if t is not None:
                extra = [f"{f[0]}={self.ex(f[2], fn)}" for i, f in enumerate(t["fields"])
                         if f[2] is not None and i >= len(e.args) and f[0] not in e.kwargs
                         and "ctx" in self.ex(f[2], _Fn('<type>', None))]
                a = ", ".join(x for x in [a] + extra if x)
            return f"T_{_ident(e.type)}({a})"
        raise AssertionError(f"cannot generate {type(e).__name__}")

    def builtin_var(self, name: str) -> str:
        if name == "na":
            return "NA"
        if name == "bar_index":
            return "bi"
        if name.startswith("strategy."):
            return "ctx.strategy." + name.split(".", 1)[1].replace(".", "_")
        return "ctx." + name.replace(".", "_")

    def _args(self, e: I.Call, fn) -> str:
        parts = [self.ex(a, fn) for a in e.args]
        parts += [f"{k}={self.ex(v, fn)}" for k, v in e.kwargs.items()]
        return ", ".join(parts)

    def state_ref(self, cs: int, fn: _Fn) -> str:
        if fn.ir is None:
            fn.callsites.add(cs)
            return f"self.c{cs}"
        return f"sub(F, {cs})"

    def call(self, e: I.Call, fn: _Fn) -> str:
        if e.kind == "ta":
            a = self._args(e, fn)
            return f"{pyname(e.name)}({self.state_ref(e.callsite, fn)}, ctx{', ' + a if a else ''})"
        if e.kind == "user":
            f = self.funcs[e.name]
            frame = self.state_ref(e.callsite, fn) if f.stateful else "None"
            pnames = [self.slot(p).name for p in f.params]
            vals = [None] * len(pnames)
            for i, a in enumerate(e.args):
                if i >= len(vals):
                    raise ValueError(f"too many arguments for {e.name}()")
                vals[i] = self.ex(a, fn)
            for k, v in e.kwargs.items():
                if k not in pnames:
                    raise ValueError(f"{e.name}() has no parameter {k!r}")
                vals[pnames.index(k)] = self.ex(v, fn)
            for i, v in enumerate(vals):
                if v is None:
                    d = f.defaults[i]
                    if d is None:
                        raise ValueError(f"missing argument {pnames[i]!r} for {e.name}()")
                    vals[i] = self.ex(d, fn)
            return f"self.u_{_ident(e.name)}(ctx, {frame}{''.join(', ' + v for v in vals)})"
        if e.kind == "strategy":
            meth = STRATEGY_METHODS.get(e.name) or e.name.split(".", 1)[1].replace(".", "_")
            return f"ctx.strategy.{meth}({self._args(e, fn)})"
        if e.kind == "security":
            kw = "".join(f", {k}={self.ex(v, fn)}" for k, v in e.kwargs.items())
            return (f"ctx.security({self.state_ref(e.callsite, fn)}, {self.ex(e.args[0], fn)}, "
                    f"{self.ex(e.args[1], fn)}, self.u_{_ident(e.meta['fn'])}{kw})")
        if e.kind == "input":
            md = e.meta
            default = e.args[0] if e.args else e.kwargs.get("defval", I.Na())
            return (f"ctx.inp({md['index']}, {self.ex(default, fn)}, {md['var']!r}, "
                    f"{md['title']!r}, {md['source']!r})")
        if e.kind == "visual":
            if e.name == "plot":
                val = e.args[0] if e.args else e.kwargs.get("series", I.Na())
                title = e.kwargs.get("title", e.args[1] if len(e.args) > 1 else None)
                t = title.value if isinstance(title, I.Const) else None
                self._plot_counter = getattr(self, "_plot_counter", 0) + 1
                return f"ctx.plot({self._plot_counter}, {t!r}, {self.ex(val, fn)})"
            if e.name == "alert":
                return f"ctx.alert({self._args(e, fn)})"
            root = e.name.rpartition(".")[0]
            if root in DRAWING_KINDS:
                pa = ", ".join(self.ex(a, fn) for a in e.args)
                kw = ", ".join(f"{k!r}: {self.ex(v, fn)}" for k, v in e.kwargs.items())
                return f"draw(ctx, {e.name!r}, ({pa}{',' if len(e.args) == 1 else ''}), {{{kw}}})"
            return "None"
        if e.kind == "builtin":
            a = self._args(e, fn)
            if e.name in NEEDS_CTX:
                return f"{pyname(e.name)}(ctx{', ' + a if a else ''})"
            return f"{pyname(e.name)}({a})"
        raise AssertionError(e.kind)

    # ------------------------------------------------------------ statements
    def emit(self, line, ind):
        self.lines.append("    " * ind + line)

    def store(self, sid, value_code, fn, ind):
        s = self.slot(sid)
        if s.storage == "series":
            self.emit(f"{self.series_ref(sid)}.set({value_code}, bi)", ind)
        else:
            self.emit(f"{self.value_ref(sid, fn)} = {value_code}", ind)

    def stmts(self, body, fn, ind):
        start = len(self.lines)
        for s in body:
            self.stmt(s, fn, ind)
        if len(self.lines) == start:
            self.emit("pass", ind)

    def stmt(self, s, fn: _Fn, ind):
        if isinstance(s, I.Declare):
            slot = self.slot(s.slot)
            val = self.ex(s.value, fn)
            if slot.mode in ("var", "varip"):
                if slot.storage == "series":
                    r = self.series_ref(s.slot)
                    self.emit(f"if {r}.empty:", ind)
                    self.emit(f"{r}.set({val}, bi)", ind + 1)
                    self.emit("else:", ind)
                    self.emit(f"{r}.carry(bi)", ind + 1)
                else:
                    ref = self.value_ref(s.slot, fn)
                    if slot.owner == "<main>":
                        self.emit(f"if {ref} is UNSET:", ind)
                    else:
                        self.emit(f"if 'p{s.slot}' not in F:", ind)
                    self.emit(f"{ref} = {val}", ind + 1)
                return
            self.store(s.slot, val, fn, ind)
            return
        if isinstance(s, I.Assign):
            self.store(s.slot, self.ex(s.value, fn), fn, ind)
            return
        if isinstance(s, I.TupleAssign):
            self.emit(f"_t = untuple({self.ex(s.value, fn)}, {len(s.slots)})", ind)
            for i, sid in enumerate(s.slots):
                if sid is not None:
                    self.store(sid, f"_t[{i}]", fn, ind)
            return
        if isinstance(s, I.SetField):
            self.emit(f"{self.ex(s.obj, fn)}.{s.field} = {self.ex(s.value, fn)}", ind)
            return
        if isinstance(s, I.ExprStmt):
            code = self.ex(s.expr, fn)
            if code not in ("None", "NA") and not re.fullmatch(r"[\w.]+", code):
                self.emit(code, ind)
            return
        if isinstance(s, I.If):
            self.emit(f"if {self.cond(s.cond, fn)}:", ind)
            self.stmts(s.body, fn, ind + 1)
            orelse = s.orelse
            while len(orelse) == 1 and isinstance(orelse[0], I.If):
                inner = orelse[0]
                self.emit(f"elif {self.cond(inner.cond, fn)}:", ind)
                self.stmts(inner.body, fn, ind + 1)
                orelse = inner.orelse
            if orelse:
                self.emit("else:", ind)
                self.stmts(orelse, fn, ind + 1)
            return
        if isinstance(s, I.ForRange):
            step = self.ex(s.step, fn) if s.step is not None else "None"
            tmp = f"_i{s.slot}"
            self.emit(f"for {tmp} in prange({self.ex(s.start, fn)}, {self.ex(s.end, fn)}, {step}):", ind)
            self.store(s.slot, tmp, fn, ind + 1)
            self.stmts(s.body, fn, ind + 1)
            return
        if isinstance(s, I.ForIn):
            tmp_i, tmp_x = f"_i{s.item_slot}", f"_x{s.item_slot}"
            self.emit(f"for {tmp_i}, {tmp_x} in forin({self.ex(s.iterable, fn)}):", ind)
            if s.index_slot is not None:
                self.store(s.index_slot, tmp_i, fn, ind + 1)
            self.store(s.item_slot, tmp_x, fn, ind + 1)
            self.stmts(s.body, fn, ind + 1)
            return
        if isinstance(s, I.While):
            self.emit(f"while {self.cond(s.cond, fn)}:", ind)
            self.stmts(s.body, fn, ind + 1)
            return
        if isinstance(s, I.Break):
            self.emit("break", ind)
            return
        if isinstance(s, I.Continue):
            self.emit("continue", ind)
            return
        if isinstance(s, I.Return):
            self.emit(f"return {self.ex(s.value, fn) if s.value is not None else 'NA'}", ind)
            return
        raise AssertionError(type(s).__name__)

    # ------------------------------------------------------------ module
    def generate(self) -> str:
        m = self.m
        meta = {"version": m.version, "declaration": m.declaration}
        if getattr(m, "builtin_hist", None):
            meta["builtin_hist"] = list(m.builtin_hist)
        vp = [(self.series_ref(sl.id) if sl.storage == "series" else "p" + self.base(sl.id))
              for sl in m.slots if sl.owner == "<main>" and sl.mode == "varip"]
        if vp:
            meta["varip"] = vp
        out = []
        out.append(f"# Generated by pine2py from {self.source_name}. Do not edit by hand.")
        out.append("# Runtime contract: see docs/ARCHITECTURE.md (Script.on_bar(ctx) is called once per bar).")
        out.append("from pine2py.runtime.prelude import *  # noqa: F401,F403")
        out.append("")
        out.append(f"META = {meta!r}")
        out.append(f"INPUTS = {m.inputs!r}")
        out.append("")
        for t in m.types:
            fields = t["fields"]
            out.append("")
            out.append(f"class T_{_ident(t['name'])}(PineObject):")
            out.append(f"    __slots__ = {tuple(f[0] for f in fields)!r}")
            def _dflt(f):
                if f[2] is None:
                    return "NA"
                c = self.ex(f[2], _Fn('<type>', None))
                return "NA" if "ctx" in c else c      # bar-dependent: filled in at T.new()
            params = ", ".join(f"{f[0]}={_dflt(f)}" for f in fields)
            out.append(f"    def __init__(self{', ' + params if params else ''}):")
            for f in fields:
                out.append(f"        self.{f[0]} = {f[0]}")
            if not fields:
                out.append("        pass")
        out.append("")
        out.append("")
        out.append("class Script(ScriptBase):")
        out.append("    META = META")
        out.append("    INPUTS = INPUTS")
        out.append("")

        # functions
        fn_code = []
        for f in m.functions:
            self.lines = []
            fctx = _Fn(f.name, f)
            params = "".join(", v" + self.base(p) for p in f.params)
            self.emit(f"def u_{_ident(f.name)}(self, ctx, F{params}):", 1)
            self.emit("bi = ctx.bar_index", 2)
            for s in m.slots:
                if s.owner == f.name and s.storage == "series":
                    self.emit(f"{self.series_ref(s.id)} = frame_series(F, 's{s.id}')", 2)
            for p in f.params:
                if self.slot(p).storage == "series":
                    self.emit(f"{self.series_ref(p)}.set(v{self.base(p)}, bi)", 2)
            self.stmts(f.body, fctx, 2)
            # series owned by the main body but read inside this function (history of a global)
            body_txt = "\n".join(self.lines[1:])
            own_ids = {s.id for s in m.slots if s.owner == f.name}
            aliases = []
            for sid in sorted({int(x) for x in re.findall(r"\bs(\d+)_\w*", body_txt)}):
                if sid < len(m.slots) and sid not in own_ids and m.slots[sid].storage == "series" \
                        and m.slots[sid].owner == "<main>":
                    ref = self.series_ref(sid)
                    if re.search(r"(?<![\w.])" + re.escape(ref) + r"\b", body_txt):
                        aliases.append(" " * 8 + f"{ref} = self.{ref}")
            self.lines[2:2] = aliases
            fn_code += self.lines + [""]

        # main body
        self.lines = []
        main = _Fn("<main>", None)
        self.emit("def on_bar(self, ctx):", 1)
        self.emit("bi = ctx.bar_index", 2)
        for s in m.slots:
            if s.owner == "<main>" and s.storage == "series":
                self.emit(f"{self.series_ref(s.id)} = self.{self.series_ref(s.id)}", 2)
        self.stmts(m.body, main, 2)
        body_code = self.lines

        # __init__
        init = ["    def __init__(self, ctx):", "        ScriptBase.__init__(self, ctx)",
                "        self.G = {}  # root state frame (call-site id -> state)"]
        for s in m.slots:
            if s.owner != "<main>":
                continue
            if s.storage == "series":
                init.append(f"        self.{self.series_ref(s.id)} = Series()  # {s.name}")
            elif s.storage == "persist":
                init.append(f"        self.p{self.base(s.id)} = UNSET  # {s.mode} {s.name}")
            elif s.storage == "global":
                init.append(f"        self.g{self.base(s.id)} = NA  # {s.name}")
        for cs in sorted(main.callsites):
            init.append(f"        self.c{cs} = sub(self.G, {cs})")
        out += init + [""] + fn_code + body_code
        return "\n".join(out) + "\n"


def generate(mod: I.Module, source_name="<pine>") -> str:
    return CodeGen(mod, source_name).generate()

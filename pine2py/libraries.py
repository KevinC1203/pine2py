"""Pine library imports (`import user/name/version [as alias]`).

A library's source is obtained from a *resolver* -- a callable
``resolver(user, name, version) -> source text or None``.  The default resolver
reads ``<dir>/<user>/<name>/<version>.pine`` from the directories in the
``PINE2PY_LIBPATH`` environment variable (os.pathsep-separated) and
``~/.cache/pine2py/libs``.  pine2py never downloads anything itself; tools that
fetch published library sources write them into one of these directories.

The import is resolved at the AST level: every top-level function, type, enum
and variable of the library is renamed with a unique prefix and inserted
before the importing script's code; references ``alias.member`` in the
importing script (expressions and type names) are rewritten to the prefixed
names.  Exported methods keep their names (they are dispatched on the type of
their first argument, as in Pine)."""
from __future__ import annotations

import dataclasses
import os
from typing import Callable, Optional

from . import ast as A
from .errors import UnsupportedError

Resolver = Callable[[str, str, int], Optional[str]]
_resolver: Optional[Resolver] = None


def default_paths():
    paths = [p for p in os.environ.get("PINE2PY_LIBPATH", "").split(os.pathsep) if p]
    paths.append(os.path.join(os.path.expanduser("~"), ".cache", "pine2py", "libs"))
    return paths


def path_resolver(user, name, version):
    for d in default_paths():
        p = os.path.join(d, user, name, f"{version}.pine")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return f.read()
    return None


def set_resolver(fn: Optional[Resolver]):
    """Install a process-wide resolver (None restores the path resolver)."""
    global _resolver
    _resolver = fn


def _walk_replace(node, fn):
    """Post-order rewrite of every AST node (and TypeRef) below `node`."""
    if isinstance(node, list):
        return [_walk_replace(x, fn) for x in node]
    if isinstance(node, tuple):
        return tuple(_walk_replace(x, fn) for x in node)
    if not isinstance(node, A.Node):
        return node
    for f in dataclasses.fields(node):
        v = getattr(node, f.name)
        if isinstance(v, (A.Node, list, tuple)):
            setattr(node, f.name, _walk_replace(v, fn))
    return fn(node)


def resolve_imports(script: A.Script, resolver: Optional[Resolver] = None, _depth=0, _counter=None):
    if not any(isinstance(s, A.Import) for s in script.body):
        return script
    if _depth > 8:
        raise UnsupportedError("library imports nested too deeply", 0)
    from .parser import parse
    resolver = resolver or _resolver or path_resolver
    counter = _counter if _counter is not None else [0]
    prelude, body, aliases = [], [], {}
    for s in script.body:
        if not isinstance(s, A.Import):
            body.append(s)
            continue
        src = resolver(s.user, s.name, s.version)
        if src is None:
            raise UnsupportedError(f"library {s.user}/{s.name}/{s.version} not found "
                                   f"(provide its source via PINE2PY_LIBPATH or a resolver)", s.line)
        lib = resolve_imports(parse(src), resolver, _depth + 1, counter)
        counter[0] += 1
        prefix = f"L{counter[0]}_{s.name}__"
        stmts, exported = _prepare_library(lib, prefix)
        prelude.extend(stmts)
        aliases[s.alias or s.name] = exported
    body = _rewrite_alias_refs(body, aliases)
    script.body = prelude + body
    return script


def _is_decl_call(s):
    return (isinstance(s, A.ExprStmt) and isinstance(s.expr, A.Call) and isinstance(s.expr.func, A.Name)
            and s.expr.func.id == "library")


def _declared_names(node, out):
    """Names declared anywhere below `node` (locals of a function body)."""
    if isinstance(node, list):
        for x in node:
            _declared_names(x, out)
        return out
    if not isinstance(node, A.Node):
        return out
    if isinstance(node, A.VarDecl):
        out.add(node.name)
    elif isinstance(node, A.TupleDecl):
        out.update(node.names)
    elif isinstance(node, A.ForExpr):
        out.add(node.var)
    elif isinstance(node, A.ForInExpr):
        out.update(node.vars)
    for f in dataclasses.fields(node):
        v = getattr(node, f.name)
        if isinstance(v, (A.Node, list)):
            _declared_names(v, out)
    return out


def _rename(node, names, funcs, local):
    """Rename references to library globals; `local` names shadow value references."""
    if isinstance(node, list):
        return [_rename(x, names, funcs, local) for x in node]
    if not isinstance(node, A.Node):
        return node
    if isinstance(node, A.FuncDef):
        inner = local | {p.name for p in node.params} | _declared_names(node.body, set())
        for prm in node.params:
            if prm.type is not None:
                _rename(prm.type, names, funcs, local)
            if prm.default is not None:
                prm.default = _rename(prm.default, names, funcs, local)
        node.body = _rename(node.body, names, funcs, inner)
        return node
    if isinstance(node, A.Call) and isinstance(node.func, A.Name) and node.func.id in funcs:
        node.func.id = funcs[node.func.id]
        node.args = _rename(node.args, names, funcs, local)
        return node
    if isinstance(node, A.Name):
        if node.id in names and node.id not in local:
            node.id = names[node.id]
        return node
    if isinstance(node, A.TypeRef):
        if node.name in names and node.name not in local:
            node.name = names[node.name]
        node.args = _rename(node.args, names, funcs, local)
        return node
    for f in dataclasses.fields(node):
        v = getattr(node, f.name)
        if isinstance(v, (A.Node, list)):
            setattr(node, f.name, _rename(v, names, funcs, local))
    return node


def _names_used(node, out):
    if isinstance(node, (list, tuple)):
        for x in node:
            _names_used(x, out)
        return out
    if not isinstance(node, A.Node):
        return out
    if isinstance(node, A.Name):
        out.add(node.id)
    for v in vars(node).values():
        if isinstance(v, (A.Node, list, tuple)):
            _names_used(v, out)
    return out


def _drop_unused_globals(stmts):
    """A library's global variables are kept only when its functions/types use them
    (directly or through other kept globals); the demo code a library runs on its own
    chart (inputs, example calculations) is not part of what an importing script gets."""
    defs = [s for s in stmts if not isinstance(s, (A.VarDecl, A.TupleDecl))]
    gl = [s for s in stmts if isinstance(s, (A.VarDecl, A.TupleDecl))]
    used = set()
    for d in defs:
        u = _names_used(d, set())
        if isinstance(d, A.FuncDef):   # a function's params/locals are not globals
            u -= {p.name for p in d.params} | _declared_names(d.body, set())
        used |= u
    kept, changed = set(), True
    while changed:
        changed = False
        for i, s in enumerate(gl):
            nm = [s.name] if isinstance(s, A.VarDecl) else list(s.names)
            if i not in kept and any(n in used for n in nm):
                kept.add(i)
                _names_used(s, used)
                changed = True
    keep_ids = {id(gl[i]) for i in kept}
    return [s for s in stmts if not isinstance(s, (A.VarDecl, A.TupleDecl)) or id(s) in keep_ids]


def _prepare_library(lib: A.Script, prefix):
    """Rename the library's top-level symbols; return (statements to insert, {name: new name})."""
    keep, names, funcs, methods = [], {}, {}, {}
    for s in lib.body:
        if _is_decl_call(s):
            continue
        if isinstance(s, A.FuncDef):
            if not s.is_method:
                funcs[s.name] = prefix + s.name
            else:   # methods stay global; `alias.m(x, ...)` is the function-call form of x.m(...)
                methods[s.name] = s.name
            keep.append(s)
        elif isinstance(s, (A.TypeDef, A.EnumDef, A.VarDecl)):
            names[s.name] = prefix + s.name
            keep.append(s)
        elif isinstance(s, A.TupleDecl):
            for n in s.names:
                if n != "_":
                    names[n] = prefix + n
            keep.append(s)
        # plots / visuals / other top-level statements of a library are not executed
    keep = _drop_unused_globals(keep)
    kept = set()
    for s in keep:
        if isinstance(s, (A.TypeDef, A.EnumDef, A.VarDecl)):
            kept.add(s.name)
        elif isinstance(s, A.TupleDecl):
            kept.update(s.names)
    names = {k: v for k, v in names.items() if k in kept}
    keep = _rename(keep, names, funcs, set())
    for s in keep:   # the top-level declarations themselves
        if isinstance(s, A.FuncDef) and s.name in funcs and not s.is_method:
            s.name = funcs[s.name]
        elif isinstance(s, (A.TypeDef, A.EnumDef, A.VarDecl)) and s.name in names:
            s.name = names[s.name]
        elif isinstance(s, A.TupleDecl):
            s.names = [names.get(n, n) for n in s.names]
    return keep, {**methods, **names, **funcs}


def _rewrite_alias_refs(body, aliases):
    def rw(n):
        if isinstance(n, A.Attr) and isinstance(n.obj, A.Name) and n.obj.id in aliases:
            new = aliases[n.obj.id].get(n.attr)
            if new is not None:
                return A.Name(new, line=n.line)
        if isinstance(n, A.TypeRef) and "." in n.name:
            a, _, m = n.name.partition(".")
            if a in aliases and m in aliases[a]:
                n.name = aliases[a][m]
        return n
    return _walk_replace(body, rw)

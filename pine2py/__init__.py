"""pine2py - Pine Script v5/v6 to Python transpiler (clean-room implementation)."""
from __future__ import annotations

__version__ = "0.1.0"

from .parser import parse
from .lower import lower
from .codegen import generate


def _parse(source, libs=None):
    from .libraries import resolve_imports
    return resolve_imports(parse(source), libs)


def transpile(source: str, source_name: str = "<pine>", libs=None) -> str:
    """Pine source -> Python module source.  `libs`: optional library resolver
    (see pine2py.libraries)."""
    return generate(lower(_parse(source, libs)), source_name)


def to_ir(source: str, libs=None):
    return lower(_parse(source, libs))


def load_script(source: str, source_name: str = "<pine>", libs=None):
    """Transpile and exec; returns the generated `Script` class."""
    code = transpile(source, source_name, libs)
    ns: dict = {"__name__": "pine2py_generated"}
    exec(compile(code, source_name + ".py", "exec"), ns)
    return ns["Script"]

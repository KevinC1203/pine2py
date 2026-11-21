"""Command line interface.

  pine2py transpile in.pine -o out.py
  pine2py ir in.pine [-o out.json]
  pine2py ast in.pine
  pine2py backtest in.pine --data bars.csv [--trades trades.csv] [--summary s.json]
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import __version__
from .errors import PineError


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _parse_inputs(items):
    out = {}
    for it in items or []:
        k, _, v = it.partition("=")
        try:
            out[k] = json.loads(v)
        except json.JSONDecodeError:
            out[k] = v
    return out


def cmd_transpile(a):
    from . import transpile
    code = transpile(_read(a.input), a.input.rsplit("/", 1)[-1])
    if a.output:
        with open(a.output, "w") as f:
            f.write(code)
        print(f"wrote {a.output}", file=sys.stderr)
    else:
        sys.stdout.write(code)


def cmd_ir(a):
    from . import to_ir
    js = to_ir(_read(a.input)).to_json()
    if a.output:
        with open(a.output, "w") as f:
            f.write(js)
    else:
        print(js)


def cmd_ast(a):
    from .parser import parse
    from .ast import dump
    print(dump(parse(_read(a.input)).body))


def load_script_class(path):
    if path.endswith(".py"):
        ns = {"__name__": "pine2py_generated"}
        exec(compile(_read(path), path, "exec"), ns)
        return ns["Script"]
    from . import load_script
    return load_script(_read(path), path.rsplit("/", 1)[-1])


def cmd_backtest(a):
    from .runtime import Engine, SymbolInfo, load_csv
    from .report import write_trades_csv, write_summary, format_summary
    Script = load_script_class(a.input)
    bars = load_csv(a.data, a.start, a.end)
    sym = SymbolInfo(ticker=a.symbol, timezone=a.timezone, mintick=a.mintick, timeframe=a.timeframe)
    overrides = {"qty_step": a.qty_step}
    t0 = time.perf_counter()
    eng = Engine(Script, sym, inputs=_parse_inputs(a.input_override), profile=a.profile, **overrides)
    eng.run(bars)
    dt = time.perf_counter() - t0
    s = eng.summary()
    trades_path = a.trades or "trades.csv"
    write_trades_csv(eng.trades(), trades_path, a.format)
    if a.summary:
        write_summary(s, a.summary)
    print(f"{len(bars)} bars in {dt:.2f}s  profile={a.profile}  -> {trades_path}")
    print(format_summary(s))
    for w in eng.broker.warnings:
        print("warning:", w, file=sys.stderr)


def main(argv=None):
    p = argparse.ArgumentParser(prog="pine2py", description="Pine Script -> Python transpiler")
    p.add_argument("--version", action="version", version=f"pine2py {__version__}")
    sp = p.add_subparsers(dest="cmd", required=True)

    t = sp.add_parser("transpile", help="Pine -> Python module")
    t.add_argument("input")
    t.add_argument("-o", "--output")
    t.set_defaults(fn=cmd_transpile)

    r = sp.add_parser("ir", help="dump the JSON IR (engine boundary)")
    r.add_argument("input")
    r.add_argument("-o", "--output")
    r.set_defaults(fn=cmd_ir)

    s = sp.add_parser("ast", help="dump the AST")
    s.add_argument("input")
    s.set_defaults(fn=cmd_ast)

    b = sp.add_parser("backtest", help="transpile + backtest on CSV bars")
    b.add_argument("input", help=".pine source or a generated .py")
    b.add_argument("--data", required=True, help="OHLCV CSV")
    b.add_argument("--trades", help="trades CSV output (default trades.csv)")
    b.add_argument("--summary", help="summary JSON output")
    b.add_argument("--format", choices=["flat", "tv"], default="flat",
                   help="trades CSV layout: one row per trade, or TradingView entry/exit rows")
    b.add_argument("--profile", choices=["tv", "reference"], default="tv",
                   help="broker rounding profile (see docs/BROKER.md)")
    b.add_argument("--start")
    b.add_argument("--end")
    b.add_argument("--symbol", default="BTCUSDC")
    b.add_argument("--timezone", default="UTC", help="exchange timezone for timestamp()/time fns")
    b.add_argument("--mintick", type=float, default=0.01)
    b.add_argument("--timeframe", default="240")
    b.add_argument("--qty-step", type=float, default=None, dest="qty_step")
    b.add_argument("-i", "--input-override", action="append",
                   help="override an input: NAME=VALUE (var name, title or index)")
    b.set_defaults(fn=cmd_backtest)

    a = p.parse_args(argv)
    try:
        a.fn(a)
    except PineError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

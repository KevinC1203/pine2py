"""Live interface v1: theoretical fills match the batch backtest, ticks, security, state."""
import ast
import json
import os
import subprocess
import sys

import pytest

from helpers import bars_from_closes, bars_ohlc, wave
from pine2py import load_script, to_ir
from pine2py.runtime import (Bar, Engine, SymbolInfo, LiveSession, LiveConfig, SeriesSpec,
                             PaperAdapter, LiveRunner)
from pine2py.runtime.live import Tick, FillReport, BrokerPosition, iso_ms, CANCEL, as_ms, as_float

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLDEN = os.path.join(ROOT, "testdata", "golden", "live-v1")
SCHEMA_LIVE = os.path.join(ROOT, "schemas", "live-interface.v1.json")
SCHEMA_IR = os.path.join(ROOT, "schemas", "ir.v1.json")

ROWS = [
    (100, 101, 99, 100),
    (100, 106, 99, 105),
    (106, 110, 104, 108),
    (107, 109, 100, 101),
    (101, 103, 95, 96),
    (96, 99, 94, 98),
]


def _bars(src_bars):
    return [Bar(b.time, b.open, b.high, b.low, b.close, b.volume, b.time_close) for b in src_bars]


def _cfg(mode="BarClose", stop="Local", sid="strategy", **kw):
    base = dict(strategyId=sid, symbols=["SYMBOL"],
                series=[SeriesSpec("Data1", "240", "SYMBOL")],
                mode=mode, maxBarsBack=5000, pointValue=1.0, sessionTemplateId="24x7",
                stopMode=stop, timezone="UTC")
    base.update(kw)
    return LiveConfig(**base)


def _session(src, bars, mode="BarClose", stop="Local", sid="strategy", prime=True, sym=None):
    Script = load_script(src) if isinstance(src, str) else src
    s = LiveSession(Script, sym or SymbolInfo(mintick=0.01, timeframe="240"))
    s.initialize(_cfg(mode, stop, sid))
    bs = _bars(bars)
    if prime:
        s.prime({"Data1": bs})
        seq = s.engine.ctx.all_bars
    else:
        seq = bs
    intents = [s.on_bar("Data1", b) for b in seq]
    return s, intents


def _sig(eng):
    rows = [(t.entry_id, t.entry_bar, round(t.entry_price, 8), t.exit_bar, round(t.exit_price, 8),
             round(t.qty, 8), t.exit_signal, round(t.net_pnl, 6)) for t in eng.trades()]
    return rows, round(eng.broker.position_size, 8), len(eng.broker.open)


def _batch(src, bars, sym=None):
    Script = load_script(src) if isinstance(src, str) else src
    return Engine(Script, sym or SymbolInfo(mintick=0.01, timeframe="240")).run(_bars(bars))


# ---------------------------------------------------------------- parity
def test_bar_by_bar_matches_batch_market():
    src = ("//@version=6\nstrategy('t', initial_capital=10000, default_qty_type=strategy.fixed, "
           "default_qty_value=1)\nif bar_index == 1\n    strategy.entry('L', strategy.long)\n"
           "if bar_index == 3\n    strategy.close('L')\n")
    bars = bars_ohlc(ROWS)
    batch = _batch(src, bars)
    live, intents = _session(src, bars, sid="golden")
    assert _sig(batch) == _sig(live.engine)
    # the order is emitted on the signal bar, for the next open — not on the fill bar
    assert [(i.action, i.timing, i.intentId) for i in intents[1]] == [("Buy", "NextBarOpen", "golden:1:L:1")]
    assert intents[2] == []
    assert [(i.action, i.timing) for i in intents[3]] == [("Sell", "NextBarOpen")]
    assert batch.trades()[0].entry_bar == 2 and batch.trades()[0].entry_price == 106


def test_process_orders_on_close_timing():
    src = ("//@version=6\nstrategy('t', default_qty_type=strategy.fixed, default_qty_value=1, "
           "process_orders_on_close=true)\nif bar_index == 1\n    strategy.entry('L', strategy.long)\n")
    _, intents = _session(src, bars_ohlc(ROWS), sid="poc")
    assert intents[1][0].timing == "ThisBarClose"
    assert intents[1][0].orderType == "Market"


def test_local_stop_emits_market_on_trigger_broker_emits_resting():
    src = ("//@version=6\nstrategy('t', initial_capital=10000, default_qty_type=strategy.fixed, "
           "default_qty_value=1, margin_long=0, margin_short=0)\n"
           "if bar_index == 0\n    strategy.entry('L', strategy.long)\n"
           "strategy.exit('X', 'L', limit=109, stop=90)\n")
    bars = bars_ohlc(ROWS)
    batch = _batch(src, bars)
    local, li = _session(src, bars, stop="Local", sid="loc")
    broker, bi = _session(src, bars, stop="Broker", sid="brk")
    assert _sig(batch) == _sig(local.engine) == _sig(broker.engine)
    # local: no resting stop; a market when the limit trades
    assert any(i.orderType == "Market" and i.action == "Sell" and i.timing == "Intrabar" and i.stopMode == "Local"
               for row in li for i in row)
    assert not any(getattr(i, "orderType", None) in ("Stop", "Limit") for row in li for i in row)
    # broker: limit + stop OCO, then cancel the stop when the limit fills
    resting = [i for row in bi for i in row if getattr(i, "orderType", None) in ("Limit", "Stop")]
    assert {i.orderType for i in resting} == {"Limit", "Stop"}
    assert len({i.ocoGroup for i in resting}) == 1
    assert any(i.kind == CANCEL for row in bi for i in row)


def test_examples_and_embedded_strategies_match_batch():
    """Every example strategy, and every strategy literal in the test suite that
    runs on a generic 40-bar wave, fed bar-by-bar through the live interface."""
    bars = bars_from_closes(wave(40))
    sources = []
    ex = os.path.join(ROOT, "examples")
    for name in os.listdir(ex):
        if name.endswith(".pine"):
            sources.append(open(os.path.join(ex, name), encoding="utf-8").read())
    sources.extend(_embedded_strategies())
    ran = 0
    for src in sources:
        if "timenow" in src or "math.random" in src:
            continue
        try:
            Script = load_script(src)
        except Exception:
            continue
        if Script.META.get("declaration", {}).get("kind") != "strategy":
            continue
        try:
            batch = Engine(Script, SymbolInfo(mintick=0.01)).run(_bars(bars))
        except Exception:
            continue
        live, _ = _session(Script, bars, sid="cmp")
        assert _sig(batch) == _sig(live.engine), src[:180]
        ran += 1
    assert ran >= 8


def _embedded_strategies():
    out = []
    tests = os.path.join(ROOT, "tests")
    for name in os.listdir(tests):
        if not name.startswith("test_") or not name.endswith(".py"):
            continue
        path = os.path.join(tests, name)
        try:
            tree = ast.parse(open(path, encoding="utf-8").read())
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and "//@version" in node.value \
                    and "strategy(" in node.value:
                out.append(node.value)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "strat":
                src = _from_strat_call(node)
                if src:
                    out.append(src)
    return out


def _from_strat_call(node):
    if not node.args or not isinstance(node.args[0], ast.Constant) or not isinstance(node.args[0].value, str):
        return None
    body = node.args[0].value
    decl = "initial_capital=10000, default_qty_type=strategy.fixed, default_qty_value=1"
    ver = 6
    if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
        decl = node.args[1].value
    for kw in node.keywords:
        if kw.arg == "decl" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
            decl = kw.value.value
        if kw.arg == "v" and isinstance(kw.value, ast.Constant):
            ver = kw.value.value
    return f"//@version={ver}\nstrategy('t', {decl})\n{body}\n"


def test_unprimed_causal_strategy_matches_and_does_not_need_all_bars():
    src = ("//@version=6\nstrategy('t', default_qty_type=strategy.fixed, default_qty_value=2)\n"
           "if bar_index == 0\n    strategy.entry('L', strategy.long)\n"
           "if bar_index == 4\n    strategy.close('L')\n")
    bars = bars_ohlc(ROWS)
    batch = _batch(src, bars)
    live, _ = _session(src, bars, prime=False)
    assert live.engine.ctx.all_bars is None
    assert _sig(batch) == _sig(live.engine)


# ---------------------------------------------------------------- state, fills, position
def test_save_restore_matches_uninterrupted_run():
    src = open(os.path.join(ROOT, "examples", "rsi_strategy.pine"), encoding="utf-8").read()
    bars = bars_from_closes(wave(120), spread=0.5)
    batch = _batch(src, bars)
    whole, _ = _session(src, bars, sid="rsi")
    assert _sig(batch) == _sig(whole.engine)
    s = LiveSession(load_script(src), SymbolInfo(mintick=0.01, timeframe="240"))
    s.initialize(_cfg(sid="rsi"))
    s.prime({"Data1": _bars(bars)})
    prep = s.engine.ctx.all_bars
    for b in prep[:50]:
        s.on_bar("Data1", b)
    blob = json.loads(json.dumps(s.save_state()))   # real JSON, not only a dict
    assert blob["version"] == 1 and blob["engine"] == "pine2py"
    s2 = LiveSession(load_script(src), SymbolInfo(mintick=0.01, timeframe="240"))
    s2.initialize(_cfg(sid="rsi"))
    s2.restore_state(blob)
    for b in prep[50:]:
        s2.on_bar("Data1", b)
    assert _sig(s2.engine) == _sig(batch)


def test_on_fill_and_reconcile_do_not_touch_theoretical_position():
    src = ("//@version=6\nstrategy('t', default_qty_type=strategy.fixed, default_qty_value=1)\n"
           "if bar_index == 0\n    strategy.entry('L', strategy.long)\n")
    s, intents = _session(src, bars_ohlc(ROWS), sid="fill")
    pos = s.engine.broker.position_size
    assert pos == 1
    view = s.position()
    assert view["marketPosition"] == "Long" and view["openEntries"] == ["L"] and view["qty"] == "1"
    iid = intents[0][0].intentId
    s.on_fill(FillReport(iid, "90", "1", "2020-01-02T00:00:00.000+00:00"))
    assert s.engine.broker.position_size == pos
    assert s._slippage[-1]["brokerPrice"] == "90"
    rep = s.reconcile(BrokerPosition(symbol="SYMBOL", qty="0"))
    assert rep.suggestedAction == "Review" and rep.drift == "-1"
    assert s.engine.broker.position_size == pos
    flat = s.reconcile(BrokerPosition(symbol="SYMBOL", qty="1"))
    assert flat.suggestedAction == "None" and flat.drift == "0"


def test_iso_timestamp_uses_exchange_offset():
    ms = 1577836800000  # 2020-01-01 00:00 UTC
    assert iso_ms(ms, "UTC") == "2020-01-01T00:00:00.000+00:00"
    assert iso_ms(ms, "America/New_York") == "2019-12-31T19:00:00.000-05:00"


# ---------------------------------------------------------------- ticks and security
def test_tick_mode_var_varip_and_intrabar_intent():
    src = ("//@version=6\nstrategy('t', calc_on_every_tick=true, default_qty_type=strategy.fixed, "
           "default_qty_value=1, initial_capital=100000, margin_long=0, margin_short=0)\n"
           "var int n = 0\nvarip int p = 0\nn += 1\np += 1\n"
           "if close > 105 and strategy.position_size == 0\n    strategy.entry('L', strategy.long)\n"
           "plot(n, 'n')\nplot(p, 'p')\n")
    bars = bars_ohlc(ROWS)
    s = LiveSession(load_script(src), SymbolInfo(mintick=0.01, timeframe="240"))
    s.initialize(_cfg("Tick", sid="tick"))
    with pytest.raises(RuntimeError):
        LiveSession(load_script(src), SymbolInfo(mintick=0.01)).initialize(_cfg("BarClose")).on_tick(
            "Data1", Tick(bars[0].time, 1.0))
    b0 = _bars(bars)[0]
    s.on_bar("Data1", b0)
    assert s.engine.ctx.plots["n"][-1] == 1 and s.engine.ctx.plots["p"][-1] == 1
    bt = bars[1].time
    s.on_tick("Data1", Tick(bt, 100, 1, barTime=bt))
    its = s.on_tick("Data1", Tick(bt + 1000, 106, 1, barTime=bt))
    # var rolled back each tick (still previous+1); varip counted both ticks
    assert s.engine.ctx.plots["n"][-1] == 2 and s.engine.ctx.plots["p"][-1] == 3
    assert [(i.action, i.timing, i.orderType) for i in its] == [("Buy", "Intrabar", "Market")]
    s.on_bar("Data1", _bars([bars[1]])[0])
    # confirming execution commits var once more from the rollback point, and counts for varip
    assert s.engine.ctx.plots["n"][-1] == 2 and s.engine.ctx.plots["p"][-1] == 4


def test_security_streams_without_all_bars_and_matches_completed_periods():
    src = ("//@version=6\nindicator('t')\n"
           "d = request.security(syminfo.tickerid, 'D', close)\nplot(d, 'd')\n")
    # 24 4h bars = 4 exact days: every bar, including the last, closes or continues a known period
    full = bars_from_closes([float(i) for i in range(1, 25)])
    batch = _batch(src, full)
    live, _ = _session(src, full, prime=False, sid="sec")
    assert live.engine.ctx.all_bars is None
    assert live.engine.ctx.plots["d"] == pytest.approx(batch.ctx.plots["d"], nan_ok=True)
    # 8 bars: the backtest forces the final bar to close the unfinished day; live must not
    partial = bars_from_closes([float(i) for i in range(1, 9)])
    b2 = _batch(src, partial)
    l2, _ = _session(src, partial, prime=False, sid="sec2")
    d1, d2 = b2.ctx.plots["d"], l2.engine.ctx.plots["d"]
    assert d1[5] == d2[5] == 6
    assert d1[6] == d2[6] == 6
    assert d1[7] == 8          # end-of-file rule
    assert d2[7] == 6          # period still open


def test_security_save_restore():
    src = ("//@version=6\nstrategy('t', default_qty_type=strategy.fixed, default_qty_value=1)\n"
           "d = request.security(syminfo.tickerid, 'D', close)\n"
           "if bar_index > 6 and close > d\n    strategy.entry('L', strategy.long)\n"
           "if bar_index > 6 and close < d\n    strategy.close('L')\n"
           "plot(d, 'd')\n")
    bars = bars_from_closes([float(i) for i in range(1, 30)])
    batch = _batch(src, bars)
    s = LiveSession(load_script(src), SymbolInfo(mintick=0.01, timeframe="240"))
    s.initialize(_cfg(sid="sec"))
    s.prime({"Data1": _bars(bars)})
    prep = s.engine.ctx.all_bars
    for b in prep[:12]:
        s.on_bar("Data1", b)
    blob = json.loads(json.dumps(s.save_state()))
    s2 = LiveSession(load_script(src), SymbolInfo(mintick=0.01, timeframe="240"))
    s2.initialize(_cfg(sid="sec"))
    s2.restore_state(blob)
    for b in prep[12:]:
        s2.on_bar("Data1", b)
    assert _sig(s2.engine) == _sig(batch)
    assert s2.engine.ctx.plots["d"] == pytest.approx(batch.ctx.plots["d"], nan_ok=True)


# ---------------------------------------------------------------- runner, cli, schema, golden
def test_live_runner_stages_next_open_instead_of_one_bar_late():
    src = ("//@version=6\nstrategy('t', default_qty_type=strategy.fixed, default_qty_value=1)\n"
           "if bar_index == 1\n    strategy.entry('L', strategy.long)\n")
    Script = load_script(src)
    eng = Engine(Script, SymbolInfo(mintick=0.01, timeframe="240"))
    paper = PaperAdapter()
    runner = LiveRunner(eng, paper, strategyId="run")
    bars = _bars(bars_ohlc(ROWS))
    runner.session.prime({"Data1": bars})
    seq = eng.ctx.all_bars
    runner.on_bar(seq[0])
    runner.on_bar(seq[1])          # signal bar: stage, do not fill yet
    assert paper.pos == 0 and len(paper.queued) == 1
    assert paper.queued[0].timing == "NextBarOpen"
    runner.on_bar(seq[2])          # fill bar opens: paper fills now, not at this bar's close
    assert paper.pos == 1
    assert eng.broker.position_size == 1


def test_golden_vectors_match_replay():
    for case in ("market_next_open", "broker_bracket"):
        d = os.path.join(GOLDEN, case)
        ir = json.load(open(os.path.join(d, "ir.json"), encoding="utf-8"))
        cfg = json.load(open(os.path.join(d, "config.json"), encoding="utf-8"))
        bars = json.load(open(os.path.join(d, "bars.json"), encoding="utf-8"))
        expected = json.load(open(os.path.join(d, "expected_intents.json"), encoding="utf-8"))
        trades = json.load(open(os.path.join(d, "expected_trades.json"), encoding="utf-8"))
        src_ir = to_ir(_pine_for(case)).to_dict()
        assert src_ir["irVersion"] == 1 and src_ir == ir
        s, intents = _session(_pine_for(case),
                              [Bar(as_ms(b["time"]), as_float(b["open"]), as_float(b["high"]), as_float(b["low"]),
                                   as_float(b["close"]), as_float(b["volume"])) for b in bars],
                              stop=cfg.get("stopMode", "Local"), sid=cfg["strategyId"])
        for row, its in zip(expected, intents):
            assert [_intent(x) for x in its] == row["intents"]
        got_trades = [{"entryBar": t.entry_bar, "entryPrice": t.entry_price, "exitBar": t.exit_bar,
                       "exitPrice": t.exit_price, "qty": t.qty, "exitSignal": t.exit_signal,
                       **({"netPnl": t.net_pnl} if "netPnl" in trades[0] else {})}
                      for t in s.engine.trades()]
        assert got_trades == trades


def test_schemas_validate_golden_intents_and_ir():
    jsonschema = pytest.importorskip("jsonschema")
    live_schema = json.load(open(SCHEMA_LIVE, encoding="utf-8"))
    ir_schema = json.load(open(SCHEMA_IR, encoding="utf-8"))
    node_names = set(ir_schema["$defs"]["node"]["properties"]["node"]["enum"])
    for case in ("market_next_open", "broker_bracket"):
        d = os.path.join(GOLDEN, case)
        ir = json.load(open(os.path.join(d, "ir.json"), encoding="utf-8"))
        cfg = json.load(open(os.path.join(d, "config.json"), encoding="utf-8"))
        expected = json.load(open(os.path.join(d, "expected_intents.json"), encoding="utf-8"))
        jsonschema.validate(ir, ir_schema)
        _walk_nodes(ir, node_names)
        bars = json.load(open(os.path.join(d, "bars.json"), encoding="utf-8"))
        jsonschema.validate(cfg, _with_root(live_schema, "#/$defs/config"))
        for bar in bars:
            jsonschema.validate(bar, _with_root(live_schema, "#/$defs/bar"))
        for row in expected:
            for item in row["intents"]:
                ref = "#/$defs/cancelIntent" if item.get("kind") == "cancel" else "#/$defs/orderIntent"
                jsonschema.validate(item, _with_root(live_schema, ref))
        jsonschema.validate({"version": 1, "engine": "pine2py", "runtime": {}},
                            _with_root(live_schema, "#/$defs/state"))
    # position / reconcile / fill shapes
    jsonschema.validate({"qty": "1", "avgEntry": "100", "openEntries": ["L"], "marketPosition": "Long"},
                        _with_root(live_schema, "#/$defs/position"))
    jsonschema.validate({"theoreticalQty": "1", "brokerQty": "0", "drift": "1", "suggestedAction": "Review"},
                        _with_root(live_schema, "#/$defs/reconcileReport"))


def _with_root(schema, ref):
    return {"$schema": schema["$schema"], "$ref": ref, "$defs": schema["$defs"]}


def _intent(x):
    from dataclasses import asdict
    return asdict(x)


def _walk_nodes(obj, names):
    if isinstance(obj, dict):
        if "node" in obj:
            assert obj["node"] in names, obj["node"]
        for v in obj.values():
            _walk_nodes(v, names)
    elif isinstance(obj, list):
        for v in obj:
            _walk_nodes(v, names)


def _pine_for(case):
    if case == "market_next_open":
        return ("//@version=6\nstrategy(\"g\", initial_capital=10000, default_qty_type=strategy.fixed, "
                "default_qty_value=1, margin_long=0, margin_short=0)\n"
                "if bar_index == 1\n    strategy.entry(\"L\", strategy.long)\n"
                "if bar_index == 3\n    strategy.close(\"L\")\n")
    return ("//@version=6\nstrategy(\"g\", initial_capital=10000, default_qty_type=strategy.fixed, "
            "default_qty_value=1, margin_long=0, margin_short=0)\n"
            "if bar_index == 0\n    strategy.entry(\"L\", strategy.long)\n"
            "strategy.exit(\"X\", \"L\", limit=109, stop=90)\n")


def test_live_replay_cli(tmp_path):
    pine = tmp_path / "g.pine"
    pine.write_text(_pine_for("market_next_open"), encoding="utf-8")
    # minimal csv
    csvp = tmp_path / "bars.csv"
    lines = ["time,open,high,low,close,volume"]
    for b in bars_ohlc(ROWS):
        lines.append(f"{b.time},{b.open},{b.high},{b.low},{b.close},{b.volume}")
    csvp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    out = tmp_path / "intents.jsonl"
    r = subprocess.run([sys.executable, "-m", "pine2py", "live-replay", str(pine),
                        "--data", str(csvp), "--strategy-id", "golden", "--output", str(out),
                        "--timeframe", "240"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rows = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
    buys = [i for row in rows for i in row["intents"] if i.get("action") == "Buy"]
    assert buys and buys[0]["timing"] == "NextBarOpen" and buys[0]["intentId"] == "golden:1:L:1"
    assert rows[1]["barIndex"] == 1


def test_ir_version_on_example():
    ir = to_ir(open(os.path.join(ROOT, "examples", "supertrend_strategy.pine"), encoding="utf-8").read())
    d = ir.to_dict()
    assert d["irVersion"] == 1 and d["format_version"] == 1 and d["format"] == "pine2py-ir"
    assert "builtin_hist" in d and "warnings" in d

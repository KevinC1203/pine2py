"""The committed TradingView fixture is a synthetic export, not a private corpus."""
import os
import sys

from pine2py import load_script
from pine2py.runtime import Engine, SymbolInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "tv_synthetic")
sys.path.insert(0, os.path.join(ROOT, "tools"))


def test_loader_reads_synthetic_export(monkeypatch):
    import tvexport
    monkeypatch.setenv("PINE2PY_TV_EXPORT", FIXTURE)
    monkeypatch.delenv("PINE2PY_SYMBOL_FIX", raising=False)
    rows = tvexport.load_batches()
    assert len(rows) == 1
    s = rows[0]
    assert s["id"] == "synth001"
    assert s["row"]["Symbol"] == "BINANCE:BTCUSDT"
    assert s["row"]["Strategy name"] == "Synthetic MA cross"
    assert os.path.basename(s["src_path"]) == "synth_ma.pine"
    assert len(s["trades"]) == 1
    tr = s["trades"][0]
    assert tr["dir"] == 1
    assert tr["entry"]["price"] == 100
    assert tr["exit"]["price"] == 110
    assert tr["pnl"] == 10
    ov = tvexport.chart_overrides(s["row"])
    assert ov["default_qty_type"] == "fixed"
    assert ov["default_qty_value"] == 1
    assert ov["initial_capital"] == 10000


def test_synthetic_source_transpiles_and_trades():
    src = open(os.path.join(FIXTURE, "source", "synth_ma.pine"), encoding="utf-8").read()
    from helpers import bars_from_closes, wave
    eng = Engine(load_script(src), SymbolInfo(mintick=0.01))
    eng.run(bars_from_closes(wave(80)))
    assert eng.ctx.bar_index == 79
    assert len(eng.trades()) + len(eng.broker.open) >= 1

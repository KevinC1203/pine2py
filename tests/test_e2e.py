"""End-to-end: transpile -> run; SuperTrend vs black-box reference trades."""
import csv
import json
import os
import subprocess
import sys

import pytest

from helpers import bars_from_closes, wave
from pine2py import transpile, to_ir, load_script
from pine2py.runtime import Engine, SymbolInfo, load_csv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get("PINE2PY_DATA", "/workspace/data")
BARS = os.path.join(DATA, "BINANCE_BTCUSDC_4h.csv")
REF = os.path.join(DATA, "st_trades_full.csv")


@pytest.mark.parametrize("name", ["supertrend_strategy.pine", "rsi_strategy.pine",
                                  "macd_bb_strategy.pine", "ma_cross_indicator.pine"])
def test_examples_transpile_and_run(name):
    src = open(os.path.join(ROOT, "examples", name)).read()
    code = transpile(src, name)
    compile(code, name, "exec")
    json.loads(to_ir(src).to_json())          # IR is JSON-serialisable
    S = load_script(src, name)
    eng = Engine(S, SymbolInfo()).run(bars_from_closes(wave(600)))
    assert eng.ctx.bar_index == 599


def test_rsi_example_trades():
    S = load_script(open(os.path.join(ROOT, "examples", "rsi_strategy.pine")).read())
    eng = Engine(S).run(bars_from_closes(wave(800), spread=0.5))
    assert len(eng.trades()) > 3
    assert {t.exit_signal for t in eng.trades()} <= {"XL", "XS", "Long", "Short"}


@pytest.mark.skipif(not (os.path.exists(BARS) and os.path.exists(REF)), reason="data files not present")
def test_supertrend_matches_reference_trade_by_trade(tmp_path):
    out = tmp_path / "trades.csv"
    cli = [sys.executable, "-m", "pine2py", "backtest", os.path.join(ROOT, "examples", "supertrend_strategy.pine"),
           "--data", BARS, "--profile", "reference", "--trades", str(out)]
    subprocess.run(cli, check=True, cwd=ROOT, capture_output=True)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "compare_trades.py"), str(out), REF],
                       capture_output=True, text=True)
    assert "exact matches (time, price, qty, pnl): 48" in r.stdout, r.stdout
    assert r.returncode == 0


def test_cli_transpile(tmp_path):
    out = tmp_path / "st.py"
    subprocess.run([sys.executable, "-m", "pine2py", "transpile",
                    os.path.join(ROOT, "examples", "supertrend_strategy.pine"), "-o", str(out)],
                   check=True, cwd=ROOT, capture_output=True)
    ns = {}
    exec(compile(out.read_text(), str(out), "exec"), ns)
    assert ns["META"]["declaration"]["kind"] == "strategy"


def test_unsupported_reports_clean_error():
    from pine2py.errors import UnsupportedError
    with pytest.raises(UnsupportedError):
        transpile("//@version=6\nindicator('x')\nimport a/b/1 as c\n")

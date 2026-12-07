"""End-to-end: transpile the public examples and run them on synthetic bars."""
import json
import os
import subprocess
import sys

import pytest

from helpers import bars_from_closes, wave
from pine2py import transpile, to_ir, load_script
from pine2py.runtime import Engine, SymbolInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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


def test_synthetic_supertrend_trades():
    src = open(os.path.join(ROOT, "examples", "supertrend_strategy.pine"), encoding="utf-8").read()
    eng = Engine(load_script(src), SymbolInfo()).run(bars_from_closes(wave(600)))
    assert len(eng.trades()) >= 1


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

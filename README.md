# pine2py v0.1

Pine Script v5/v6 → Python transpiler with a pure-Python reference runtime
(Series, `ta.*`, broker emulator). Built clean-room; see `docs/CLEANROOM.md`.

```
python -m venv .venv && .venv/bin/pip install -e .[dev]

pine2py transpile examples/supertrend_strategy.pine -o out/st.py   # Pine -> Python
pine2py ir examples/supertrend_strategy.pine -o out/st.ir.json      # JSON IR (engine boundary)
pine2py backtest examples/supertrend_strategy.pine \
        --data /workspace/data/BINANCE_BTCUSDC_4h.csv \
        --trades out/trades.csv --summary out/summary.json [--format tv] [--profile tv|reference] \
        [-i "ATR Period=14"]
python tools/compare_trades.py out/trades.csv /workspace/data/st_trades_full.csv
pytest -q
```

Using a generated script from Python:

```python
from pine2py import load_script
from pine2py.runtime import Engine, SymbolInfo, load_csv
Script = load_script(open("examples/supertrend_strategy.pine").read())
eng = Engine(Script, SymbolInfo(ticker="BTCUSDC", timezone="UTC"), inputs={"ATR Multiplier": 6.0})
eng.run(load_csv("bars.csv"))
print(eng.summary()); trades = eng.trades()
```

Docs: `docs/ARCHITECTURE.md` (pipeline, IR, runtime ABI, Rust plan),
`docs/SUPPORTED.md` (language/builtin coverage), `docs/BROKER.md` (fill model,
profiles, validation status), `docs/CLEANROOM.md`, `docs/live-interface.md`
(shared live-trading interface v1), `docs/ir-live-semantics.md` (per-bar and
per-tick rules for an IR executor).

## Live interface

`LiveSession` is the v1 live contract: `initialize`, `warmup`, `on_bar`,
`on_tick`, `on_fill`, `reconcile`, `save_state` / `restore_state`, and
`position`. Orders are `OrderIntent` and `CancelIntent` values (market, limit,
stop, stop-limit; bar-close or tick; local or broker stops). The engine's
theoretical position is the source of truth; venue fills only reconcile.

```bash
pine2py live-replay strategy.pine --data bars.csv --warmup 200
```

Schemas: `schemas/live-interface.v1.json`, `schemas/ir.v1.json` (`irVersion` 1).
Golden vectors under `testdata/golden/live-v1/` are IR + bars → intents.

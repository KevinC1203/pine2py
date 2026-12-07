# Local TradingView comparison harness

`tools/tv_validate.py` compares pine2py with a Strategy Tester export that stays on your machine.
This repository does not include those exports, their Pine sources, script names, parameters, or
performance tables.

Point the tools at a local directory and do not commit it:

```
export PINE2PY_TV_EXPORT=/path/to/export_a:/path/to/export_b   # each dir has strategies.csv, trades.csv, source/
export PINE2PY_TV_ALIGNED=/path/to/aligned                    # snapshot-aligned export
export PINE2PY_TV_BATCH4=/path/to/aligned-batch               # same shape, separate set
# optional: JSON object of strategy id -> corrected symbol, also kept local
export PINE2PY_SYMBOL_FIX=/path/to/symbol_fix.json
```

Generated `REPORT*.md`, `results/`, and CSV/JSON outputs are gitignored.

A small synthetic export lives in `tests/fixtures/tv_synthetic/` and is what the unit tests load.
The engine rules themselves are covered by `tests/test_tv_parity.py` with inline Pine, not by a
private corpus.

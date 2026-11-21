# Clean-room statement

pine2py was written without opening, reading, searching or copying any source file of PineTS,
Piner, pynescript or any other Pine implementation, and without consulting their source online.

Sources used:
* TradingView Pine Script User Manual and Reference Manual (public documentation), notably the
  "Strategies" page for the broker emulator / margin-call algorithm and the reference pseudo-code
  for ta.sma/ema/rma/rsi/supertrend.
* General knowledge of Pine Script syntax and semantics.
* Black-box outputs only: `data/st_trades_full.csv` (trade list produced by another engine) was
  used solely as expected output for comparison; the `reference` broker profile is an empirical fit
  to that output, not derived from code.

Grammar, AST, IR, code generator and runtime are original work. Not legal advice.

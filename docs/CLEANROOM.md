# Clean-room statement

pine2py was written without opening, reading, searching or copying any source file of PineTS,
Piner, pynescript or any other Pine implementation, and without consulting their source online.

Sources used:
* TradingView Pine Script User Manual and Reference Manual (public documentation), notably the
  "Strategies" page for the broker emulator / margin-call algorithm and the reference pseudo-code
  for ta.sma/ema/rma/rsi/supertrend.
* General knowledge of Pine Script syntax and semantics.
* Black-box trade lists were compared locally and are not part of this repository. The
  `reference` broker profile is an empirical fit to one such list, not derived from another
  engine's source.

Grammar, AST, IR, code generator and runtime are original work. Not legal advice.
